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
BOX_SIZE = 150  
HALF_BOX = BOX_SIZE // 2

# --- Custom Offsets (In Pixels) ---
OFFSET_RIGHT = 2 
OFFSET_DOWN = 15  

# --- Smooth Tracking Adjustments ---
# Instead of adding a flat +5px (which causes jumping), we scale the movement.
# 0.4 means it smoothly moves 40% of the distance to the target per frame.
TRACKING_SMOOTHNESS = 0.4  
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
print("     Smooth Dynamic Target Tracking     ")
print("=======================================")
print("Press [F5] to Toggle Tracking ON/OFF")
print("Press [ESC] to Exit completely")
print(f"Offsets: Right +{OFFSET_RIGHT}px | Down +{OFFSET_DOWN}px")
print(f"Tracking Logic: Dynamic Center-of-Mass Scanning")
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

        # 3. Find Target Center (No more static pixel locking)
        matching_indices = np.argwhere(mask)
        if matching_indices.size > 0:
            # Calculate the "center of mass" of all red pixels found.
            # This ensures the crosshair tracks the center of the target smoothly as it moves.
            target_y = int(np.mean(matching_indices[:, 0])) + OFFSET_DOWN
            target_x = int(np.mean(matching_indices[:, 1])) + OFFSET_RIGHT

            # 4. Measure exact distance from center of bounding box
            dx = target_x - HALF_BOX
            dy = target_y - HALF_BOX

            # 5. Process smooth movement
            if abs(dx) > 1 or abs(dy) > 1:
                # Multiply distance by smoothing factor to stop jitter/jumping
                move_x = int(dx * TRACKING_SMOOTHNESS)
                move_y = int(dy * TRACKING_SMOOTHNESS)
                
                # Enforce absolute safety cap
                move_x = max(-MAX_JUMP, min(MAX_JUMP, move_x))
                move_y = max(-MAX_JUMP, min(MAX_JUMP, move_y))
                
                # Inject movement if there is a valid value
                if move_x != 0 or move_y != 0:
                    win32_raw_move(move_x, move_y)

        # --- Dynamic Throttle ---
        elapsed = time.perf_counter() - start_time
        sleep_time = FRAME_TIME - elapsed
        if sleep_time > 0:
            time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")