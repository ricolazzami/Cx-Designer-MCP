"""Create a new screen through the CX-Designer GUI (P3 probe)."""
from __future__ import annotations

import argparse
import time

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def dialog(app, title):
    for window in app.windows():
        if window.is_visible() and window.class_name() == "#32770" and window.window_text() == title:
            return window
    return None


def click(dlg, control_id):
    for child in dlg.children():
        if child.control_id() == control_id:
            child.click()
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--number", type=int, default=4)
    parser.add_argument("--title", default="MCU Test Screen")
    parser.add_argument("--open-menu", action="store_true")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]

    if args.open_menu:
        main.set_focus()
        time.sleep(0.3)
        main.type_keys("%f")
        time.sleep(0.8)
        popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
        item = [i for i in popup.menu().items() if "New Screen" in i.text()][0]
        item.click_input()
        time.sleep(1.2)

    confirm = dialog(app, "CX-Designer")
    if confirm is not None:
        print("confirmation:", [c.window_text() for c in confirm.children() if c.class_name() == "Static"])
        click(confirm, 1)
        time.sleep(1.2)

    new_screen = dialog(app, "New Screen")
    if new_screen is None:
        raise SystemExit("New Screen dialog not found")
    edits = {child.control_id(): child for child in new_screen.children() if child.class_name() == "Edit"}
    edits[1194].set_edit_text(str(args.number))
    edits[1195].set_edit_text(args.title)
    time.sleep(0.4)
    click(new_screen, 1)
    time.sleep(3.0)
    print("visible:", [(w.window_text(), w.class_name()) for w in app.windows() if w.is_visible()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())