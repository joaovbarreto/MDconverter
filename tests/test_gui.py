from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import pytest

from mdconverter.app import FileResult, Report


def _tk_available() -> bool:
    try:
        import tkinter as tk

        root = tk.Tk()
        root.destroy()
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.mark.skipif(sys.platform != "win32" and not os.environ.get("DISPLAY"), reason="sem tela")
@pytest.mark.skipif(not _tk_available(), reason="tkinter indisponivel")
def test_janela_fecha_com_enter(monkeypatch):
    import tkinter as tk

    from mdconverter import gui

    original = tk.Tk.mainloop

    def auto_enter(self, n=0):  # noqa: ANN001
        self.after(300, lambda: (self.focus_get() or self).event_generate("<Return>"))
        return original(self, n)

    monkeypatch.setattr(tk.Tk, "mainloop", auto_enter)
    report = Report(Path.cwd(), results=[FileResult(Path("a.pdf"), Path("a.md"), "1 página")])
    done = threading.Event()

    def watchdog() -> None:
        if not done.wait(15):
            os._exit(1)  # a janela nao fechou: falha em vez de travar o CI

    threading.Thread(target=watchdog, daemon=True).start()
    gui.show(report)
    done.set()
