from __future__ import annotations

import os

import pytest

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


AUTO_CLOSE = """
from pathlib import Path

from mdconverter import gui
from mdconverter.app import FileResult, Report, setup_logging

setup_logging()
gui.show(Report(Path.cwd(), results=[FileResult(Path("a.pdf"), Path("a.md"), "1 página")]))
print("fechou")
"""


@needs_gui
def test_janela_fecha_sozinha_no_teste_do_exe(tmp_path):
    env = dict(os.environ, ALLTOMD_FECHAR_JANELA="0.5", LOCALAPPDATA=str(tmp_path), XDG_STATE_HOME=str(tmp_path))
    out = run_script(AUTO_CLOSE, env=env)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "fechou"
    log = (tmp_path / "ALLtoMD" / "ALLtoMD.log").read_text(encoding="utf-8")
    assert "Janela de resultado aberta: ✔ 1 arquivo convertido" in log


BROKEN_TK = """
import sys

sys.modules["tkinter"] = None  # Tcl/Tk que nao carrega
from pathlib import Path

from mdconverter import gui
from mdconverter.app import FileResult, Report

gui.show(Report(Path.cwd(), results=[FileResult(Path("a.pdf"), Path("a.md"), "1 página")]))
"""


@pytest.mark.skipif(os.name == "nt", reason="no Windows a reserva e a caixa de mensagem nativa, que espera o OK")
def test_sem_tk_o_resumo_nao_se_perde():
    out = run_script(BROKEN_TK)
    assert out.returncode == 0, out.stderr
    assert "✔ 1 arquivo convertido" in out.stdout
