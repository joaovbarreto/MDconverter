"""Logica do modo bandeja que nao depende de interface (o icone so existe no Windows)."""

from __future__ import annotations

import shutil
from pathlib import Path

from mdconverter.tray import Signal, Watcher, load_config, save_config, trash_originals
from conftest import FIXTURES


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def _settle(w: Watcher, clock: Clock):
    """Faz polls ate a pasta 'assentar' (copias terminadas) e devolve o resultado."""
    out = None
    for _ in range(4):
        out = w.poll()
        clock.t += 1.5
    return out


def test_arquivo_novo_dispara_conversao_depois_que_a_copia_termina(tmp_path: Path):
    clock = Clock()
    w = Watcher(tmp_path, clock=clock)
    w.mark_all()
    assert _settle(w, clock) is None
    shutil.copy(FIXTURES / "manual.docx", tmp_path / "manual.docx")
    assert w.poll() is None  # acabou de aparecer: espera a pasta parar de mudar
    clock.t += 3
    assert w.poll() == [tmp_path / "manual.docx"]
    clock.t += 3
    assert w.poll() is None  # ja foi entregue


def test_varios_arquivos_chegando_juntos_viram_uma_conversao(tmp_path: Path):
    clock = Clock()
    w = Watcher(tmp_path, clock=clock)
    w.mark_all()
    shutil.copy(FIXTURES / "manual.docx", tmp_path / "a.docx")
    w.poll()
    clock.t += 1
    shutil.copy(FIXTURES / "planilha.xlsx", tmp_path / "b.xlsx")
    assert w.poll() is None
    clock.t += 3
    assert sorted(p.name for p in w.poll()) == ["a.docx", "b.xlsx"]


def test_arquivo_nao_suportado_avisa_uma_vez(tmp_path: Path):
    clock = Clock()
    w = Watcher(tmp_path, clock=clock)
    w.mark_all()
    (tmp_path / "fotos.zip").write_bytes(b"PK")
    w.poll()
    clock.t += 3
    assert w.poll() == []  # nada a converter, mas a janela mostra o "Ignorado"
    clock.t += 3
    assert w.poll() is None


def test_md_e_arquivos_do_programa_nao_disparam(tmp_path: Path):
    clock = Clock()
    w = Watcher(tmp_path, clock=clock)
    w.mark_all()
    (tmp_path / "resultado.md").write_text("x", encoding="utf-8")
    (tmp_path / "ALLtoMD.exe").write_bytes(b"MZ")
    assert _settle(w, clock) is None


def test_falha_so_tenta_de_novo_se_o_arquivo_mudar(tmp_path: Path):
    clock = Clock()
    (tmp_path / "ruim.pdf").write_bytes(b"nao e pdf")
    w = Watcher(tmp_path, clock=clock)
    w.mark_all()  # a conversao inicial ja tentou (e falhou)
    assert _settle(w, clock) is None
    (tmp_path / "ruim.pdf").write_bytes(b"agora outro conteudo")
    w.poll()
    clock.t += 3
    assert w.poll() == [tmp_path / "ruim.pdf"]


def test_segundo_duplo_clique_avisa_a_bandeja(tmp_path: Path):
    listener = Signal(tmp_path)
    listener.listen()
    assert not listener.fired()
    assert Signal(tmp_path).fire()
    assert listener.fired()
    assert not listener.fired()


def test_configuracao_salva(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert trash_originals(load_config()) is True
    save_config({"originais_para_lixeira": False})
    assert trash_originals(load_config()) is False
