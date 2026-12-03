from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

import pytest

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


def _tk_available() -> bool:
    try:
        import tkinter as tk

        tk.Tk().destroy()
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.mark.skipif(sys.platform != "win32" and not os.environ.get("DISPLAY"), reason="sem tela")
@pytest.mark.skipif(not _tk_available(), reason="tkinter indisponivel")
def test_instala_e_reabre_quando_falta_biblioteca(monkeypatch, tmp_path):
    from tkinter import messagebox

    req = tmp_path / "requirements.txt"
    req.write_text("pacote-que-nao-existe>=1.0\n", encoding="utf-8")
    monkeypatch.setattr(deps, "REQUIREMENTS", req)
    monkeypatch.delenv(deps._RETRY_FLAG, raising=False)  # noqa: SLF001
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    monkeypatch.setattr(messagebox, "showerror", lambda *a, **k: pytest.fail(f"erro inesperado: {a}"))
    monkeypatch.setattr(deps, "install_command", lambda: [sys.executable, "-c", "print('instalado')"])
    launched = []
    monkeypatch.setattr(deps, "relaunch", lambda script, args: launched.append((script, args)))

    done = threading.Event()
    threading.Thread(target=lambda: done.wait(30) or os._exit(1), daemon=True).start()
    assert deps.ensure_requirements(tmp_path / "ALLtoMD.pyw", ["arquivo.pdf"]) is False
    done.set()
    assert launched == [(tmp_path / "ALLtoMD.pyw", ["arquivo.pdf"])]


def test_reabre_marcando_a_segunda_tentativa(monkeypatch):
    calls = []
    monkeypatch.setattr(deps.subprocess, "Popen", lambda cmd, env: calls.append((cmd, env)))
    deps.relaunch(Path("ALLtoMD.pyw"), ["a.pdf"])
    (cmd, env), = calls
    assert cmd == [sys.executable, "ALLtoMD.pyw", "a.pdf"]
    assert env[deps._RETRY_FLAG] == "1"  # noqa: SLF001 - a segunda tentativa nao pergunta de novo


@pytest.mark.skipif(sys.platform != "win32" and not os.environ.get("DISPLAY"), reason="sem tela")
@pytest.mark.skipif(not _tk_available(), reason="tkinter indisponivel")
def test_falha_do_pip_explicada(monkeypatch, tmp_path):
    from tkinter import messagebox

    req = tmp_path / "requirements.txt"
    req.write_text("pacote-que-nao-existe>=1.0\n", encoding="utf-8")
    monkeypatch.setattr(deps, "REQUIREMENTS", req)
    monkeypatch.delenv(deps._RETRY_FLAG, raising=False)  # noqa: SLF001
    monkeypatch.setattr(messagebox, "askyesno", lambda *a, **k: True)
    shown = []
    monkeypatch.setattr(messagebox, "showerror", lambda title, msg: shown.append(msg))
    monkeypatch.setattr(deps, "install_command",
                        lambda: [sys.executable, "-c", "import sys; sys.exit('ERROR: proxy recusou a conexao')"])
    monkeypatch.setattr(deps, "relaunch", lambda *a: pytest.fail("nao deveria reabrir"))

    assert deps.ensure_requirements(tmp_path / "ALLtoMD.pyw", []) is False
    assert "proxy recusou a conexao" in shown[0] and "install.bat" in shown[0]
