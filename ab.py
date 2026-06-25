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
    """Injects low-level relative mouse movement packets bypassing standard user space wrappers."""
    extra = ctypes.c_ulong(0)
    ii_ = Input_I()
    # 0x0001 corresponds to MOUSEEVENTF_MOVE (relative mouse movement vector)
    ii_.mi = MouseInput(dx, dy, 0, 0x0001, 0, ctypes.pointer(extra))
    command = Input(ctypes.c_ulong(0), ii_)
    ctypes.windll.user32.SendInput(1, ctypes.pointer(command), ctypes.sizeof(command))

# --- Target Color Configuration ---
TARGET_COLOR_RGB = np.array([209, 32, 63])  # Hex #d1203f
COLOR_TOLERANCE = 45                        

# 1440p Monitor Center Profiles
SCREEN_WIDTH = 2560
SCREEN_HEIGHT = 1440
CENTER_X = SCREEN_WIDTH // 2  # 1280
CENTER_Y = SCREEN_HEIGHT // 2  # 720

# 300x300 Bounding box centered perfectly
BOX_SIZE = 300  
HALF_BOX = BOX_SIZE // 2

# --- Independent Custom Offsets (In Pixels) ---
OFFSET_RIGHT = 35  # Positive shifts right, negative shifts left
OFFSET_DOWN = 45   # Positive shifts down, negative shifts up

# --- Loop Timing & Step Constraints ---
MAX_JUMP = 20        # Maximum pixels the mouse can move in a single update
TARGET_FPS = 120     # Target Hz
FRAME_TIME = 1.0 / TARGET_FPS  # ~0.008333 seconds (8.33ms) per frame

# --- Slack Constraints ---
RIGHT_SLACK_MAX = 75  # New point can only be up to 15 pixels to the right of the old point

bbox = (
    CENTER_X - HALF_BOX,
    CENTER_Y - HALF_BOX,
    CENTER_X + HALF_BOX,
    CENTER_Y + HALF_BOX
)

is_active = False
locked_target_rel = None  # Stores the relative (y, x) inside the box of our locked pixel
last_target_x = None      # TRACKING: Stores the relative X position of the last locked target

print("=======================================")
print("  Win32 Alignment (Sticky Target Lock) ")
print("=======================================")
print("Press [F5] to Toggle Tracking ON/OFF")
print("Press [ESC] to Exit completely")
print(f"Offsets applied: Right +{OFFSET_RIGHT}px | Down +{OFFSET_DOWN}px")
print(f"Right-side Slack Limit: {RIGHT_SLACK_MAX}px")
print(f"Loop Locked Target: {TARGET_FPS} Hz")
print("---------------------------------------")

def toggle_tracking(key):
    global is_active, locked_target_rel, last_target_x
    try:
        if key == keyboard.Key.f5:
            is_active = not is_active
            if not is_active:
                locked_target_rel = None  # Clear lock when disabling
                last_target_x = None      # Reset historical X
            print(f"Tracking State: {'[ ENABLED ]' if is_active else '[ DISABLED ]'}")
        elif key == keyboard.Key.esc:
            print("Exiting script...")
            return False  
    except AttributeError:
        pass

# Initialize listener in a separate thread
listener = keyboard.Listener(on_press=toggle_tracking)
listener.start()

try:
    while listener.is_alive():
        start_time = time.perf_counter()

        if not is_active:
            time.sleep(0.05)  
            continue

        # 1. Grab target center frame buffer
        screenshot = ImageGrab.grab(bbox=bbox)
        img_rgb = np.array(screenshot)

        # 2. Extract matching color arrays
        lower_bound = TARGET_COLOR_RGB - COLOR_TOLERANCE
        upper_bound = TARGET_COLOR_RGB + COLOR_TOLERANCE
        mask = np.all((img_rgb >= lower_bound) & (img_rgb <= upper_bound), axis=-1)

        target_pixel = None

        # 3. Target Persistence Logic
        if locked_target_rel is not None:
            ly, lx = locked_target_rel
            # Check if our locked pixel coordinate is still within the valid mask
            if mask[ly, lx]:
                target_pixel = locked_target_rel
                last_target_x = lx  # Continually update our historical X position while locked
            else:
                # Target disappeared or moved away from this pixel; break lock
                locked_target_rel = None

        # If no target is currently locked, scan for a new one
        if locked_target_rel is None:
            matching_indices = np.argwhere(mask)
            if matching_indices.size > 0:
                # Find the new highest pixel
                highest_pixel = matching_indices[np.argmin(matching_indices[:, 0])]
                new_x = highest_pixel[1]
                
                # MODIFIED RULE CHECK: 
                # Target is allowed if it's to the left (new_x <= last_target_x) 
                # OR if it's to the right by no more than RIGHT_SLACK_MAX pixels.
                if last_target_x is None or (new_x - last_target_x) <= RIGHT_SLACK_MAX:
                    locked_target_rel = (highest_pixel[0], new_x)
                    last_target_x = new_x
                    target_pixel = locked_target_rel
                else:
                    # If it exceeds the 15px right threshold, ignore it entirely
                    pass

        # 4. Process tracking movement if a target exists
        if target_pixel is not None:
            # Apply individual axis offsets to the locked pixel coordinate
            target_x = target_pixel[1] + OFFSET_RIGHT
            target_y = target_pixel[0] + OFFSET_DOWN

            # Measure distance from local box crosshair center
            dx = target_x - HALF_BOX
            dy = target_y - HALF_BOX

            # Fire relative Win32 hardware delta packets if threshold is crossed
            if abs(dx) > 1 or abs(dy) > 1:
                move_x = int(dx * 0.45)
                move_y = int(dy * 0.45)
                
                # Apply the 20-pixel maximum jump rule
                move_x = max(-MAX_JUMP, min(MAX_JUMP, move_x))
                move_y = max(-MAX_JUMP, min(MAX_JUMP, move_y))
                
                win32_raw_move(move_x, move_y)

        # --- Dynamic 120Hz Throttle ---
        elapsed = time.perf_counter() - start_time
        sleep_time = FRAME_TIME - elapsed
        if sleep_time > 0:
            time.sleep(sleep_time)

except KeyboardInterrupt:
    print("\nScript stopped manually.")
