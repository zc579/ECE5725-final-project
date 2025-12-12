from picamera2 import Picamera2
import cv2
import pigpio
import time
from collections import deque

# Servo setting
SERVO_PIN = 22
pi = pigpio.pi()

MIN_ANGLE = 0
MAX_ANGLE = 180
CENTER_ANGLE = 90

def set_angle(angle):
    angle = max(MIN_ANGLE, min(MAX_ANGLE, angle))
    #sg90 500-2500
    pulse = 500 + (angle / 180.0) * 2000
    pi.set_servo_pulsewidth(SERVO_PIN, pulse)

current_angle = CENTER_ANGLE
set_angle(current_angle)

Kp = 0.015
Kd = 0.003
Ki = 0.0
prev_error = 0
integral = 0
#prevent shaking
def pid(error):
    global prev_error, integral
    integral += error
    derivative = error - prev_error
    prev_error = error
    return Kp*error + Ki*integral + Kd*derivative

error_buffer = deque(maxlen=5)

# Speed limit
MAX_SPEED = 1.2   

# DNN model
proto = "/home/pi/Desktop/chatbot/deploy.prototxt"
model = "/home/pi/Desktop/chatbot/res10_300x300_ssd_iter_140000.caffemodel"
net = cv2.dnn.readNetFromCaffe(proto, model)

picam2 = Picamera2()
config = picam2.create_preview_configuration(main={"size": (640, 480)})
picam2.configure(config)
picam2.start()
time.sleep(1)

last_seen_time = time.time()

while True:
    frame = picam2.capture_array()
    frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

    h, w = frame.shape[:2]

    # DNN detect
    blob = cv2.dnn.blobFromImage(frame, 1.0, (300,300), (104,177,123))
    net.setInput(blob)
    detections = net.forward()

    face_found = False

    for i in range(detections.shape[2]):
        confidence = detections[0,0,i,2]
        if confidence > 0.55:
            (x1, y1, x2, y2) = (detections[0,0,i,3:7] * [w,h,w,h]).astype(int)
            face_found = True
            last_seen_time = time.time()

            cv2.rectangle(frame, (x1,y1), (x2,y2), (0,255,0), 2)

            # calculate face center
            face_center = (x1 + x2) // 2
            mid = w // 2
            error = mid - face_center 

            # smooth error
            error_buffer.append(error)
            smooth_error = sum(error_buffer) / len(error_buffer)

            # PID
            delta = pid(smooth_error)

            # limit speed
            delta = max(-MAX_SPEED, min(MAX_SPEED, delta))

            # move servo
            current_angle += delta
            current_angle = max(MIN_ANGLE, min(MAX_ANGLE, current_angle))
            set_angle(current_angle)
            break

    # auto reset
    if not face_found and time.time() - last_seen_time > 2:
        current_angle = CENTER_ANGLE
        set_angle(current_angle)
        prev_error = 0
        integral = 0

    cv2.imshow("frame", frame)
    if cv2.waitKey(1) == ord('q'):
        break
