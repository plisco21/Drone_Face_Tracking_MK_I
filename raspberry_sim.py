import cv2
import threading
import time
import socket
import pickle
import serial
import numpy as np
import struct
from picamera2 import Picamera2
from collections import deque

# === CONFIG ===
HOST = '172.20.10.4'
PORT_VIDEO = 9999
PORT_DATA = 9998
PORT_CMD = 9997

SERIAL_PORT = '/dev/ttyACM0'
BAUDRATE = 115200

frame_buffer = deque(maxlen=5)
buffer_lock = threading.Lock()
last_command = None

roll = 0.0
pitch = 0.0
throttle = 0.0
newthrottle = 0.0

delta_x = 0

mode_map = {"OFF": 0, "TAKEOFF": 1, "TRACKING": 2}

face_cascade = cv2.CascadeClassifier('haarcascade_frontalface_default.xml')

def face_tracking_loop():
    global delta_x, last_frame

    picam2 = Picamera2()
    picam2.preview_configuration.main.size = (640, 480)
    picam2.preview_configuration.main.format = "BGR888"
    picam2.configure("preview")
    picam2.start()
    time.sleep(1)

    frame_counter = 0

    while True:
        frame = picam2.capture_array(wait=True)
        if not isinstance(frame, np.ndarray) or frame is None or frame.size == 0:
            continue

        frame_counter += 1

        if frame_counter % 1 == 0:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5)

            frame_center_x = frame.shape[1] // 2

            if len(faces) > 0:
                (x, y, w, h) = faces[0]
                face_center_x = x + w // 2

                delta_x = face_center_x - frame_center_x
            else:
                delta_x = 0

        # Salva frame per invio, sempre
        frame_copy = frame.copy()
        with buffer_lock:
            last_frame = frame_copy
            frame_buffer.append(frame_copy)

        time.sleep(0.01)  # circa 60–70 FPS (se la CPU regge)


def send_frames_loop(video_sock):
    while True:
        with buffer_lock:
            if not frame_buffer:
                continue  # 🔁 aspetta finché non ci sono frame
            frame = frame_buffer.popleft()

        if frame is None or not isinstance(frame, np.ndarray):
            continue

        try:
            encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 80]
            result, encimg = cv2.imencode('.jpg', frame, encode_param)

            if result:
                data = encimg.tobytes()
                video_sock.sendall(len(data).to_bytes(4, 'big') + data)
        except Exception as e:
            print("Errore durante l'invio del frame:", e)
            break

        time.sleep(0.03)  # ~30 FPS limite



def send_data_loop(data_sock):
    global roll, pitch, throttle
    while True:
        try:
            info = {
                "roll": roll,
                "pitch": pitch,
                "throttle": throttle
            }
            data = pickle.dumps(info)
            length = struct.pack("!I", len(data))  # 4-byte unsigned int (network byte order)
            data_sock.sendall(length + data)
        except Exception as e:
            print("Errore durante l'invio dei dati:", e)
            break
        time.sleep(0.01)

def receive_messages(cmd_sock):
    global last_command, newthrottle
    while True:
        try:
            msg = cmd_sock.recv(1024)
            if not msg:
                break
            decoded = msg.decode('utf-8')
            if decoded == "PLUS":
                newthrottle=10
            elif decoded == "MINUS":
                newthrottle=-10
            else:
                last_command = decoded
            print("Comando ricevuto:", last_command)
        except Exception as e:
            print("Errore durante la ricezione comando:", e)
            break

def serial_io_loop():
    global roll, pitch, delta_x, last_command, newthrottle, throttle

    max_angle_yaw = 45.0
    center_tolerance = 320

    try:
        ser = serial.Serial(SERIAL_PORT, BAUDRATE, timeout=2)
        print(f"[SERIAL] Porta seriale aperta su {SERIAL_PORT}")
    except Exception as e:
        print(f"[SERIAL] Errore apertura seriale: {e}")
        return

    last_send_time = time.time()

    while True:
        try:
            if ser.in_waiting >= 12:
                data = ser.read(12)
                roll, pitch, throttle = struct.unpack('fff', data)
        except Exception as e:
            print("[SERIAL] Errore lettura seriale:", e)

        if time.time() - last_send_time > 0.015:
            try:

                command_yaw = (delta_x / center_tolerance) * max_angle_yaw
                command_yaw = max(min(command_yaw, max_angle_yaw), -max_angle_yaw)

                mode = last_command if last_command else "OFF"
                mode_byte = mode_map.get(mode.upper(), 0)
                header = 0xAA
                if newthrottle!=0:
                    packet = struct.pack('<Bff', mode_byte, newthrottle, command_yaw)
                    newthrottle=0
                else:
                    packet = struct.pack('<Bff', mode_byte, 0.0, command_yaw)
                packet = bytes([header]) + packet  # prepend header byte
                ser.write(packet)
                command_str = f"MODE:{mode},DATA:{newthrottle:.2f},{command_yaw:.2f}\n"
                print(f"[SERIAL] Comando inviato: {command_str.strip()}")

                last_send_time = time.time()
            except Exception as e:
                print("[SERIAL] Errore invio comando:", e)

# === CONNESSIONE AI 3 SOCKET ===
video_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
video_sock.connect((HOST, PORT_VIDEO))
time.sleep(3)
data_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
data_sock.connect((HOST, PORT_DATA))
time.sleep(3)
cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
cmd_sock.connect((HOST, PORT_CMD))

# === THREAD ===
threading.Thread(target=face_tracking_loop, daemon=True).start()
threading.Thread(target=send_frames_loop, args=(video_sock,), daemon=True).start()
threading.Thread(target=send_data_loop, args=(data_sock,), daemon=True).start()
threading.Thread(target=receive_messages, args=(cmd_sock,), daemon=True).start()
threading.Thread(target=serial_io_loop, daemon=True).start()

# === BLOCCA MAIN ===
while True:
    time.sleep(1)