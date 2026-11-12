"""GUI bridge for CX-Designer CSV export/import and save.

This is the validated write path: CSV covers text and attributes, not geometry.
The caller must have CX-Designer open with the target project.
"""
from __future__ import annotations

import time
from pathlib import Path

import win32con
import win32gui

from .designer import DEFAULT_NSD, Designer, DesignerError
from .folder_dialog import select_folder


class CsvBridge:
    def __init__(self, nsd: str | Path | None = DEFAULT_NSD, timeout: float = 30.0):
        self.designer = Designer(nsd or DEFAULT_NSD, timeout=timeout)
        self.app = self.designer.connect()

    # -- helpers ---------------------------------------------------------
    def _main(self):
        return self.designer.main()

    def _visible_dialogs(self, title: str | None = None, class_name: str = "#32770"):
        found = []
        for window in self.app.windows():
            try:
                if not window.is_visible():
                    continue
            except Exception:
                continue
            if class_name and window.class_name() != class_name:
                continue
            if title is not None and title.lower() not in window.window_text().lower():
                continue
            found.append(window)
        return found

    def _wait(self, title: str, timeout: float = 15.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            dialogs = self._visible_dialogs(title)
            if dialogs:
                return dialogs[0]
            time.sleep(0.3)
        raise DesignerError(f"dialog {title!r} did not appear")

    def _click(self, dialog, control_id: int) -> None:
        for child in dialog.children():
            if child.control_id() == control_id:
                child.click()
                time.sleep(0.4)
                return
        raise DesignerError(f"control {control_id} not found in {dialog.window_text()!r}")

    def _press_enter(self, dialog) -> None:
        dialog.set_focus()
        time.sleep(0.2)
        dialog.type_keys("{ENTER}")
        time.sleep(0.5)

    def _send_click(self, dialog, control_id: int) -> None:
        for child in dialog.children():
            if child.control_id() == control_id:
                win32gui.SendMessage(child.handle, win32con.BM_CLICK, 0, 0)
                time.sleep(0.4)
                return
        raise DesignerError(f"control {control_id} not found in {dialog.window_text()!r}")

    def _open_file_menu(self, item_text: str) -> None:
        popup = self.designer.open_menu("file")
        item = self.designer.find_item(self.designer.items(popup), item_text)
        item.click_input()
        time.sleep(1.0)

    def _browse_folder(self, folder: Path) -> None:
        dialog = self._wait("Browse For Folder")
        if not select_folder(dialog, folder):
            raise DesignerError(f"could not select folder {folder} in the Browse dialog")
        self._send_click(dialog, 1)

    def _dismiss_completed(self, timeout: float = 60.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            for dialog in self._visible_dialogs("CX-Designer"):
                text = " ".join(child.window_text() for child in dialog.children())
                if "Completed" in text or "failed" in text.lower() or "error" in text.lower():
                    self._send_click(dialog, 2)
                    return
            time.sleep(0.5)
        raise DesignerError("completion dialog did not appear")

    # -- public ----------------------------------------------------------
    def export_all(self, folder: str | Path) -> Path:
        folder = Path(folder).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        started = time.time()
        self._main().set_focus()
        self._open_file_menu("Export CSV File")
        target = self._wait("Export target selection")
        self._click(target, 1767)  # Export all csv files
        self._press_enter(target)  # OK (button click is unreliable here)
        self._browse_folder(folder)
        self._dismiss_completed()
        exported = [path for path in folder.glob("*.csv") if path.stat().st_mtime >= started - 2]
        if not exported:
            raise DesignerError(
                f"export completed but no CSV files landed in {folder}; "
                "the Browse dialog may have used the last-used folder. "
                "Select the target folder manually and retry."
            )
        return folder

    def import_all(self, folder: str | Path) -> Path:
        folder = Path(folder).resolve()
        if not folder.is_dir():
            raise FileNotFoundError(folder)
        if not list(folder.glob("*.csv")):
            raise FileNotFoundError(f"no CSV files in {folder}")
        # ponytail: the SHBrowseForFolder dialog may keep its last-used folder;
        # the caller must verify the CSVs in the dialog before importing.
        self._main().set_focus()
        self._open_file_menu("Import CSV File")
        target = self._wait("Import target selection")
        self._click(target, 1767)  # Import all csv files
        self._press_enter(target)  # OK
        self._browse_folder(folder)

        label = self._wait("Import Label CSV File")
        self._press_enter(label)   # OK

        alarm = self._wait("Select Alarm CSV Import Method")
        self._click(alarm, 23262)  # Add to Current Alarm
        self._press_enter(alarm)   # OK

        self._dismiss_completed()
        return folder

    def save(self) -> None:
        main = self._main()
        main.set_focus()
        time.sleep(0.3)
        main.type_keys("^s")
        time.sleep(2.0)