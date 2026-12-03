from __future__ import annotations

import functools
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


@functools.lru_cache(maxsize=None)
def convert(name: str):
    from mdconverter.formats import converter_for

    path = FIXTURES / name
    return converter_for(path)(path)


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


def _gui_available() -> bool:
    if sys.platform != "win32" and not os.environ.get("DISPLAY"):
        return False
    return importlib.util.find_spec("_tkinter") is not None


# Testes de janela rodam cada um no seu processo, como no uso real (um interpretador do Tcl por
# processo): varios interpretadores criados e destruidos no mesmo processo falham de forma
# intermitente no Tcl do Windows ("Can't find a usable init.tcl").
needs_gui = pytest.mark.skipif(not _gui_available(), reason="sem tela ou sem tkinter")


def run_script(script: str, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ if env is None else env, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-c", script, *args], cwd=ROOT, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=60)
