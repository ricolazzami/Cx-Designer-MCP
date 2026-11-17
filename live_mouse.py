"""
Live Mouse Automation for Omron CX-Designer HMI.
Visibly glides the mouse cursor across the screen, selects components,
and click-drags to draw buttons, lamps, and displays onto the active HMI canvas.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any
import pyautogui
import win32gui
import win32con


def find_designer_window() -> tuple[int, str] | None:
    """Find visible CX-Designer top-level window."""
    hwnds = []

    def enum_cb(h, _):
        if win32gui.IsWindowVisible(h):
            t = win32gui.GetWindowText(h)
            if "CX-Designer" in t:
                hwnds.append((h, t))

    win32gui.EnumWindows(enum_cb, None)
    return hwnds[0] if hwnds else None


def focus_cx_designer() -> tuple[bool, str, tuple[int, int, int, int]]:
    """Bring CX-Designer window to foreground and return its bounding rect."""
    win = find_designer_window()
    if not win:
        return False, "Jendela CX-Designer tidak ditemukan di layar. Buka CX-Designer terlebih dahulu.", (0, 0, 0, 0)
    hwnd, title = win
    try:
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.SetForegroundWindow(hwnd)
        time.sleep(0.4)
        rect = win32gui.GetWindowRect(hwnd)
        return True, title, rect
    except Exception as exc:
        return False, f"Gagal memfokuskan jendela CX-Designer: {exc}", (0, 0, 0, 0)


def live_mouse_place_part(
    part_type: str,
    x: int = 150,
    y: int = 150,
    width: int = 90,
    height: int = 50,
    caption: str = "",
    address: str = "",
    mouse_speed: float = 0.5,
    take_screenshot_after: bool = True,
) -> dict[str, Any]:
    """
    Visibly move mouse and click-drag on CX-Designer canvas to place a component:
    - Moves cursor smoothly from current pos to toolbar/menu
    - Selects part type (Button, Lamp, Label, Numeral)
    - Glides cursor to (x, y) coordinates on the canvas
    - Click-drags to draw the component bounding box
    - Optionally double clicks to set caption/address
    """
    focused, msg, win_rect = focus_cx_designer()
    if not focused:
        return {"ok": False, "error": msg}

    win_left, win_top, win_right, win_bottom = win_rect

    # Configure pyautogui safe settings
    pyautogui.FAILSAFE = True
    pyautogui.PAUSE = 0.15

    # 1. Select part via menu shortcut (Alt + P or hotkeys)
    ptype = part_type.lower()
    menu_key = None
    if any(k in ptype for k in ("button", "pb", "btn", "tombol")):
        menu_key = "b"  # Bit Button
        label_type = "Bit Button"
    elif any(k in ptype for k in ("lamp", "pl", "lampu")):
        menu_key = "l"  # Bit Lamp
        label_type = "Bit Lamp"
    elif any(k in ptype for k in ("num", "angka", "display")):
        menu_key = "n"  # Numeral Display
        label_type = "Numeral Display"
    elif any(k in ptype for k in ("label", "lbl", "text", "teks")):
        menu_key = "t"  # Text / Label
        label_type = "Label"
    else:
        menu_key = "b"
        label_type = "Button"

    # Move cursor smoothly to menu bar area
    menu_x = win_left + 180
    menu_y = win_top + 60
    pyautogui.moveTo(menu_x, menu_y, duration=mouse_speed)
    time.sleep(0.2)

    # Open Parts menu using Alt+P
    pyautogui.hotkey("alt", "p")
    time.sleep(0.4)
    if menu_key:
        pyautogui.press(menu_key)
        time.sleep(0.4)

    # 2. Glide cursor smoothly onto canvas coordinates
    # Estimate MDI canvas origin relative to CX-Designer window (offset for toolbars and project tree)
    canvas_origin_x = win_left + 220
    canvas_origin_y = win_top + 140

    target_x = canvas_origin_x + x
    target_y = canvas_origin_y + y

    # Clamp to window boundaries
    target_x = min(target_x, win_right - 60)
    target_y = min(target_y, win_bottom - 60)

    # Move smoothly to starting position
    pyautogui.moveTo(target_x, target_y, duration=mouse_speed)
    time.sleep(0.2)

    # Click and drag mouse to visibly draw the part rectangle
    drag_target_x = target_x + max(40, width)
    drag_target_y = target_y + max(30, height)

    pyautogui.dragTo(drag_target_x, drag_target_y, duration=mouse_speed, button="left")
    time.sleep(0.4)

    # 3. Double click the center of the newly drawn part to open Property dialog
    center_x = (target_x + drag_target_x) // 2
    center_y = (target_y + drag_target_y) // 2
    pyautogui.moveTo(center_x, center_y, duration=0.2)
    pyautogui.doubleClick()
    time.sleep(0.6)

    # If caption or address is provided, configure properties
    if caption:
        # Many CX-Designer property dialogs open with focus on caption or label tab
        pyautogui.write(caption, interval=0.08)
        time.sleep(0.2)

    # Press Enter to confirm property dialog
    pyautogui.press("enter")
    time.sleep(0.4)

    # 4. Optional Screenshot after mouse placement
    screenshot_path = None
    if take_screenshot_after:
        time.sleep(0.5)
        out_file = Path(r"C:\Users\ricou\.gemini\antigravity\brain\85540553-45af-482c-bf3e-b6320bb9837e\real_designer_screenshot.png")
        ps_script = Path(r"C:\Users\ricou\capture_window.ps1")
        if ps_script.exists():
            import subprocess
            subprocess.run(["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), "-TitleContains", "CX-Designer", "-OutputPath", str(out_file)], capture_output=True, text=True, check=False)
            screenshot_path = str(out_file)

    return {
        "ok": True,
        "message": f"Berhasil menempatkan {label_type} secara visual via Mouse Drag di koordinat ({x}, {y}) ukuran ({width}x{height}).",
        "part_type": label_type,
        "canvas_position": {"x": x, "y": y, "width": width, "height": height},
        "image_path": screenshot_path,
    }
