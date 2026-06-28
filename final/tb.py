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

def win32_raw_click():
    """Sends a low-level hardware mouse click down and up sequence."""
    extra = ctypes.c_ulong(0)
    # 0x0002 = MOUSEEVENTF_LEFTDOWN, 0x0004 = MOUSEEVENTF_LEFTUP
    click_down = Input(ctypes.c_ulong(0), Input_I(mi=MouseInput(0, 0, 0, 0x0002, 0, ctypes.pointer(extra))))
    click_up = Input(ctypes.c_ulong(0), Input_I(mi=MouseInput(0, 0, 0, 0x0004, 0, ctypes.pointer(extra))))
    
    ctypes.windll.user32.SendInput(1, ctypes.pointer(click_down), ctypes.sizeof(click_down))
    time.sleep(0.001)  # Ultra-fast depression delay
    ctypes.windll.user32.SendInput(1, ctypes.pointer(click_up), ctypes.sizeof(click_up))

# --- Target Color Configuration ---
TARGET_COLOR_RGB = np.array([209, 32, 63])  # Hex #d1203f
COLOR_TOLERANCE = 50                        

# 1440p Monitor Center Profiles
SCREEN_WIDTH = 2560
SCREEN_HEIGHT = 1440
CENTER_X = SCREEN_WIDTH // 2  
CENTER_Y = SCREEN_HEIGHT // 2  

# Small search window for fast verification
BOX_SIZE = 100  
HALF_BOX = BOX_SIZE // 2

# --- Trigger Optimization ---
CLICK_THRESHOLD_PIXELS = 15 # Maximum pixel distance from center to execute click

# --- Loop Timing Constraints ---
TARGET_FPS = 120
FRAME_TIME = 1.0 / TARGET_FPS  # ~0.008333 seconds (8.33ms) per frame

bbox = (
    CENTER_X - HALF_BOX,
    CENTER_Y - HALF_BOX,
    CENTER_X + HALF_BOX,
    CENTER_Y + HALF_BOX
)

is_active = False

print("=======================================")
print("  Win32 120Hz Continuous Auto-Click    ")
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
    while listener.is_alive():
        start_time = time.perf_counter()

        if not is_active:
            time.sleep(0.05)  
            continue

        # 1. Capture verification box
        screenshot = ImageGrab.grab(bbox=bbox)
        img_rgb = np.array(screenshot)

        # 2. Check for color match
        lower_bound = TARGET_COLOR_RGB - COLOR_TOLERANCE
        upper_bound = TARGET_COLOR_RGB + COLOR_TOLERANCE
        mask = np.all((img_rgb >= lower_bound) & (img_rgb <= upper_bound), axis=-1)

        matching_indices = np.argwhere(mask)
        
        if matching_indices.size > 0:
            # Find the closest pixel match to the center of our bounding box
            distances = np.linalg.norm(matching_indices - [HALF_BOX, HALF_BOX], axis=1)
            closest_idx = np.argmin(distances)
            closest_pixel = matching_indices[closest_idx]

            # Calculate precise offset from screen center coordinate
            dy = closest_pixel[0] - HALF_BOX
            dx = closest_pixel[1] - HALF_BOX

            # 3. Click continuously on every refresh that stays within the threshold limits
            if abs(dx) <= CLICK_THRESHOLD_PIXELS and abs(dy) <= CLICK_THRESHOLD_PIXELS:
                win32_raw_click()

        # --- Dynamic 120Hz Throttle ---
        elapsed = time.perf_counter() - start_time
        sleep_time = FRAME_TIME - elapsed
        if sleep_time > 0:
            time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")
