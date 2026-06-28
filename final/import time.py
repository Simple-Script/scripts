import time
import ctypes
import numpy as np
from PIL import ImageGrab
from pynput import keyboard

# --- Windows Input Pipeline via Ctypes ---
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

def win32_raw_move(dx, dy):
    """Injects low-level relative mouse movement packets."""
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    ii_.mi = MouseInput(dx, dy, 0, 0x0001, 0, ctypes.pointer(extra))
    command = Input(ctypes.c_ulong(0), ii_)
    ctypes.windll.user32.SendInput(1, ctypes.pointer(command), ctypes.sizeof(command))

# --- Target Color Configuration ---
TARGET_COLOR_RGB = np.array([209, 32, 63])  # Hex #d1203f
COLOR_TOLERANCE = 25                        

# Screen Dimensions
SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080
CENTER_X = SCREEN_WIDTH // 2  
CENTER_Y = SCREEN_HEIGHT // 2  

# Bounding box centered perfectly
BOX_SIZE = 100  
HALF_BOX = BOX_SIZE // 2

# --- Custom Offsets (In Pixels) ---
OFFSET_RIGHT = 2 
OFFSET_DOWN = 28  # Negative shifts upward, forcing it higher up on the target

# --- Smooth Tracking Adjustments ---
TRACKING_SMOOTHNESS = 0.2  
MAX_JUMP = 30        
TARGET_FPS = 240     
FRAME_TIME = 1.0 / TARGET_FPS  

bbox = (
    CENTER_X - HALF_BOX,
    CENTER_Y - HALF_BOX,
    CENTER_X + HALF_BOX,
    CENTER_Y + HALF_BOX
)

is_active = False

print("=======================================")
print("      Fixed Upper Target Tracking      ")
print("=======================================")
print("Press [F5] to Toggle Tracking ON/OFF")
print("Press [ESC] to Exit completely")
print(f"Offsets: Right +{OFFSET_RIGHT}px | Down {OFFSET_DOWN}px")
print("Tracking Logic: Upper-Target Bounding Calculation")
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
    while listener.is_alive():
        start_time = time.perf_counter()

        if not is_active:
            time.sleep(0.05)  
            continue

        # 1. Grab frame buffer
        screenshot = ImageGrab.grab(bbox=bbox)
        img_rgb = np.array(screenshot)

        # 2. Extract matching color arrays
        lower_bound = TARGET_COLOR_RGB - COLOR_TOLERANCE
        upper_bound = TARGET_COLOR_RGB + COLOR_TOLERANCE
        mask = np.all((img_rgb >= lower_bound) & (img_rgb <= upper_bound), axis=-1)

        # 3. Find Dynamic Target Top
        matching_indices = np.argwhere(mask)
        if matching_indices.size > 0:
            y_coords = matching_indices[:, 0]
            x_coords = matching_indices[:, 1]
            
            # Identify absolute boundary extremes of the object this frame
            top_y = np.min(y_coords)
            bottom_y = np.max(y_coords)
            left_x = np.min(x_coords)
            right_x = np.max(x_coords)
            
            # Total height of the target cluster inside our box
            object_height = bottom_y - top_y
            
            # Horizontal Target: Perfect horizontal center of the target's width profile
            target_x = left_x + ((right_x - left_x) // 2) + OFFSET_RIGHT
            
            # Vertical Target: Top 15% of the height profile combined with your -10px offset
            target_y = int(top_y + (object_height * 0.15)) + OFFSET_DOWN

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