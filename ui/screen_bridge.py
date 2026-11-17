"""UI automation for screen creation and screen properties."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .designer import DEFAULT_NSD, Designer, DesignerError

FILE_MNEMONIC = "%f"


class ScreenBridge:
    def __init__(self, nsd: str | Path | None = DEFAULT_NSD, timeout: float = 30.0, project: str | Path | None = None):
        self.designer = Designer(nsd or DEFAULT_NSD, timeout=timeout)
        try:
            self.app = self.designer.connect()
        except Exception:
            if project:
                self.designer.launch(project)
                self.designer.wait_for_project(timeout=timeout)
                self.app = self.designer.connect()
            else:
                raise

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

    def list_open_screens(self) -> list[dict]:
        clients = [child for child in self._main().children() if child.class_name() == "MDIClient"]
        if not clients:
            return []
        result: list[dict] = []
        for mdi in clients[0].children():
            try:
                text = mdi.window_text().strip()
            except Exception:
                continue
            if ":" not in text:
                continue
            prefix, _, title = text.partition(":")
            try:
                num = int(prefix, 16)
            except ValueError:
                continue
            result.append({"number": num, "id": f"{num:04X}", "title": title, "window_text": text})
        return result

    def switch_screen(self, number: int) -> dict:
        self._main().set_focus()
        time.sleep(0.2)
        clients = [child for child in self._main().children() if child.class_name() == "MDIClient"]
        if not clients:
            raise DesignerError("MDIClient not found in CX-Designer window")
        client = clients[0]
        target_hex = f"{number:04X}:"
        target_dec = f"{number}:"
        for mdi in client.children():
            try:
                text = mdi.window_text().strip()
            except Exception:
                continue
            upper = text.upper()
            if upper.startswith(target_hex) or upper.startswith(target_dec):
                # WM_MDIACTIVATE = 0x0222
                try:
                    client.send_message(0x0222, mdi.handle, 0)
                except Exception:
                    pass
                mdi.set_focus()
                time.sleep(0.3)
                _, _, title = text.partition(":")
                return {"number": number, "id": f"{number:04X}", "title": title, "active": True}
        raise DesignerError(f"screen {number} ({target_hex[:-1]}) is not open in MDIClient")

    def capture_screenshot(
        self,
        number: int | None = None,
        output_path: str | Path | None = None,
        capture_full_window: bool = False,
    ) -> dict[str, Any]:
        import subprocess
        out = Path(output_path).resolve() if output_path else Path(r"C:\Users\ricou\.gemini\antigravity\brain\85540553-45af-482c-bf3e-b6320bb9837e\real_designer_screenshot.png")
        out.parent.mkdir(parents=True, exist_ok=True)

        ps_script = Path(r"C:\Users\ricou\capture_window.ps1")
        if ps_script.exists():
            cmd = ["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ps_script), "-TitleContains", "CX-Designer", "-OutputPath", str(out)]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            out_str = proc.stdout.strip()
            if out_str.startswith("OK:"):
                return {"ok": True, "image_path": str(out), "window_title": out_str[3:], "screen_number": number}

        try:
            self._main().set_focus()
            target_win = self._main()
            img = target_win.capture_as_image()
            img.save(str(out))
            return {"ok": True, "image_path": str(out), "screen_number": number, "window_title": target_win.window_text()}
        except Exception as e:
            return {"ok": False, "error": str(e), "image_path": str(out)}