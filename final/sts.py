import time
import ctypes
import numpy as np
import mss  # Fast screen capture library
from pynput import keyboard

# --- Pre-allocated Windows Input Pipeline via Ctypes ---
PUL = ctypes.POINTER(ctypes.c_ulong)

class MouseInput(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_ulong),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", PUL)
    ]

class Input_I(ctypes.Union):
    _fields_ = [("mi", MouseInput)]

class Input(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("ii", Input_I)]

# Instantiate the input structures once globally to avoid memory allocation overhead per frame
extra = ctypes.c_ulong(0)
mouse_input = MouseInput(0, 0, 0, 0x0001, 0, ctypes.pointer(extra))
input_structure = Input(ctypes.c_ulong(0), Input_I(mi=mouse_input))
input_pointer = ctypes.pointer(input_structure)
input_size = ctypes.sizeof(input_structure)
send_input = ctypes.windll.user32.SendInput

def win32_raw_move(dx, dy):
    """Updates pre-allocated low-level input packet and injects movement."""
    input_structure.ii.mi.dx = dx
    input_structure.ii.mi.dy = dy
    send_input(1, input_pointer, input_size)

# --- Target Color Configuration ---
TARGET_COLOR_RGB = np.array([209, 32, 63])  # Hex #d1203f
COLOR_TOLERANCE = 25                        

# Pre-calculate bounds outside the loop
LOWER_BOUND = TARGET_COLOR_RGB - COLOR_TOLERANCE
UPPER_BOUND = TARGET_COLOR_RGB + COLOR_TOLERANCE

# Screen Dimensions
SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080
CENTER_X = SCREEN_WIDTH // 2  
CENTER_Y = SCREEN_HEIGHT // 2  

# Bounding box centered perfectly
BOX_SIZE = 150  
HALF_BOX = BOX_SIZE // 2

# mss uses a dictionary format: top, left, width, height
monitor_box = {
    "top": CENTER_Y - HALF_BOX,
    "left": CENTER_X - HALF_BOX,
    "width": BOX_SIZE,
    "height": BOX_SIZE
}

# --- Custom Offsets (In Pixels) ---
OFFSET_RIGHT = 2 
OFFSET_DOWN = -5  

# --- Low-Power Humanized Adjustments ---
TRACKING_SMOOTHNESS = 0.05  # Drop low for a gentle, non-sticky friction feel
MAX_JUMP = 6                # Strict safety clamp to completely prevent visual snapping
TARGET_FPS = 100     
FRAME_TIME = 1.0 / TARGET_FPS  

DEADZONE = 2.0        
SMOOTHING_FACTOR = 0.35  # Heavily damped filter to round off fast target changes smoothly

# Historical velocity memory for the EMA filter
filtered_dx = 0.0
filtered_dy = 0.0

# Sub-pixel float accumulators
sub_x = 0.0
sub_y = 0.0

is_active = False

print("=======================================")
print("  MSS Low-Power Humanized Assist")
print("=======================================")
print("Press [F5] to Toggle Tracking ON/OFF")
print("Press [ESC] to Exit completely")
print(f"Offsets: Right +{OFFSET_RIGHT}px | Down +{OFFSET_DOWN}px")
print("---------------------------------------")

def toggle_tracking(key):
    global is_active, sub_x, sub_y, filtered_dx, filtered_dy
    try:
        if key == keyboard.Key.f5:
            is_active = not is_active
            # Clear all states on toggle
            sub_x = 0.0
            sub_y = 0.0
            filtered_dx = 0.0
            filtered_dy = 0.0
            print(f"Tracking State: {'[ ENABLED ]' if is_active else '[ DISABLED ]'}")
        elif key == keyboard.Key.esc:
            print("Exiting script...")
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

            # 1. Grab fast frame buffer via MSS
            screenshot = sct.grab(monitor_box)
            img_rgb = np.array(screenshot, dtype=np.uint8)[:, :, :3][:, :, ::-1]

            # 2. Extract matching color arrays
            mask = np.all((img_rgb >= LOWER_BOUND) & (img_rgb <= UPPER_BOUND), axis=-1)

            # 3. Find Target Center
            y_indices, x_indices = np.nonzero(mask)
            
            if x_indices.size > 0:
                target_y = int(np.mean(y_indices)) + OFFSET_DOWN
                target_x = int(np.mean(x_indices)) + OFFSET_RIGHT

                # 4. Measure exact distance from center of bounding box
                raw_dx = target_x - HALF_BOX
                raw_dy = target_y - HALF_BOX

                # Apply Deadzone to kill sensor flicker when already on target
                dx = 0.0 if abs(raw_dx) <= DEADZONE else raw_dx
                dy = 0.0 if abs(raw_dy) <= DEADZONE else raw_dy

                # 5. Exponential Moving Average Filter (Dampens sudden high-frequency tremors)
                filtered_dx = (SMOOTHING_FACTOR * dx) + ((1.0 - SMOOTHING_FACTOR) * filtered_dx)
                filtered_dy = (SMOOTHING_FACTOR * dy) + ((1.0 - SMOOTHING_FACTOR) * filtered_dy)

                # 6. Process smooth movement with sub-pixel preservation
                if abs(filtered_dx) > 0.5 or abs(filtered_dy) > 0.5:
                    float_move_x = filtered_dx * TRACKING_SMOOTHNESS + sub_x
                    float_move_y = filtered_dy * TRACKING_SMOOTHNESS + sub_y
                    
                    move_x = int(float_move_x)
                    move_y = int(float_move_y)
                    
                    sub_x = float_move_x - move_x
                    sub_y = float_move_y - move_y
                    
                    # Enforce absolute safety cap
                    move_x = max(-MAX_JUMP, min(MAX_JUMP, move_x))
                    move_y = max(-MAX_JUMP, min(MAX_JUMP, move_y))
                    
                    if move_x != 0 or move_y != 0:
                        win32_raw_move(move_x, move_y)
            else:
                # Target lost; decay structures to zero immediately
                sub_x = 0.0
                sub_y = 0.0
                filtered_dx = 0.0
                filtered_dy = 0.0

            # --- Dynamic Throttle ---
            elapsed = time.perf_counter() - start_time
            sleep_time = FRAME_TIME - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")