from __future__ import annotations

from conftest import needs_gui, run_script

SCRIPT = """
import tkinter as tk
from pathlib import Path

from mdconverter import gui
from mdconverter.app import FileResult, Report

original = tk.Tk.mainloop


def auto_enter(self, n=0):
    self.after(300, lambda: (self.focus_get() or self).event_generate("<Return>"))
    return original(self, n)


tk.Tk.mainloop = auto_enter
gui.show(Report(Path.cwd(), results=[FileResult(Path("a.pdf"), Path("a.md"), "1 página")]))
print("fechou")
"""


@needs_gui
def test_janela_fecha_com_enter():
    out = run_script(SCRIPT)  # se a janela nao fechar, o timeout do subprocesso derruba o teste
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "fechou"
