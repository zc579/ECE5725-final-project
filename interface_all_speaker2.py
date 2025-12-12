#you need a openai API to run this project
#interface
import os
import pygame
import pigame
import time
import datetime
import calendar
import requests
import math  

# speech detect and openai
import queue
import json
import asyncio
import sounddevice as sd
import vosk
import edge_tts
from openai import OpenAI

import RPi.GPIO as GPIO

vosk.SetLogLevel(-1)

# PiTFT
os.putenv('SDL_VIDEODRV', 'fbcon')  # two environment variables for piTFT display
os.putenv('SDL_FBDEV', '/dev/fb1')
os.putenv('SDL_MOUSEDRV', 'dummy')  # Environment variables for touchscreen
os.putenv('SDL_MOUSEDEV', '/dev/null')
os.putenv('DISPLAY', '')

pygame.init()
pitft = pigame.PiTft()
pygame.mouse.set_visible(False)
SIZE = width, height = 320, 240
BUTTON_W = 100
BUTTON_H = 60

screen = pygame.display.set_mode(SIZE)
buttons = [
    pygame.Rect(220,   0, BUTTON_W, BUTTON_H),
    pygame.Rect(220,  60, BUTTON_W, BUTTON_H),
    pygame.Rect(220, 120, BUTTON_W, BUTTON_H),
    pygame.Rect(220, 180, BUTTON_W, BUTTON_H)
]

button_labels = ["Calendar", "Weather", "Timer", "Assistant"]

clock_font = pygame.font.SysFont("Arial", 40)
btn_font   = pygame.font.SysFont("Arial", 20)

BTN_CAL = 17   # Calendar
BTN_WEA = 22   # Weather
BTN_TIM = 23   # Timer
BTN_ASS = 27   # Assistant

GPIO.setmode(GPIO.BCM)
for pin in [BTN_CAL, BTN_WEA, BTN_TIM, BTN_ASS]:
    GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)

#count dowm variable
countdown_total     = 60.0      
countdown_remaining = 60.0      
timer_running       = False    
timer_start_time    = 0.0   

timer_start_rect  = pygame.Rect(70, 170, 60, 40)
timer_pause_rect  = pygame.Rect(130, 170, 60, 40)
timer_reset_rect  = pygame.Rect(190, 170, 60, 40)

count_plus_rect  = pygame.Rect(50,  120, 80, 30)   # +1 min
count_minus_rect = pygame.Rect(190, 120, 80, 30)   # -1 min

wake_word = "dog"   

assistant_state = "sleep"
assistant_message = 'Please call me "dog"' 
assistant_answer_time = 0.0

last_question_text = ""

#vosk speech detect
VOSK_MODEL_PATH = "/home/pi/Desktop/chatbot/speech_recognition/vosk-model-small-en-us-0.15"
try:
    vosk_model = vosk.Model(VOSK_MODEL_PATH)
    print("VOSK model loaded.")
except Exception as e:
    vosk_model = None
    print("Failed to load VOSK model:", e)

# OpenAI + TTS
ENABLE_TTS = True # speaker on
client = OpenAI(api_key="")  #replace with your own API

audio_queue = queue.Queue()
current_listen_mode = None   # wake / question / None
vosk_stream = None
vosk_recognizer = None

conversation_history = [
    {
        "role": "system",
        "content": "You are a helpful assistant. Always answer in one complete paragraph."
    }
]

weather_info = "Loading weather..."

#draw interface

def draw_clock():
    now = datetime.datetime.now().strftime("%H:%M:%S")
    text_surface = clock_font.render(now, True, (255, 255, 255))
    screen.blit(text_surface, (20, 100))

def draw_buttons():
    for i, rect in enumerate(buttons):
        pygame.draw.rect(screen, (0, 100, 180), rect)
        label = btn_font.render(button_labels[i], True, (255, 255, 255))
        text_rect = label.get_rect(center=rect.center)
        screen.blit(label, text_rect)

def draw_calendar_screen():
    screen.fill((0, 0, 0))

    today = datetime.date.today()
    year, month, day = today.year, today.month, today.day

    back_rect = pygame.Rect(255, 205, 60, 30)
    pygame.draw.rect(screen, (150, 50, 50), back_rect)
    back_txt = btn_font.render("Back", True, (255, 255, 255))
    screen.blit(back_txt, (back_rect.x + 10, back_rect.y + 5))

    header = btn_font.render(f"{today}  ({today.strftime('%A')})", True, (255, 255, 255))
    screen.blit(header, (10, 10))

    cal = calendar.monthcalendar(year, month)

    cell_w = 40
    cell_h = 25
    start_x = 10
    start_y = 60

    weekdays = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    for i, wd in enumerate(weekdays):
        txt = btn_font.render(wd, True, (200, 200, 200))
        screen.blit(txt, (start_x + i * cell_w + 5, start_y - 20))

    for row, week in enumerate(cal):
        for col, date in enumerate(week):
            x = start_x + col * cell_w
            y = start_y + row * cell_h
            rect = pygame.Rect(x, y, cell_w, cell_h)
            pygame.draw.rect(screen, (80, 80, 80), rect, 1)

            if date != 0:
                color = (255, 255, 255)
                if date == day:#highlight today
                    pygame.draw.rect(screen, (0, 100, 200), rect)
                    color = (255, 255, 0)

                txt = btn_font.render(str(date), True, color)
                screen.blit(txt, (x + 10, y + 5))

def update_weather():
    global weather_info
    try:
        url = "http://wttr.in/New%20York?format=j1"
        data = requests.get(url, timeout=3).json()

        condition = data["current_condition"][0]["weatherDesc"][0]["value"]
        temp_c = data["current_condition"][0]["temp_C"]
        feels_like = data["current_condition"][0]["FeelsLikeC"]

        weather_info = f"New York\n{condition}\nTemp: {temp_c}°C\nFeels like: {feels_like}°C"
    except Exception as e:
        print("Weather error:", e)
        weather_info = "Weather unavailable"

def draw_weather_screen():
    screen.fill((0, 0, 0))
    back_rect = pygame.Rect(255, 205, 60, 30)
    pygame.draw.rect(screen, (150, 50, 50), back_rect)
    back_txt = btn_font.render("Back", True, (255, 255, 255))
    screen.blit(back_txt, (back_rect.x + 10, back_rect.y + 5))

    lines = weather_info.split("\n")
    for i, line in enumerate(lines):
        txt = btn_font.render(line, True, (255, 255, 255))
        screen.blit(txt, (60, 60 + 30 * i))

def draw_timer_screen():
    screen.fill((0, 0, 0))
    back_rect = pygame.Rect(255, 205, 60, 30)
    pygame.draw.rect(screen, (150, 50, 50), back_rect)
    back_txt = btn_font.render("Back", True, (255, 255, 255))
    screen.blit(back_txt, (back_rect.x + 10, back_rect.y + 5))

    title_txt = btn_font.render("Countdown Timer", True, (255, 255, 255))
    screen.blit(title_txt, (80, 10))

    if timer_running:
        elapsed = time.time() - timer_start_time
        remaining = countdown_remaining - elapsed
        if remaining <= 0:
            remaining = 0
        total_seconds = int(remaining)
    else:
        total_seconds = int(countdown_remaining)

    minutes = total_seconds // 60
    seconds = total_seconds % 60
    time_str = f"{minutes:02d}:{seconds:02d}"

    time_surface = clock_font.render(time_str, True, (255, 255, 255))
    time_rect = time_surface.get_rect(center=(160, 80))
    screen.blit(time_surface, time_rect)

    pygame.draw.rect(screen, (0, 100, 150), count_plus_rect)
    pygame.draw.rect(screen, (100, 0, 150), count_minus_rect)
    plus_txt = btn_font.render("+1m", True, (255, 255, 255))
    minus_txt = btn_font.render("-1m", True, (255, 255, 255))
    screen.blit(plus_txt, (count_plus_rect.x + 15, count_plus_rect.y + 5))
    screen.blit(minus_txt, (count_minus_rect.x + 15, count_minus_rect.y + 5))

    pygame.draw.rect(screen, (0, 120, 0), timer_start_rect)
    pygame.draw.rect(screen, (120, 120, 0), timer_pause_rect)
    pygame.draw.rect(screen, (120, 0, 0), timer_reset_rect)

    start_txt = btn_font.render("Start", True, (255, 255, 255))
    pause_txt = btn_font.render("Pause", True, (255, 255, 255))
    reset_txt = btn_font.render("Reset", True, (255, 255, 255))

    screen.blit(start_txt, (timer_start_rect.x + 5, timer_start_rect.y + 8))
    screen.blit(pause_txt, (timer_pause_rect.x + 5, timer_pause_rect.y + 8))
    screen.blit(reset_txt, (timer_reset_rect.x + 5, timer_reset_rect.y + 8))

def draw_assistant_face():#yellow face
    center = (160, 130)
    radius = 60

    face_color = (255, 255, 0)
    line_color = (0, 0, 0)

    pygame.draw.circle(screen, face_color, center, radius)

    eye_y = center[1] - 15
    left_eye_x  = center[0] - 20
    right_eye_x = center[0] + 20

    if assistant_state == "sleep":
        pygame.draw.line(screen, line_color,
                         (left_eye_x - 10, eye_y),
                         (left_eye_x + 10, eye_y), 4)
        pygame.draw.line(screen, line_color,
                         (right_eye_x - 10, eye_y),
                         (right_eye_x + 10, eye_y), 4)
        pygame.draw.line(screen, line_color,
                         (center[0] - 20, center[1] + 18),
                         (center[0] + 20, center[1] + 18), 4)
        z_font = pygame.font.SysFont("Arial", 24)
        z_txt = z_font.render("Z", True, (255, 255, 255))
        screen.blit(z_txt, (center[0] + 35, center[1] - 45))

    elif assistant_state == "waiting_question":
        pygame.draw.circle(screen, line_color, (left_eye_x, eye_y), 7, 3)
        pygame.draw.circle(screen, line_color, (right_eye_x, eye_y), 7, 3)
        mouth_rect = pygame.Rect(center[0] - 25, center[1] - 5, 50, 30)
        pygame.draw.arc(screen, line_color, mouth_rect,
                        math.pi * 1.10, math.pi * 1.90, 4)

    elif assistant_state == "answering":
        pygame.draw.circle(screen, line_color, (left_eye_x, eye_y), 5)
        pygame.draw.circle(screen, line_color, (right_eye_x, eye_y), 5)
        mouth_rect = pygame.Rect(center[0] - 18, center[1] + 5, 36, 28)
        pygame.draw.ellipse(screen, line_color, mouth_rect, 4)

    else:
        pygame.draw.circle(screen, line_color, (left_eye_x, eye_y), 5)
        pygame.draw.circle(screen, line_color, (right_eye_x, eye_y), 5)
        pygame.draw.line(screen, line_color,
                         (center[0] - 15, center[1] + 15),
                         (center[0] + 15, center[1] + 15), 3)

def draw_assistant_screen():
    screen.fill((0, 0, 0))

    back_rect = pygame.Rect(255, 205, 60, 30)
    pygame.draw.rect(screen, (150, 50, 50), back_rect)
    back_txt = btn_font.render("Back", True, (255, 255, 255))
    screen.blit(back_txt, (back_rect.x + 10, back_rect.y + 5))

    title_txt = btn_font.render("Assistant", True, (255, 255, 255))
    screen.blit(title_txt, (110, 10))

    draw_assistant_face()

def audio_callback(indata, status):
    if status:
        print("Audio status:", status)
    audio_queue.put(bytes(indata))

def start_vosk_stream(mode):
    global vosk_stream, vosk_recognizer, current_listen_mode

    current_listen_mode = mode

    if mode is None:#clear
        if vosk_stream is not None:
            try:
                vosk_stream.stop()
                vosk_stream.close()
            except Exception as e:
                print("stop stream error:", e)
        vosk_stream = None
        vosk_recognizer = None

        with audio_queue.mutex:
            audio_queue.queue.clear()
        return

    if vosk_model is None:
        print("No VOSK model, cannot start stream.")
        return

    if vosk_stream is None:
        vosk_stream = sd.RawInputStream(
            samplerate=16000,
            blocksize=8000,
            dtype='int16',
            channels=1,
            callback=audio_callback
        )
        vosk_stream.start()
        print("Vosk stream started.")

    vosk_recognizer = vosk.KaldiRecognizer(vosk_model, 16000)
    print("Listen mode ->", mode)

async def tts_say(text):
    communicate = edge_tts.Communicate(text, "en-US-AriaNeural")
    await communicate.save("speech.mp3")
    os.system("mpg123 speech.mp3 > /dev/null 2>&1")

def handle_user_question(text):
    global conversation_history

    if not text:
        return "I didn't hear clearly. Could you repeat?"

    print("User:", text)
    conversation_history.append({"role": "user", "content": text})

    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=conversation_history,
            max_tokens=250,
            temperature=0.6,
        )
        assistant_reply = resp.choices[0].message.content
    except Exception as e:
        print("OpenAI error:", e)
        assistant_reply = "Sorry, I ran into an error while thinking."

    print("Assistant:", assistant_reply)
    conversation_history.append({"role": "assistant", "content": assistant_reply})
    return assistant_reply
#different status
def process_assistant_audio():
    global assistant_state, assistant_message, assistant_answer_time
    global last_question_text, current_listen_mode

    if vosk_recognizer is None:
        return

    try:
        while True:
            data = audio_queue.get_nowait()
            if vosk_recognizer.AcceptWaveform(data):
                res = json.loads(vosk_recognizer.Result())
                text = res.get("text", "").lower()
                if not text:
                    continue

                print("ASR text:", text)

                if assistant_state == "sleep" and current_listen_mode == "wake":
                    if wake_word in text:
                        print("Wake word detected!")
                        assistant_state = "waiting_question"
                        assistant_message = "waiting question"
                        start_vosk_stream("question")
                        break

                elif assistant_state == "waiting_question" and current_listen_mode == "question":
                    last_question_text = text

                    assistant_state = "answering"
                    assistant_message = "Answering..."

                    screen.fill((0, 0, 0))
                    draw_assistant_screen()
                    pygame.display.update()

                    answer = handle_user_question(last_question_text)

                    assistant_message = f"answer: {answer}"
                    assistant_answer_time = time.time()

                    if ENABLE_TTS:
                        try:
                            asyncio.run(tts_say(answer))
                        except Exception as e:
                            print("TTS error:", e)

                    start_vosk_stream(None)
                    break

    except queue.Empty:
        pass

current_screen = "menu"

prev_cal = False
prev_wea = False
prev_tim = False
prev_ass = False

while True:
    pitft.update()
    screen.fill((0, 0, 0))

    if current_screen == "menu":
        draw_clock()
        draw_buttons()
    
        exit_rect = pygame.Rect(5, 5, 60, 30)
        pygame.draw.rect(screen, (200, 50, 50), exit_rect)
        exit_text = btn_font.render("Exit", True, (255, 255, 255))
        screen.blit(exit_text, (exit_rect.x + 10, exit_rect.y + 5))

    elif current_screen == "calendar":
        draw_calendar_screen()

    elif current_screen == "weather":
        draw_weather_screen()

    elif current_screen == "timer":
        draw_timer_screen()

    elif current_screen == "assistant":
        process_assistant_audio()
        draw_assistant_screen()

    for event in pygame.event.get():
        if event.type == pygame.MOUSEBUTTONDOWN:
            x, y = event.pos

            if current_screen == "menu":
                # Exit
                if 5 <= x <= 65 and 5 <= y <= 35:
                    print("Exit pressed")
                    pygame.quit()
                    GPIO.cleanup()
                    os._exit(0)

                # Calendar
                if 220 <= x <= 320 and 0 <= y < 60:
                    print("Calendar pressed")
                    current_screen = "calendar"

                # Weather
                elif 220 <= x <= 320 and 60 <= y < 120:
                    print("Weather pressed")
                    update_weather()          
                    current_screen = "weather"

                # Timer
                elif 220 <= x <= 320 and 120 <= y < 180:
                    print("Timer pressed")
                    current_screen = "timer"

                # Assistant
                elif 220 <= x <= 320 and 180 <= y < 240:
                    print("Assistant pressed")
                    current_screen = "assistant"
                    assistant_state = "sleep"
                    assistant_message = 'Please call me "dog"'
                    last_question_text = ""
                    start_vosk_stream("wake")

            elif current_screen == "calendar":
                # Back
                if 255 <= x <= 315 and 205 <= y <= 235:
                    current_screen = "menu"

            elif current_screen == "weather":
                # Back
                if 255 <= x <= 315 and 205 <= y <= 235:
                    current_screen = "menu"

            elif current_screen == "timer":
                # Back
                if 255 <= x <= 315 and 205 <= y <= 235:
                    current_screen = "menu"
                #count down function
                elif timer_start_rect.collidepoint((x, y)):
                    if countdown_remaining > 0:
                        if not timer_running:
                            timer_running = True
                            timer_start_time = time.time()

                elif timer_pause_rect.collidepoint((x, y)):
                    if timer_running:
                        elapsed = time.time() - timer_start_time
                        countdown_remaining -= elapsed
                        if countdown_remaining < 0:
                            countdown_remaining = 0
                        timer_running = False

                elif timer_reset_rect.collidepoint((x, y)):
                    timer_running = False
                    countdown_remaining = 0

                elif not timer_running:
                    if count_plus_rect.collidepoint((x, y)):
                        countdown_total += 60.0
                        countdown_remaining += 60.0
                    elif count_minus_rect.collidepoint((x, y)):
                        if countdown_total > 60.0:
                            countdown_total -= 60.0
                            countdown_remaining -= 60.0
                            if countdown_remaining < 0:
                                countdown_remaining = 0.0

            elif current_screen == "assistant":
                # Back
                if 255 <= x <= 315 and 205 <= y <= 235:
                    start_vosk_stream(None)
                    assistant_state = "sleep"
                    assistant_message = 'Please call me "dog"'
                    current_screen = "menu"

    # physical button for the four function
    cal_now = (GPIO.input(BTN_CAL) == GPIO.LOW)
    wea_now = (GPIO.input(BTN_WEA) == GPIO.LOW)
    tim_now = (GPIO.input(BTN_TIM) == GPIO.LOW)
    ass_now = (GPIO.input(BTN_ASS) == GPIO.LOW)  # GPIO27

    if current_screen == "menu":
        #prev for single press detect
        if cal_now and (not prev_cal):
            current_screen = "calendar"

        if wea_now and (not prev_wea):
            update_weather()     
            current_screen = "weather"

        if tim_now and (not prev_tim):
            current_screen = "timer"

        if ass_now and (not prev_ass):
            current_screen = "assistant"
            assistant_state = "sleep"
            assistant_message = 'Please call me "dog"'
            last_question_text = ""
            start_vosk_stream("wake")

    else:
        if ass_now and (not prev_ass):
            print("GPIO27 -> Back to menu")
            # if in assistant, shut down listening
            if current_screen == "assistant":
                start_vosk_stream(None)
                assistant_state = "sleep"
                assistant_message = 'Please call me "dog"'
            current_screen = "menu"

    prev_cal = cal_now
    prev_wea = wea_now
    prev_tim = tim_now
    prev_ass = ass_now

    if timer_running and current_screen == "timer":
        elapsed = time.time() - timer_start_time
        if countdown_remaining - elapsed <= 0:
            countdown_remaining = 0
            timer_running = False

    if current_screen == "assistant" and assistant_state == "answering":
        if time.time() - assistant_answer_time > 5.0:
            assistant_state = "sleep"
            assistant_message = 'Please call me "dog"'
            start_vosk_stream("wake")

    pygame.display.update()
    time.sleep(0.1)