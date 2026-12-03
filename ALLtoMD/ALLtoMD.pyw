# Duplo clique (com Python instalado): converte os arquivos desta pasta sem abrir console.
# Quem nao tem Python usa o ALLtoMD.exe da pagina de Releases do GitHub, que faz o mesmo.
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

try:
    from mdconverter.deps import ensure_requirements  # so biblioteca padrao: roda mesmo sem as dependencias
except ImportError:
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(
        "ALLtoMD",
        "O ALLtoMD.pyw precisa ficar na pasta ALLtoMD do projeto, ao lado da pasta mdconverter.\n\n"
        "Para usar em qualquer pasta sem instalar nada, baixe o ALLtoMD.exe da página de Releases do GitHub.",
    )
    sys.exit(1)

if not ensure_requirements(Path(__file__).resolve(), sys.argv[1:]):
    sys.exit(1)

from mdconverter.__main__ import main  # noqa: E402

sys.exit(main(sys.argv[1:], default_folder=HERE))
