"""
Screen Visual Renderer for Omron CX-Designer projects.
Generates an accurate visual layout preview (PNG) directly from screen model parts.
Can be rendered directly into chat for instant visual inspection and ACC.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
from PIL import Image, ImageDraw, ImageFont


def render_screen_preview(
    screen_data: dict[str, Any],
    model_name: str = "NS-Series",
    output_path: str | Path = "screen_preview.png",
) -> str:
    """Render screen parts into a clean PNG preview image."""
    title = screen_data.get("title") or "Screen"
    parts = screen_data.get("parts") or []
    width = screen_data.get("width") or 1024
    height = screen_data.get("height") or 768

    # Prevent unreasonable dimensions
    width = max(320, min(width, 1920))
    height = max(240, min(height, 1200))

    # Canvas setup
    bg_color = (30, 41, 59)  # Slate dark HMI background
    img = Image.new("RGB", (width, height), color=bg_color)
    draw = ImageDraw.Draw(img)

    # Subtle grid lines
    grid_size = 20
    for gx in range(0, width, grid_size):
        draw.line([(gx, 0), (gx, height)], fill=(40, 53, 73), width=1)
    for gy in range(0, height, grid_size):
        draw.line([(0, gy), (width, gy)], fill=(40, 53, 73), width=1)

    # Header bar
    draw.rectangle([0, 0, width, 36], fill=(15, 23, 42))
    draw.text((16, 10), f"HMI PREVIEW | {title} | Model: {model_name} | {len(parts)} Parts", fill=(56, 189, 248))

    # Draw each placed part
    for part in parts:
        x = part.get("x") or 0
        y = part.get("y") or 0
        w = part.get("width") or 60
        h = part.get("height") or 40
        tag = (part.get("tag") or "").upper()
        caption = part.get("caption") or ""
        addr = part.get("address") or ""
        pid = part.get("id") or ""

        # Color and style palette based on Omron part type
        if tag in ("PL", "PILOTLAMP", "LAMP"):
            fill_c = (21, 128, 61)  # Green lamp
            border_c = (74, 222, 128)
            label_c = (255, 255, 255)
            badge = "LAMP"
        elif tag in ("PB", "BITBUTTON", "WORDBUTTON", "COMMANDBUTTON", "BTN"):
            fill_c = (30, 64, 175)  # Blue button
            border_c = (96, 165, 250)
            label_c = (255, 255, 255)
            badge = "BTN"
        elif tag in ("LBL", "LABEL", "STRING", "TEXT"):
            fill_c = (51, 65, 85)
            border_c = (148, 163, 184)
            label_c = (248, 250, 252)
            badge = "TXT"
        elif tag in ("NUMERALIO", "NUM", "NUMERICALDISPLAY"):
            fill_c = (10, 15, 20)  # 7-seg dark display
            border_c = (34, 197, 94)
            label_c = (74, 222, 128)
            badge = "NUM"
        elif tag in ("ALARM", "ALARMVIEW"):
            fill_c = (153, 27, 27)  # Red alert
            border_c = (248, 113, 113)
            label_c = (255, 255, 255)
            badge = "ALM"
        else:
            fill_c = (71, 85, 105)
            border_c = (203, 213, 225)
            label_c = (255, 255, 255)
            badge = tag[:4]

        # Draw component container
        draw.rounded_rectangle([x, y, x + w, y + h], radius=5, fill=fill_c, outline=border_c, width=2)

        # Draw small tag badge in corner
        draw.rectangle([x + 3, y + 3, x + min(36, w - 4), y + min(16, h - 4)], fill=(0, 0, 0))
        draw.text((x + 5, y + 4), badge, fill=(200, 200, 200))

        # Main label / text
        disp_text = caption if caption else pid
        if disp_text:
            max_chars = max(4, w // 8)
            if len(disp_text) > max_chars:
                disp_text = disp_text[:max_chars - 2] + ".."
            draw.text((x + 8, y + (h // 2) - 6), disp_text, fill=label_c)

        # Address indicator at bottom
        if addr and h > 35:
            addr_text = addr if len(addr) <= 16 else addr[:14] + ".."
            draw.text((x + 6, y + h - 16), addr_text, fill=(148, 163, 184))

    out = Path(output_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out), "PNG")
    return str(out)
