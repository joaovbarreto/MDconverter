"""Detalhes de janela no Windows (so biblioteca padrao).

`native_message` e a reserva para quando o Tcl/Tk nao carrega: o ALLtoMD.exe nao tem console,
entao sem ela o usuario nao veria nem o resultado nem o erro.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def set_window_icon(root) -> None:  # noqa: ANN001 - tk.Tk
    """Icone do ALLtoMD na barra de titulo e na barra de tarefas (em vez da pena do Tk)."""
    if os.name != "nt":
        return
    try:
        if getattr(sys, "frozen", False):
            root.iconbitmap(default=sys.executable)  # o Tk no Windows le o icone do proprio .exe
        else:
            ico = Path(__file__).resolve().parents[1] / "packaging" / "alltomd.ico"
            if ico.exists():
                root.iconbitmap(default=str(ico))
    except Exception:  # noqa: BLE001 - sem icone, a janela funciona igual
        pass


def native_message(text: str, error: bool) -> bool:
    """Mostra a mensagem e espera o OK (Enter ou Esc). False fora do Windows ou se falhar."""
    if os.name != "nt":
        return False
    try:
        import ctypes

        icon = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
        ctypes.windll.user32.MessageBoxW(None, text, "ALLtoMD", icon | 0x40000)  # MB_TOPMOST
        return True
    except Exception:  # noqa: BLE001
        return False
