import cv2
import numpy as np
import tensorflow as tf
import tensorflow_hub as hub

# Carica il modello di Face Detection da TensorFlow Hub
face_detection_model = hub.load("https://tfhub.dev/tensorflow/ssd_mobilenet_v2/2")

# Funzione per eseguire l'inferenza sul frame
def run_face_detection(model, image):
    image_tensor = tf.convert_to_tensor(image)
    image_tensor = image_tensor[tf.newaxis,...]

    # Esegui l'inferenza
    result = model(image_tensor)

    # Estrai le informazioni sugli oggetti rilevati
    result = {key:value.numpy() for key,value in result.items()}
    return result

# Avvia la webcam
cap = cv2.VideoCapture(0)

while True:
    # Cattura il frame dalla webcam
    ret, frame = cap.read()

    if not ret:
        print("Errore nel leggere il frame dalla webcam")
        break

    # Converti l'immagine in RGB per il modello
    rgb_image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    # Esegui il rilevamento dei volti
    result = run_face_detection(face_detection_model, rgb_image)

    # Estrai le informazioni dai risultati
    boxes = result['detection_boxes'][0]  # Coordinate dei volti rilevati
    classes = result['detection_classes'][0].astype(np.int32)  # Classi degli oggetti
    scores = result['detection_scores'][0]  # Sicurezza dell'inferenza

    # Disegna i rettangoli attorno ai volti rilevati
    for i in range(len(boxes)):
        if scores[i] > 0.5:  # Filtra per score maggiore di 0.5
            ymin, xmin, ymax, xmax = boxes[i]
            (startX, startY, endX, endY) = (int(xmin * frame.shape[1]), int(ymin * frame.shape[0]),
                                            int(xmax * frame.shape[1]), int(ymax * frame.shape[0]))

            # Disegna un rettangolo verde attorno al volto
            cv2.rectangle(frame, (startX, startY), (endX, endY), (0, 255, 0), 2)
            cv2.putText(frame, "Volto", (startX, startY-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

    # Mostra il risultato
    cv2.imshow("Face Detection", frame)

    # Esci se premi 'q'
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Rilascia la webcam e chiudi le finestre
cap.release()
cv2.destroyAllWindows()
