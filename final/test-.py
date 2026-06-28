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
COLOR_TOLERANCE = 25                        
LOWER_BOUND = TARGET_COLOR_RGB - COLOR_TOLERANCE
UPPER_BOUND = TARGET_COLOR_RGB + COLOR_TOLERANCE

# Screen Dimensions
SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080
CENTER_X = SCREEN_WIDTH // 2  
CENTER_Y = SCREEN_HEIGHT // 2  

BOX_SIZE = 150  
HALF_BOX = BOX_SIZE // 2

monitor_box = {
    "top": CENTER_Y - HALF_BOX,
    "left": CENTER_X - HALF_BOX,
    "width": BOX_SIZE,
    "height": BOX_SIZE
}

# --- Soft Assist & Anti-Jitter Tuning ---
TRACKING_SMOOTHNESS = 0.10  # Reduced slightly for a more subtle pull force
MAX_JUMP = 7                # Tighter velocity clamp to eliminate sudden corrections
MIN_PIXELS_REQUIRED = 12    # Avoids reacting to tiny stray colored elements
SMOOTHING_FACTOR = 0.40     # EMA Filter: Blends current and past frames to eliminate jitter

TARGET_FPS = 144  
FRAME_TIME = 1.0 / TARGET_FPS  

# Historical frame memory for the jitter filter
filtered_dx = 0.0
filtered_dy = 0.0

# Sub-pixel float accumulators
sub_x = 0.0
sub_y = 0.0

# Master toggle and temporary hold state flags
is_active = False
j_pressed = False

print("=======================================")
print("  Damped Color Mass Magnetism Assist   ")
print("=======================================")
print("Press [F5] to Toggle Master ON/OFF")
print("Hold  [J]  to Temporarily Pause Assist")
print("Press [ESC] to Exit completely")
print("---------------------------------------")

def on_press(key):
    global is_active, sub_x, sub_y, filtered_dx, filtered_dy, j_pressed
    try:
        if key == keyboard.Key.f5:
            is_active = not is_active
            sub_x = 0.0
            sub_y = 0.0
            filtered_dx = 0.0
            filtered_dy = 0.0
            print(f"Tracking Master State: {'[ ENABLED ]' if is_active else '[ DISABLED ]'}")
        elif hasattr(key, 'char') and key.char == 'j':
            j_pressed = True
        elif key == keyboard.Key.esc:
            return False  
    except AttributeError:
        pass

def on_release(key):
    global j_pressed
    try:
        if hasattr(key, 'char') and key.char == 'j':
            j_pressed = False
    except AttributeError:
        pass

listener = keyboard.Listener(on_press=on_press, on_release=on_release)
listener.start()

try:
    with mss.mss() as sct:
        while listener.is_alive():
            start_time = time.perf_counter()

            if not is_active or j_pressed:
                time.sleep(0.02)  
                continue

            screenshot = sct.grab(monitor_box)
            img_rgb = np.array(screenshot, dtype=np.uint8)[:, :, :3][:, :, ::-1]

            mask = np.all((img_rgb >= LOWER_BOUND) & (img_rgb <= UPPER_BOUND), axis=-1)
            y_indices, x_indices = np.nonzero(mask)
            
            if x_indices.size >= MIN_PIXELS_REQUIRED:
                # Calculate the directional vector relative to your crosshair
                dx_vectors = x_indices - HALF_BOX
                dy_vectors = y_indices - HALF_BOX
                
                raw_dx = np.mean(dx_vectors)
                raw_dy = np.mean(dy_vectors)

                # Anti-Jitter EMA Filter: Blends values across frames to shave off the jagged micro-tremors
                filtered_dx = (SMOOTHING_FACTOR * raw_dx) + ((1.0 - SMOOTHING_FACTOR) * filtered_dx)
                filtered_dy = (SMOOTHING_FACTOR * raw_dy) + ((1.0 - SMOOTHING_FACTOR) * filtered_dy)

                # Process the filtered vectors using sub-pixel accuracy
                float_move_x = (filtered_dx * TRACKING_SMOOTHNESS) + sub_x
                float_move_y = (filtered_dy * TRACKING_SMOOTHNESS) + sub_y
                
                move_x = int(float_move_x)
                move_y = int(float_move_y)
                
                sub_x = float_move_x - move_x
                sub_y = float_move_y - move_y
                
                # Apply protective cap restrictions
                move_x = max(-MAX_JUMP, min(MAX_JUMP, move_x))
                move_y = max(-MAX_JUMP, min(MAX_JUMP, move_y))
                
                if move_x != 0 or move_y != 0:
                    win32_raw_move(move_x, move_y)
            else:
                # Decay accumulators smoothly when target is lost
                sub_x = 0.0
                sub_y = 0.0
                filtered_dx = 0.0
                filtered_dy = 0.0

            elapsed = time.perf_counter() - start_time
            sleep_time = FRAME_TIME - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")