"""Modo bandeja: o ALLtoMD fica perto do relogio vigiando a pasta e converte sozinho o que chegar.

A logica de vigiar (Watcher) nao depende de interface e e testada a parte. A interface usa um unico
interpretador Tk (escondido) na thread principal, onde tambem rodam as conversoes; o icone da bandeja
(pystray) roda na sua propria thread e so manda comandos por uma fila.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from .app import Report, log, log_path, process_folder, scan, single_instance

POLL_MS = 1500
QUIET = 2.0  # segundos sem mudanca na pasta antes de converter (copias de varios arquivos chegam juntas)


# --- configuracao -----------------------------------------------------------------------------------

def _config_path() -> Path:
    return log_path().parent / "config.json"


def load_config() -> dict:
    try:
        return json.loads(_config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_config(cfg: dict) -> None:
    try:
        path = _config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        log.warning("Nao consegui salvar a configuracao: %s", exc)


def trash_originals(cfg: dict) -> bool:
    return bool(cfg.get("originais_para_lixeira", True))


# --- vigia da pasta ---------------------------------------------------------------------------------

def _signature(path: Path) -> tuple[int, float] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_size, st.st_mtime


class Watcher:
    """Diz quando ha arquivos novos ou alterados na pasta, prontos (copia terminada) para converter."""

    def __init__(self, folder: Path, clock: Callable[[], float] = time.monotonic, quiet: float = QUIET) -> None:
        self.folder = folder
        self.clock = clock
        self.quiet = quiet
        self.handled: dict[str, tuple[int, float]] = {}
        self._last: dict[str, tuple[int, float] | None] = {}
        self._changed_at = clock()

    def _current(self) -> dict[str, tuple[int, float] | None]:
        sources, ignored = scan(self.folder)
        names = [p.name for p in sources] + [name for name, _ in ignored]
        return {name: _signature(self.folder / name) for name in names}

    def poll(self) -> list[Path] | None:
        """Arquivos conversiveis a processar agora, ou None se nada mudou ou a pasta ainda esta mexendo."""
        now = self.clock()
        current = self._current()
        if current != self._last:
            self._last = current
            self._changed_at = now
            return None
        if now - self._changed_at < self.quiet:
            return None
        pending = [name for name, sig in current.items() if sig is not None and self.handled.get(name) != sig]
        if not pending:
            return None
        for name in pending:  # ignorados e falhas so voltam a disparar se o arquivo mudar
            self.handled[name] = current[name]  # type: ignore[assignment]
        sources, _ = scan(self.folder)
        ready = [p for p in sources if p.name in pending]
        return ready or []

    def mark_all(self) -> None:
        """Depois de uma conversao: o que ficou na pasta (falhas, ignorados) ja foi visto."""
        self._last = self._current()
        self._changed_at = self.clock()
        for name, sig in self._last.items():
            if sig is not None:
                self.handled[name] = sig


# --- sinal entre processos (segundo duplo clique avisa o que ja esta na bandeja) -------------------

def _key(folder: Path) -> str:
    return hashlib.sha1(str(folder.resolve()).lower().encode("utf-8")).hexdigest()[:16]


class Signal:
    """Evento nomeado do Windows (ou arquivo-sinal em outros sistemas)."""

    def __init__(self, folder: Path) -> None:
        self.name = f"Local\\ALLtoMD-agora-{_key(folder)}"
        self.flag = Path(os.environ.get("TEMP", "/tmp")) / f"alltomd-agora-{_key(folder)}"
        self.handle = None
        if os.name == "nt":
            import ctypes

            self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._k32.CreateEventW.restype = ctypes.c_void_p
            self._k32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
            self._k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            self._k32.SetEvent.argtypes = [ctypes.c_void_p]

    def listen(self) -> None:
        if os.name == "nt":
            self.handle = self._k32.CreateEventW(None, False, False, self.name)  # reinicio automatico

    def fired(self) -> bool:
        if os.name == "nt":
            return bool(self.handle) and self._k32.WaitForSingleObject(self.handle, 0) == 0
        if self.flag.exists():
            self.flag.unlink(missing_ok=True)
            return True
        return False

    def fire(self) -> bool:
        if os.name == "nt":
            handle = self._k32.CreateEventW(None, False, False, self.name)
            if not handle:
                return False
            self._k32.SetEvent(handle)
            self._k32.CloseHandle(handle)
            return True
        self.flag.touch()
        return True


# --- atalhos do Windows (Iniciar com o Windows, Enviar para) --------------------------------------

def _launch_command(extra: list[str]) -> tuple[str, str]:
    """(programa, argumentos) para abrir o ALLtoMD: o .exe, ou pythonw + ALLtoMD.pyw."""
    if getattr(sys, "frozen", False):
        target, args = sys.executable, []
    else:
        exe = Path(sys.executable)
        gui = exe.with_name("pythonw.exe")
        target = str(gui if gui.exists() else exe)
        args = [str(Path(sys.argv[0]).resolve())]
    return target, subprocess.list2cmdline(args + extra)


def _special(folder: str) -> Path:
    return Path(os.environ.get("APPDATA", str(Path.home()))) / "Microsoft" / "Windows" / folder


def startup_link() -> Path:
    return _special("Start Menu/Programs/Startup") / "ALLtoMD.lnk"


def sendto_link() -> Path:
    return _special("SendTo") / "ALLtoMD.lnk"


def make_shortcut(link: Path, extra: list[str], workdir: Path | None = None) -> bool:
    target, args = _launch_command(extra)
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:A_LNK);"
          "$s.TargetPath=$env:A_TGT;$s.Arguments=$env:A_ARGS;$s.WorkingDirectory=$env:A_WD;"
          "$s.IconLocation=$env:A_TGT;$s.Save()")
    env = dict(os.environ, A_LNK=str(link), A_TGT=target, A_ARGS=args, A_WD=str(workdir or Path(target).parent))
    try:
        link.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       env=env, capture_output=True, timeout=60, check=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return link.exists()
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Nao consegui criar o atalho %s: %s", link, exc)
        return False


def remove_shortcut(link: Path) -> None:
    try:
        link.unlink(missing_ok=True)
    except OSError as exc:
        log.warning("Nao consegui remover o atalho %s: %s", link, exc)


# --- aplicativo da bandeja --------------------------------------------------------------------------

def _icon_image():  # noqa: ANN202 - imagem do Pillow
    from PIL import Image

    return Image.open(Path(__file__).with_name("assets") / "alltomd.png")


def run_tray(folder: Path, silent: bool = False) -> int:
    """Converte a pasta agora e continua na bandeja vigiando ate o usuario escolher Sair."""
    import pystray  # so no Windows (no Linux precisa de tela X); quem chama trata a falta
    import tkinter as tk

    from . import gui
    from .winmsg import set_window_icon

    with single_instance(folder) as acquired:
        if not acquired:
            # Ja tem um ALLtoMD vigiando esta pasta: pede para ele converter agora e mostrar o resultado.
            Signal(folder).fire()
            return 0
        signal = Signal(folder)
        signal.listen()
        cfg = load_config()
        if not cfg.get("enviar_para_configurado") and os.name == "nt":
            make_shortcut(sendto_link(), [])
            cfg["enviar_para_configurado"] = True
            save_config(cfg)

        gui._prepare_windows()  # noqa: SLF001
        root = tk.Tk()
        root.withdraw()
        set_window_icon(root)
        commands: queue.Queue[str] = queue.Queue()
        watcher = Watcher(folder)
        state = {"showing": False}

        def convert(sources: list[Path] | None, show_empty: bool) -> None:
            report: Report = process_folder(folder, sources=sources, keep_originals=not trash_originals(cfg))
            report.watching = True
            watcher.mark_all()
            if report.results or show_empty:
                state["showing"] = True
                try:
                    gui.show(report, master=root)
                finally:
                    state["showing"] = False

        def toggle(key: str) -> Callable:
            def action(icon, item) -> None:  # noqa: ANN001
                if key == "lixeira":
                    cfg["originais_para_lixeira"] = not trash_originals(cfg)
                    save_config(cfg)
                elif key == "inicio":
                    if startup_link().exists():
                        remove_shortcut(startup_link())
                    else:
                        make_shortcut(startup_link(), ["--bandeja", str(folder)], folder)
                elif key == "enviar":
                    if sendto_link().exists():
                        remove_shortcut(sendto_link())
                    else:
                        make_shortcut(sendto_link(), [])
                icon.update_menu()
            return action

        menu = pystray.Menu(
            pystray.MenuItem("Abrir pasta", lambda: commands.put("abrir"), default=True),
            pystray.MenuItem("Converter agora", lambda: commands.put("agora")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Originais convertidos vão para a Lixeira", toggle("lixeira"),
                             checked=lambda item: trash_originals(cfg)),
            pystray.MenuItem("Iniciar com o Windows", toggle("inicio"),
                             checked=lambda item: startup_link().exists(), visible=os.name == "nt"),
            pystray.MenuItem("Mostrar no menu \"Enviar para\"", toggle("enviar"),
                             checked=lambda item: sendto_link().exists(), visible=os.name == "nt"),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair", lambda: commands.put("sair")),
        )
        title = f"ALLtoMD: vigiando {folder.name}"
        if os.name != "nt":  # o backend X11 so aceita latin-1 no titulo
            title = title.encode("latin-1", "replace").decode("latin-1")
        icon = pystray.Icon("ALLtoMD", _icon_image(), title, menu)
        icon.run_detached()

        def tick() -> None:
            stop = False
            try:
                while not commands.empty():
                    cmd = commands.get_nowait()
                    if cmd == "sair":
                        stop = True
                        root.quit()
                        return
                    if cmd == "abrir":
                        gui._open_folder(folder)  # noqa: SLF001
                    elif cmd == "agora" and not state["showing"]:
                        convert(None, show_empty=True)
                if state["showing"]:
                    return
                if signal.fired():
                    convert(None, show_empty=True)
                    return
                ready = watcher.poll()
                if ready is not None:  # chegou arquivo (conversivel ou nao): converte e mostra o resultado
                    convert(ready, show_empty=True)
            except Exception:  # noqa: BLE001 - a bandeja nunca pode morrer por causa de um arquivo
                log.exception("Erro no modo bandeja")
            finally:
                if not stop:
                    root.after(POLL_MS, tick)

        log.info("Bandeja: vigiando %s", folder)
        root.after(10, lambda: convert(None, show_empty=not silent))
        if silent:
            root.after(1500, lambda: _notify(icon, f"Vigiando a pasta {folder.name}: é só colocar os arquivos nela."))
        root.after(POLL_MS, tick)
        leave = os.environ.get("ALLTOMD_SAIR_APOS")  # testes automaticos do .exe
        if leave:
            root.after(int(float(leave) * 1000), root.quit)
        try:
            root.mainloop()
        finally:
            try:
                icon.stop()
            except Exception:  # noqa: BLE001
                pass
            root.destroy()
        log.info("Bandeja: encerrada")
    _exit_when_stuck()
    return 0


def _exit_when_stuck() -> None:
    """A thread do icone as vezes nao termina (ex.: sem area de notificacao): sai mesmo assim."""
    import logging
    import threading

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if not any(t.is_alive() and not t.daemon for t in threading.enumerate() if t is not threading.main_thread()):
            return
        time.sleep(0.1)
    logging.shutdown()
    os._exit(0)


def _notify(icon, message: str) -> None:  # noqa: ANN001
    try:
        icon.notify(message, "ALLtoMD")
    except Exception:  # noqa: BLE001 - notificacao e opcional
        pass
