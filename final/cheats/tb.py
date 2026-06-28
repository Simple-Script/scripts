import time
import ctypes
import numpy as np
import mss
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

# Pre-allocate click structures globally to remove loop allocation overhead
extra = ctypes.c_ulong(0)
click_down = Input(ctypes.c_ulong(0), Input_I(mi=MouseInput(0, 0, 0, 0x0002, 0, ctypes.pointer(extra))))
click_up = Input(ctypes.c_ulong(0), Input_I(mi=MouseInput(0, 0, 0, 0x0004, 0, ctypes.pointer(extra))))

pointer_down = ctypes.pointer(click_down)
pointer_up = ctypes.pointer(click_up)
input_size = ctypes.sizeof(click_down)
send_input = ctypes.windll.user32.SendInput

def win32_raw_click():
    """Sends a low-level hardware mouse click down and up sequence."""
    send_input(1, pointer_down, input_size)
    time.sleep(0.001)  # Minimal depression delay
    send_input(1, pointer_up, input_size)

# --- Target Color Configuration ---
TARGET_COLOR_RGB = np.array([209, 32, 63])  # Hex #d1203f
COLOR_TOLERANCE = 30                       

# Pre-calculate bounds outside the loop
LOWER_BOUND = TARGET_COLOR_RGB - COLOR_TOLERANCE
UPPER_BOUND = TARGET_COLOR_RGB + COLOR_TOLERANCE

# Monitor Profiles
SCREEN_WIDTH = 1920
SCREEN_HEIGHT = 1080
CENTER_X = SCREEN_WIDTH // 2  
CENTER_Y = SCREEN_HEIGHT // 2  

# Small search window for fast verification
BOX_SIZE = 75  
HALF_BOX = BOX_SIZE // 2

# mss dictionary bounds configuration
monitor_box = {
    "top": CENTER_Y - HALF_BOX,
    "left": CENTER_X - HALF_BOX,
    "width": BOX_SIZE,
    "height": BOX_SIZE
}

# --- Trigger Optimization ---
CLICK_THRESHOLD_PIXELS = 10 

# Precompute mask slicing indices for the target area center zone
Y_START = HALF_BOX - CLICK_THRESHOLD_PIXELS
Y_END = HALF_BOX + CLICK_THRESHOLD_PIXELS + 1
X_START = HALF_BOX - CLICK_THRESHOLD_PIXELS
X_END = HALF_BOX + CLICK_THRESHOLD_PIXELS + 1

# --- Loop Timing Constraints ---
TARGET_FPS = 120
FRAME_TIME = 1.0 / TARGET_FPS  

is_active = False

print("=======================================")
print("  MSS Optimized 120Hz Auto-Clicker     ")
print("=======================================")
print("Press [F5] to Toggle Automation ON/OFF")
print("Press [ESC] to Exit completely")
print(f"Target Threshold: Center +/- {CLICK_THRESHOLD_PIXELS}px")
print(f"Loop Speed Locked: {TARGET_FPS} Hz")
print("---------------------------------------")

def toggle_tracking(key):
    global is_active
    try:
        if key == keyboard.Key.f5:
            is_active = not is_active
            print(f"Automation State: {'[ ENABLED ]' if is_active else '[ DISABLED ]'}")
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

            # 1. Capture verification box via MSS
            screenshot = sct.grab(monitor_box)
            
            # Fast BGRA to RGB array conversion
            img_rgb = np.array(screenshot, dtype=np.uint8)[:, :, :3][:, :, ::-1]

            # 2. Check for color match matrix
            mask = np.all((img_rgb >= LOWER_BOUND) & (img_rgb <= UPPER_BOUND), axis=-1)

            # 3. Direct region verification 
            # Instead of performing distance math on coordinates, check if any target 
            # pixels exist within the precomputed threshold center slice.
            if np.any(mask[Y_START:Y_END, X_START:X_END]):
                win32_raw_click()

            # --- Dynamic 120Hz Throttle ---
            elapsed = time.perf_counter() - start_time
            sleep_time = FRAME_TIME - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")