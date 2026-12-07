"""Confere (e instala, se o usuario quiser) as bibliotecas do requirements.txt para quem roda pelo Python.

Usa so a biblioteca padrao, para funcionar justamente quando falta alguma dependencia -- por exemplo
logo depois de atualizar da versao 1, que usava outras bibliotecas. O ALLtoMD.exe ja traz tudo
dentro e nao passa por aqui.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

REQUIREMENTS = Path(__file__).resolve().parents[1] / "requirements.txt"
_RETRY_FLAG = "ALLTOMD_BIBLIOTECAS_INSTALADAS"


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text.split("+", 1)[0])[:3])


def installed_versions() -> dict[str, str]:
    """Pacotes instalados (nome normalizado -> versao), na prioridade do sys.path."""
    found: dict[str, str] = {}
    for dist in metadata.distributions():
        try:
            name, version = dist.metadata["Name"], dist.version
        except Exception:  # noqa: BLE001 - metadados quebrados de outro pacote nao impedem nada
            continue
        if name and version:
            found.setdefault(_norm(name), version)
    return found


def _marker_applies(marker: str) -> bool:
    m = re.fullmatch(r"sys_platform\s*(==|!=)\s*[\"']([^\"']+)[\"']", marker.strip())
    if not m:
        return True
    return (sys.platform == m.group(2)) == (m.group(1) == "==")


def missing_requirements(requirements: str, installed: dict[str, str]) -> list[str]:
    """Linhas do requirements.txt nao atendidas: pacote ausente ou fora da faixa de versao."""
    missing = []
    for raw in requirements.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ";" in line:  # marcador de ambiente, ex.: pystray>=0.19; sys_platform == "win32"
            line, marker = (part.strip() for part in line.split(";", 1))
            if not _marker_applies(marker):
                continue
        match = re.match(r"([A-Za-z0-9][A-Za-z0-9_.-]*)(.*)", line)
        if not match:
            continue
        version = installed.get(_norm(match.group(1)))
        ok = version is not None
        if ok:
            have = _version(version)
            for op, wanted in re.findall(r"(>=|<)\s*(\d[\d.]*)", match.group(2)):
                if (op == ">=" and have < _version(wanted)) or (op == "<" and have >= _version(wanted)):
                    ok = False
        if not ok:
            missing.append(line)
    return missing


def install_command() -> list[str]:
    exe = Path(sys.executable)
    console = exe.with_name("python.exe")  # pythonw.exe (duplo clique) -> python.exe para o pip
    python = console if exe.name.lower() == "pythonw.exe" and console.exists() else exe
    return [str(python), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(REQUIREMENTS)]


def _tail(output: str, n: int = 12) -> str:
    lines = [ln.rstrip()[:160] for ln in output.splitlines() if ln.strip()]
    return "\n".join(lines[-n:]) or "(o pip não mostrou nenhuma mensagem)"


def _run_pip(root) -> subprocess.CompletedProcess | Exception:  # noqa: ANN001 - raiz do tkinter
    """Roda o pip com uma janelinha de progresso, sem console.

    Sem threads: o pip escreve num arquivo temporario e a janela so consulta se ele terminou. (Com uma
    thread, o coletor de lixo pode apagar um interpretador do Tcl fora da thread dele, e o Tcl aborta.)
    """
    import tempfile
    import tkinter as tk
    from tkinter import ttk

    win = tk.Toplevel(root)
    win.title("ALLtoMD")
    win.resizable(False, False)
    win.attributes("-topmost", True)
    win.protocol("WM_DELETE_WINDOW", lambda: None)  # nao fecha no meio da instalacao
    ttk.Label(win, text="Instalando as bibliotecas do ALLtoMD...\nLeva cerca de um minuto.",
              justify="center", padding=(28, 20, 28, 10)).pack()
    bar = ttk.Progressbar(win, mode="indeterminate", length=320)
    bar.pack(padx=28, pady=(0, 22))
    bar.start(12)
    win.update_idletasks()
    win.geometry(f"+{(win.winfo_screenwidth() - win.winfo_width()) // 2}"
                 f"+{(win.winfo_screenheight() - win.winfo_height()) // 3}")

    with tempfile.TemporaryFile() as output:
        command = install_command()
        try:
            proc = subprocess.Popen(
                command, stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env=dict(os.environ, PIP_NO_INPUT="1", PYTHONIOENCODING="utf-8"),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as exc:
            win.destroy()
            return exc

        def poll() -> None:
            if proc.poll() is None:
                root.after(200, poll)
            else:
                root.quit()

        root.after(200, poll)
        root.mainloop()
        win.destroy()
        output.seek(0)
        text = output.read().decode("utf-8", errors="replace")
    return subprocess.CompletedProcess(command, proc.returncode, text, "")


def ensure_requirements(script: Path, args: list[str]) -> bool:
    """True se pode seguir. Se faltar biblioteca, oferece instalar e reabre o ALLtoMD em seguida."""
    if not REQUIREMENTS.exists():
        return True
    missing = missing_requirements(REQUIREMENTS.read_text(encoding="utf-8"), installed_versions())
    if not missing:
        return True

    import tkinter as tk
    from tkinter import messagebox

    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            pass
    from .winmsg import set_window_icon

    root = tk.Tk()
    set_window_icon(root)
    root.withdraw()
    items = "\n".join(f"   • {m}" for m in missing)
    manual = (f"Para instalar à mão, rode o install.bat da pasta do projeto:\n{REQUIREMENTS.parent}\n\n"
              "Ou use o ALLtoMD.exe da página de Releases do GitHub, que já vem com tudo.")
    try:
        if os.environ.get(_RETRY_FLAG):
            messagebox.showerror("ALLtoMD", "A instalação terminou, mas este Python ainda não encontra:\n\n"
                                 f"{items}\n\n{manual}")
            return False
        if not messagebox.askyesno("ALLtoMD", "O ALLtoMD precisa instalar ou atualizar estas bibliotecas "
                                   f"do Python:\n\n{items}\n\nInstalar agora? Leva cerca de um minuto e usa a "
                                   "internet."):
            messagebox.showinfo("ALLtoMD", manual)
            return False
        outcome = _run_pip(root)
        if isinstance(outcome, Exception) or outcome.returncode != 0:
            detail = str(outcome) if isinstance(outcome, Exception) else _tail(outcome.stdout + outcome.stderr)
            messagebox.showerror("ALLtoMD", f"Não consegui instalar as bibliotecas:\n\n{detail}\n\n"
                                 "Se a rede da empresa bloqueia o pip, peça ajuda ao TI ou use o ALLtoMD.exe.\n\n"
                                 f"{manual}")
            return False
    finally:
        root.destroy()
    relaunch(script, args)
    return False


def relaunch(script: Path, args: list[str]) -> None:
    """Processo novo: enxerga as bibliotecas recem-instaladas (inclusive na pasta do usuario)."""
    subprocess.Popen([sys.executable, str(script), *args], env=dict(os.environ, **{_RETRY_FLAG: "1"}))
