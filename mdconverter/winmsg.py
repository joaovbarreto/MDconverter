"""Caixa de mensagem do proprio Windows (so biblioteca padrao).

Reserva para quando o Tcl/Tk nao carrega: o ALLtoMD.exe nao tem console, entao sem ela o
usuario nao veria nem o resultado nem o erro.
"""

from __future__ import annotations

import os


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
