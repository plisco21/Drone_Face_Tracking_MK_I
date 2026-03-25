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
PORT_DATA = 9998
PORT_CMD = 9997

SERIAL_PORT = '/dev/ttyACM0'
BAUDRATE = 115200

last_command = None

roll = 0.0
pitch = 0.0
P=0.0
I=0.0
D=0.0
new_P=0.0
new_I=0.0
new_D=0.0


mode_map = {"OFF": 0, "TAKEOFF": 1, "SETTING": 2}


def send_data_loop(data_sock):
    global roll, pitch, P, I, D
    while True:
        try:
            info = {
                "roll": roll,
                "pitch": pitch,
                "P": P,
                "I": I,
                "D": D
            }
            data = pickle.dumps(info)
            length = struct.pack("!I", len(data))
            data_sock.sendall(length + data)
        except Exception as e:
            print("Errore durante l'invio dei dati:", e)
            break
        time.sleep(0.01)

def receive_messages(cmd_sock):
    global last_command, new_P, new_I, new_D
    while True:
        try:
            msg = cmd_sock.recv(1024)
            if not msg:
                break
            decoded = msg.decode('utf-8')
            if decoded.startswith("SET_P"):
                nome, val = decoded.split()
                new_P = float(val)
            elif decoded.startswith("SET_I"):
                nome, val = decoded.split()
                new_I = float(val)
            elif decoded.startswith("SET_D"):
                nome, val = decoded.split()
                new_D = float(val)
            else:
                last_command = decoded
            print("Comando ricevuto:", last_command)
        except Exception as e:
            print("Errore durante la ricezione comando:", e)
            break

def serial_io_loop():
    global roll, pitch, last_command, new_P, new_I, new_D, P, I, D

    try:
        ser = serial.Serial(SERIAL_PORT, BAUDRATE, timeout=2)
        print(f"[SERIAL] Porta seriale aperta su {SERIAL_PORT}")
    except Exception as e:
        print(f"[SERIAL] Errore apertura seriale: {e}")
        return

    last_send_time = time.time()

    while True:
        try:
            if ser.in_waiting >= 20:
                data = ser.read(20)
                roll, pitch, P, I, D = struct.unpack('fffff', data)
        except Exception as e:
            print("[SERIAL] Errore lettura seriale:", e)

        if time.time() - last_send_time > 0.015:
            try:

                mode = last_command if last_command else "OFF"
                mode_byte = mode_map.get(mode.upper(), 0)
                header = 0xAA
                packet = struct.pack('<Bfff', mode_byte, new_P, new_I, new_D)
                packet = bytes([header]) + packet
                ser.write(packet)
                if mode == "OFF":
                    new_P=0
                    new_I=0
                    new_D=0
                command_str = f"MODE:{mode},DATA:{new_P:.2f},{new_I:.2f},{new_D:.2f}\n"
                print(f"[SERIAL] Comando inviato: {command_str.strip()}")

                last_send_time = time.time()
            except Exception as e:
                print("[SERIAL] Errore invio comando:", e)

# === CONNESSIONE AI 2 SOCKET ===
data_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
data_sock.connect((HOST, PORT_DATA))
time.sleep(3)
cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
cmd_sock.connect((HOST, PORT_CMD))

# === THREAD ===
threading.Thread(target=send_data_loop, args=(data_sock,), daemon=True).start()
threading.Thread(target=receive_messages, args=(cmd_sock,), daemon=True).start()
threading.Thread(target=serial_io_loop, daemon=True).start()

# === BLOCCA MAIN ===
while True:
    time.sleep(1)