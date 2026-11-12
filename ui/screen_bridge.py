"""UI automation for screen creation and screen properties."""
from __future__ import annotations

import time
from pathlib import Path

from .designer import DEFAULT_NSD, Designer, DesignerError

FILE_MNEMONIC = "%f"


class ScreenBridge:
    def __init__(self, nsd: str | Path | None = DEFAULT_NSD, timeout: float = 30.0):
        self.designer = Designer(nsd or DEFAULT_NSD, timeout=timeout)
        self.app = self.designer.connect()

    # -- helpers ---------------------------------------------------------
    def _main(self):
        return self.designer.main()

    def _dialogs(self, title: str | None = None):
        found = []
        for window in self.app.windows():
            try:
                if not window.is_visible() or window.class_name() != "#32770":
                    continue
            except Exception:
                continue
            if title is not None and title.lower() not in window.window_text().lower():
                continue
            found.append(window)
        return found

    def _wait(self, title: str, timeout: float = 15.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            found = self._dialogs(title)
            if found:
                return found[0]
            time.sleep(0.3)
        raise DesignerError(f"dialog {title!r} did not appear")

    def _press_enter(self, dialog) -> None:
        dialog.set_focus()
        time.sleep(0.2)
        dialog.type_keys("{ENTER}")
        time.sleep(0.5)

    def _click(self, dialog, control_id: int) -> bool:
        for child in dialog.children():
            if child.control_id() == control_id:
                child.click()
                time.sleep(0.4)
                return True
        return False

    def _open_file_menu(self, item_text: str) -> None:
        popup = self.designer.open_menu("file")
        item = self.designer.find_item(self.designer.items(popup), item_text)
        item.click_input()
        time.sleep(1.0)

    def _active_view(self):
        client = [child for child in self._main().children() if child.class_name() == "MDIClient"][0]
        for mdi in client.children():
            try:
                if not mdi.is_visible() or not mdi.window_text().startswith(tuple(str(i) for i in range(10))):
                    continue
            except Exception:
                continue
            for child in mdi.children():
                if child.class_name() == "AfxFrameOrView42u" and child.is_visible():
                    return child
        for child in client.children():
            if child.class_name() == "AfxFrameOrView42u" and child.is_visible():
                return child
        raise DesignerError("no active screen canvas")

    def _context_item(self, text: str) -> None:
        view = self._active_view()
        view.click_input(button="right")
        time.sleep(0.8)
        popup = [w for w in self.app.windows() if w.class_name() == "#32768"][-1]
        item = self.designer.find_item(self.designer.items(popup), text)
        item.click_input()
        time.sleep(1.2)

    # -- public ----------------------------------------------------------
    def add_screen(self, number: int, title: str) -> dict:
        self._main().set_focus()
        time.sleep(0.3)
        self._open_file_menu("New Screen")

        for dialog in self._dialogs():
            text = " ".join(child.window_text() for child in dialog.children())
            if "Creating a screen" in text:
                self._click(dialog, 1)
                time.sleep(1.0)
                break

        new_screen = self._wait("New Screen")
        edits = {child.control_id(): child for child in new_screen.children() if child.class_name() == "Edit"}
        if 1194 not in edits or 1195 not in edits:
            raise DesignerError("New Screen edits not found")
        edits[1194].set_edit_text(str(number))
        edits[1195].set_edit_text(title)
        time.sleep(0.3)
        if not self._click(new_screen, 1):
            self._press_enter(new_screen)
        time.sleep(2.0)
        return {"number": number, "title": title}

    def set_screen_title(self, title: str) -> dict:
        self._main().set_focus()
        time.sleep(0.3)
        self._context_item("Screen/Sheet Property")
        dialog = self._wait("Screen/Sheet Properties")
        edits = {child.control_id(): child for child in dialog.children() if child.class_name() == "Edit"}
        if 1083 not in edits:
            raise DesignerError("screen title edit not found")
        edits[1083].set_edit_text(title)
        time.sleep(0.3)
        if not self._click(dialog, 1):
            self._press_enter(dialog)
        time.sleep(1.0)
        return {"title": title}

    def show_property_list(self) -> None:
        self._main().set_focus()
        time.sleep(0.3)
        self._main().type_keys("%3")
        time.sleep(0.5)