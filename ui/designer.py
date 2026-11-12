"""pywinauto bridge for the CX-Designer desktop application.

CX-Designer is a 32-bit MFC application with a custom menu bar, so the menu
cannot be reached through the standard Win32 menu API. The bridge opens the
top menu with its keyboard mnemonic and then clicks the pop-up menu item.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Any

from pywinauto import Application

DEFAULT_NSD = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe")

MENU_MNEMONIC = {
    "file": "%f",
    "edit": "%e",
    "find": "%n",
    "tool": "%t",
    "help": "%h",
}


class DesignerError(RuntimeError):
    pass


class Designer:
    def __init__(self, exe: str | Path = DEFAULT_NSD, timeout: float = 30.0):
        self.exe = Path(exe or DEFAULT_NSD)
        self.timeout = timeout
        self.app: Application | None = None

    # -- process ---------------------------------------------------------
    def connect(self) -> Application:
        self.app = Application(backend="win32").connect(path=str(self.exe), timeout=self.timeout)
        return self.app

    def launch(self, project: str | Path, cwd: str | Path | None = None, extra_args: list[str] | None = None) -> subprocess.Popen:
        argv = [str(self.exe), *(extra_args or []), str(project)]
        cwd = str(cwd or Path(project).parent)
        return subprocess.Popen(argv, cwd=cwd)

    def wait_for_project(self, title_prefix: str = "CX-Designer -", timeout: float | None = None) -> Any:
        deadline = time.time() + (timeout or self.timeout)
        while time.time() < deadline:
            for window in self.windows():
                if window.window_text().startswith(title_prefix):
                    return window
            time.sleep(0.5)
        raise DesignerError(f"project window {title_prefix!r} did not appear in {timeout or self.timeout}s")

    # -- windows ---------------------------------------------------------
    def windows(self, visible_only: bool = True, title_contains: str | None = None) -> list[Any]:
        if self.app is None:
            self.connect()
        found = []
        for window in self.app.windows():
            try:
                if visible_only and not window.is_visible():
                    continue
            except Exception:
                continue
            if title_contains and title_contains.lower() not in window.window_text().lower():
                continue
            found.append(window)
        return found

    def main(self, title_prefix: str = "CX-Designer -") -> Any:
        for window in self.windows():
            if window.window_text().startswith(title_prefix):
                return window
        raise DesignerError("no CX-Designer project window")

    # -- menus -----------------------------------------------------------
    def open_menu(self, name: str) -> Any:
        key = MENU_MNEMONIC.get(name.lower(), name)
        window = self.main()
        for _ in range(3):
            window.set_focus()
            time.sleep(0.3)
            window.type_keys(key)
            time.sleep(1.0)
            popups = [w for w in self.windows() if w.class_name() == "#32768"]
            if popups:
                return popups[-1]
            window.type_keys("{ESC}")
            time.sleep(0.4)
        raise DesignerError(f"menu {name!r} did not open")

    def items(self, popup: Any) -> list[Any]:
        return list(popup.menu().items())

    @staticmethod
    def find_item(items: list[Any], text: str) -> Any:
        wanted = text.replace("&", "").replace("...", "").strip().lower()
        for item in items:
            if item.text().replace("&", "").replace("...", "").strip().lower() == wanted:
                return item
        for item in items:
            if wanted in item.text().replace("&", "").lower():
                return item
        raise DesignerError(f"menu item {text!r} not found")

    def click_menu(self, menu: str, item: str) -> None:
        popup = self.open_menu(menu)
        items = self.items(popup)
        self.find_item(items, item).click_input()
        time.sleep(0.6)

    def close_menu(self) -> None:
        try:
            self.main().type_keys("{ESC}")
        except Exception:
            pass
        time.sleep(0.2)

    # -- dialogs ---------------------------------------------------------
    def wait_dialog(self, title_contains: str, timeout: float = 15.0) -> Any:
        deadline = time.time() + timeout
        while time.time() < deadline:
            for window in self.windows():
                if title_contains.lower() in window.window_text().lower():
                    return window
            time.sleep(0.3)
        raise DesignerError(f"dialog {title_contains!r} did not appear")

    @staticmethod
    def child(dialog: Any, control_id: int) -> Any | None:
        for child in dialog.children():
            if child.control_id() == control_id:
                return child
        return None

    def click_button(self, dialog: Any, control_id: int) -> None:
        button = self.child(dialog, control_id)
        if button is None:
            raise DesignerError(f"control id {control_id} not found in {dialog.window_text()!r}")
        button.click()
        time.sleep(0.6)
