import time
import ctypes
import numpy as np
import mss
from pynput import keyboard

# --- Pre-allocated Windows Input Pipeline via Ctypes ---
PUL = ctypes.POINTER(ctypes.c_ulong)

class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long), ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong), ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong), ("dwExtraInfo", PUL)
    ]

class Input_I(ctypes.Union):
    _fields_ = [("mi", MouseInput)]

class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ii", Input_I)]

extra = ctypes.c_ulong(0)
mouse_input = MouseInput(0, 0, 0, 0x0001, 0, ctypes.pointer(extra))
input_structure = Input(ctypes.c_ulong(0), Input_I(mi=mouse_input))
input_pointer = ctypes.pointer(input_structure)
input_size = ctypes.sizeof(input_structure)
send_input = ctypes.windll.user32.SendInput

def win32_raw_move(dx, dy):
    input_structure.ii.mi.dx = dx
    input_structure.ii.mi.dy = dy
    send_input(1, input_pointer, input_size)

# --- Target Color Configuration ---
TARGET_COLOR_RGB = np.array([209, 32, 63])
COLOR_TOLERANCE = 22                        
LOWER_BOUND = TARGET_COLOR_RGB - COLOR_TOLERANCE
UPPER_BOUND = TARGET_COLOR_RGB + COLOR_TOLERANCE

# Screen Dimensions
SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080
CENTER_X = SCREEN_WIDTH // 2  
CENTER_Y = SCREEN_HEIGHT // 2  

BOX_SIZE = 140  
HALF_BOX = BOX_SIZE // 2

monitor_box = {
    "top": CENTER_Y - HALF_BOX,
    "left": CENTER_X - HALF_BOX,
    "width": BOX_SIZE,
    "height": BOX_SIZE
}

# --- Responsive Velocity Tuning (Fixed Trailing) ---
# Increased multipliers allow the mouse to snap dynamically to fast-moving targets
SMOOTHNESS_X = 0.26  
SMOOTHNESS_Y = 0.22  

# Raised speed cap to let the cursor pull hard sideways when chasing moving targets
MAX_JUMP = 25         
DEADZONE_PIXELS = 1   # Lowered to register even tiny target escapes instantly

# Height calibration anchor
VERTICAL_AIM_MODIFIER = -15  

# --- Faster EMA Filter Window ---
# Increased from 0.30 to 0.55. This forces the script to trust current-frame data 
# much more than past frames, eliminating the slow "rubber band" lag.
EMA_ALPHA = 0.55  
smoothed_dx = 0.0
smoothed_dy = 0.0

TARGET_FPS = 144     
FRAME_TIME = 1.0 / TARGET_FPS  

is_active = False

print("=======================================")
print("    Responsive Zero-Lag Core Tracker   ")
print("=======================================")
print("Press [F5] to Toggle Tracking ON/OFF")
print("Press [ESC] to Exit completely")
print("---------------------------------------")

def toggle_tracking(key):
    global is_active
    try:
        if key == keyboard.Key.f5:
            is_active = not is_active
            print(f"Tracking State: {'[ ENABLED ]' if is_active else '[ DISABLED ]'}")
        elif key == keyboard.Key.esc:
            return False  
    except AttributeError:
        pass

listener = keyboard.Listener(on_press=toggle_tracking)
listener.start()

try:
    with mss.mss() as sct:
        while listener.is_alive():
            start_time = time.perf_counter()

            if not is_active:
                time.sleep(0.05)  
                continue

            screenshot = sct.grab(monitor_box)
            img_rgb = np.array(screenshot, dtype=np.uint8)[:, :, :3][:, :, ::-1]

            mask = np.all((img_rgb >= LOWER_BOUND) & (img_rgb <= UPPER_BOUND), axis=-1)
            y_indices, x_indices = np.nonzero(mask)
            
            if x_indices.size > 15:  
                # Percentile filter remains to clip rogue side-pixels, but calculations are faster
                clean_x_min = np.percentile(x_indices, 15)
                clean_x_max = np.percentile(x_indices, 85)
                clean_y_min = np.percentile(y_indices, 15)
                clean_y_max = np.percentile(y_indices, 85)
                
                center_x = (clean_x_min + clean_x_max) / 2.0
                center_y = (clean_y_min + clean_y_max) / 2.0

                raw_dx = float(center_x - HALF_BOX)
                raw_dy = float((center_y + VERTICAL_AIM_MODIFIER) - HALF_BOX)

                # Responsive EMA filter
                smoothed_dx = (EMA_ALPHA * raw_dx) + ((1.0 - EMA_ALPHA) * smoothed_dx)
                smoothed_dy = (EMA_ALPHA * raw_dy) + ((1.0 - EMA_ALPHA) * smoothed_dy)

                dx = int(smoothed_dx)
                dy = int(smoothed_dy)

                if abs(dx) > DEADZONE_PIXELS or abs(dy) > DEADZONE_PIXELS:
                    move_x = int(dx * SMOOTHNESS_X)
                    move_y = int(dy * SMOOTHNESS_Y)
                    
                    move_x = max(-MAX_JUMP, min(MAX_JUMP, move_x))
                    move_y = max(-MAX_JUMP, min(MAX_JUMP, move_y))
                    
                    if move_x != 0 or move_y != 0:
                        win32_raw_move(move_x, move_y)
            else:
                smoothed_dx *= 0.3
                smoothed_dy *= 0.3

            elapsed = time.perf_counter() - start_time
            sleep_time = FRAME_TIME - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")