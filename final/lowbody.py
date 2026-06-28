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

# --- Custom Offsets (In Pixels) ---
OFFSET_RIGHT = 2 
OFFSET_DOWN = 12  # Slightly reduced to minimize offset oscillation

# --- Stabilized Tracking Adjustments ---
# Lowered smoothness (0.15 - 0.25) prevents the camera from overshooting the target
TRACKING_SMOOTHNESS = 0.14  
MAX_JUMP = 20        # Lowered max jump to eliminate wild screen snapping
DEADZONE_PIXELS = 2  # Ignores tiny adjustments to prevent micro-stutter/shaking

TARGET_FPS = 144     # Extremely high loop speeds can worsen jitter if the game engine struggles to keep up
FRAME_TIME = 1.0 / TARGET_FPS  

is_active = False

print("=======================================")
print("   Stabilized Dynamic Target Tracking   ")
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
            
            if x_indices.size > 0:
                # Calculate the natural center of mass first
                center_y = np.mean(y_indices)
                center_x = np.mean(x_indices)

                # Measure distance from current screen center (HALF_BOX) plus your adjustments
                dx = int((center_x + OFFSET_RIGHT) - HALF_BOX)
                dy = int((center_y + OFFSET_DOWN) - HALF_BOX)

                # Apply Deadzone: Skip inputs if already incredibly close to the destination
                if abs(dx) > DEADZONE_PIXELS or abs(dy) > DEADZONE_PIXELS:
                    
                    # Scale movement smoothly
                    move_x = int(dx * TRACKING_SMOOTHNESS)
                    move_y = int(dy * TRACKING_SMOOTHNESS)
                    
                    # Clamp inputs to prevent massive, sudden camera jerks
                    move_x = max(-MAX_JUMP, min(MAX_JUMP, move_x))
                    move_y = max(-MAX_JUMP, min(MAX_JUMP, move_y))
                    
                    if move_x != 0 or move_y != 0:
                        win32_raw_move(move_x, move_y)

            elapsed = time.perf_counter() - start_time
            sleep_time = FRAME_TIME - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")