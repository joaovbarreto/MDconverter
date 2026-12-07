from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from conftest import needs_gui, run_script
from mdconverter import deps

REQ = "# Dependencias\nPyMuPDF>=1.26.5,<2\nmammoth>=1.8  # docx\n\nSend2Trash>=1.8\n"


def test_requisitos_atendidos_com_nomes_em_qualquer_grafia():
    installed = {"pymupdf": "1.28.2", "mammoth": "1.11.0", "send2trash": "1.8.3"}
    assert deps.missing_requirements(REQ, installed) == []


def test_ambiente_da_versao_1_pede_atualizacao():
    # quem vinha da versao 1 tinha PyMuPDF 1.24 e nao tinha mammoth
    installed = {"pymupdf": "1.24.3", "send2trash": "1.8.3"}
    assert deps.missing_requirements(REQ, installed) == ["PyMuPDF>=1.26.5,<2", "mammoth>=1.8"]


def test_pymupdf_2_fica_fora_da_faixa():
    installed = {"pymupdf": "2.0.1", "mammoth": "1.8", "send2trash": "2.0.0"}
    assert deps.missing_requirements(REQ, installed) == ["PyMuPDF>=1.26.5,<2"]


def test_este_ambiente_atende_o_requirements():
    text = deps.REQUIREMENTS.read_text(encoding="utf-8")
    assert deps.missing_requirements(text, deps.installed_versions()) == []
    assert deps.ensure_requirements(deps.REQUIREMENTS, []) is True


# Cenario rodado num processo proprio (ver conftest.needs_gui): simula o usuario clicando "Sim".
SCRIPT = """
import json
import sys
from pathlib import Path
from tkinter import messagebox

from mdconverter import deps

deps.REQUIREMENTS = Path(sys.argv[1])
shown, launched = [], []
messagebox.askyesno = lambda *a, **k: True
messagebox.showerror = lambda title, msg: shown.append(msg)
messagebox.showinfo = lambda title, msg: shown.append(msg)
code = "print('instalado')" if sys.argv[2] == "ok" else "import sys; sys.exit('ERROR: proxy recusou a conexao')"
deps.install_command = lambda: [sys.executable, "-c", code]
deps.relaunch = lambda script, args: launched.append([str(script), args])
result = deps.ensure_requirements(Path("ALLtoMD.pyw"), ["arquivo.pdf"])
print(json.dumps({"result": result, "shown": shown, "launched": launched}))
"""


def _scenario(tmp_path: Path, mode: str) -> dict:
    req = tmp_path / "requirements.txt"
    req.write_text("pacote-que-nao-existe>=1.0\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != deps._RETRY_FLAG}  # noqa: SLF001
    out = run_script(SCRIPT, str(req), mode, env=env)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])


@needs_gui
def test_instala_e_reabre_quando_falta_biblioteca(tmp_path):
    outcome = _scenario(tmp_path, "ok")
    assert outcome == {"result": False, "shown": [], "launched": [["ALLtoMD.pyw", ["arquivo.pdf"]]]}


def test_reabre_marcando_a_segunda_tentativa(monkeypatch):
    calls = []
    monkeypatch.setattr(deps.subprocess, "Popen", lambda cmd, env: calls.append((cmd, env)))
    deps.relaunch(Path("ALLtoMD.pyw"), ["a.pdf"])
    (cmd, env), = calls
    assert cmd == [sys.executable, "ALLtoMD.pyw", "a.pdf"]
    assert env[deps._RETRY_FLAG] == "1"  # noqa: SLF001 - a segunda tentativa nao pergunta de novo


@needs_gui
def test_falha_do_pip_explicada(tmp_path):
    outcome = _scenario(tmp_path, "falha")
    assert outcome["result"] is False and outcome["launched"] == []
    (message,) = outcome["shown"]
    assert "proxy recusou a conexao" in message and "install.bat" in message


def test_dependencia_so_do_windows():
    req = 'pystray>=0.19; sys_platform == "win32"\n'
    expected = [] if sys.platform != "win32" else ["pystray>=0.19"]
    assert deps.missing_requirements(req, {}) == expected
