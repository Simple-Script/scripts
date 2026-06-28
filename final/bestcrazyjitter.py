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

# --- Smooth Tracking Adjustments ---
TRACKING_SMOOTHNESS = 0.4  
MAX_JUMP = 30        
TARGET_FPS = 240     
FRAME_TIME = 1.0 / TARGET_FPS  

is_active = False

print("=======================================")
print("  MSS Optimized Dynamic Target Tracking")
print("=======================================")
print("Press [F5] to Toggle Tracking ON/OFF")
print("Press [ESC] to Exit completely")
print(f"Offsets: Right +{OFFSET_RIGHT}px | Down +{OFFSET_DOWN}px")
print("---------------------------------------")

def toggle_tracking(key):
    global is_active
    try:
        if key == keyboard.Key.f5:
            is_active = not is_active
            print(f"Tracking State: {'[ ENABLED ]' if is_active else '[ DISABLED ]'}")
        elif key == keyboard.Key.esc:
            print("Exiting script...")
            return False  
    except AttributeError:
        pass

listener = keyboard.Listener(on_press=toggle_tracking)
listener.start()

try:
    # Initialize the MSS context manager once
    with mss.mss() as sct:
        while listener.is_alive():
            start_time = time.perf_counter()

            if not is_active:
                time.sleep(0.05)  
                continue

            # 1. Grab fast frame buffer via MSS
            screenshot = sct.grab(monitor_box)
            
            # Convert raw BGRA bytes straight into an RGB NumPy array efficiently
            img_rgb = np.array(screenshot, dtype=np.uint8)[:, :, :3][:, :, ::-1]

            # 2. Extract matching color arrays using pre-calculated bounds
            mask = np.all((img_rgb >= LOWER_BOUND) & (img_rgb <= UPPER_BOUND), axis=-1)

            # 3. Find Target Center using fast tuple unpacking
            y_indices, x_indices = np.nonzero(mask)
            
            if x_indices.size > 0:
                target_y = int(np.mean(y_indices)) + OFFSET_DOWN
                target_x = int(np.mean(x_indices)) + OFFSET_RIGHT

                # 4. Measure exact distance from center of bounding box
                dx = target_x - HALF_BOX
                dy = target_y - HALF_BOX

                # 5. Process smooth movement
                if abs(dx) > 1 or abs(dy) > 1:
                    move_x = int(dx * TRACKING_SMOOTHNESS)
                    move_y = int(dy * TRACKING_SMOOTHNESS)
                    
                    # Enforce absolute safety cap
                    move_x = max(-MAX_JUMP, min(MAX_JUMP, move_x))
                    move_y = max(-MAX_JUMP, min(MAX_JUMP, move_y))
                    
                    if move_x != 0 or move_y != 0:
                        win32_raw_move(move_x, move_y)

            # --- Dynamic Throttle ---
            elapsed = time.perf_counter() - start_time
            sleep_time = FRAME_TIME - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")