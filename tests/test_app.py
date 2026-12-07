from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from mdconverter import app
from mdconverter.app import MARKER, run_files, run_folder, single_instance
from mdconverter.gui import lines, summary, text_report
from conftest import FIXTURES


@pytest.fixture
def no_trash(monkeypatch):
    """Nos testes, 'mandar para a Lixeira' apaga o arquivo e registra o nome."""
    sent: list[str] = []

    def fake(paths: list[Path]) -> list[str]:
        for p in paths:
            sent.append(p.name)
            p.unlink()
        return [p.name for p in paths]

    monkeypatch.setattr(app, "_discard", fake)
    return sent


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    for name in ("ticket_1743504.pdf", "manual.docx", "produtos_excel_br.csv", "protegido.pdf"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    (tmp_path / "fotos.zip").write_bytes(b"PK")
    (tmp_path / "~$manual.docx").write_bytes(b"lock")
    (tmp_path / "run.bat").write_text("@echo off\n", encoding="utf-8")  # sobra da versao 1
    (tmp_path / "minhas_notas.md").write_text("# minhas notas\n", encoding="utf-8")
    (tmp_path / "antigo.md").write_text(f"{MARKER} 1.0 · origem: antigo.pdf -->\n# velho\n", encoding="utf-8")
    return tmp_path


def test_converte_raiz_e_deixa_md_ao_lado(folder: Path, no_trash):
    report = run_folder(folder)
    assert sorted(r.source.name for r in report.converted) == [
        "manual.docx", "produtos_excel_br.csv", "ticket_1743504.pdf"]
    for name in ("manual.md", "produtos_excel_br.md", "ticket_1743504.md"):
        text = (folder / name).read_text(encoding="utf-8")
        assert text.startswith(MARKER)
    assert (folder / "ticket_1743504.pdf").exists()  # o original continua na raiz


def test_erro_claro_e_ignorados(folder: Path, no_trash):
    report = run_folder(folder)
    assert [r.source.name for r in report.failed] == ["protegido.pdf"]
    assert "senha" in report.failed[0].error
    assert ("fotos.zip", "Arquivo compactado (.zip): extraia o conteúdo nesta pasta.") in report.ignored
    assert [name for name, _ in report.ignored] == ["fotos.zip"]  # sem o ~$ do Word e o run.bat da v1


def test_limpa_md_antigo_gerado_mas_nunca_o_do_usuario(folder: Path, no_trash):
    report = run_folder(folder)
    assert report.removed == ["antigo.md"] and no_trash == ["antigo.md"]
    assert (folder / "minhas_notas.md").exists()


def test_md_some_quando_a_origem_sai(folder: Path, no_trash):
    run_folder(folder)
    (folder / "manual.docx").unlink()
    report = run_folder(folder)
    assert "manual.md" in report.removed
    assert not (folder / "manual.md").exists()


def test_segunda_execucao_nao_muda_nada(folder: Path, no_trash):
    run_folder(folder)
    before = {p.name: p.read_bytes() for p in folder.glob("*.md")}
    report = run_folder(folder)
    assert report.removed == []
    assert {p.name: p.read_bytes() for p in folder.glob("*.md")} == before


def test_nomes_iguais_com_extensoes_diferentes(tmp_path: Path, no_trash):
    shutil.copy(FIXTURES / "manual.docx", tmp_path / "relatorio.docx")
    shutil.copy(FIXTURES / "ticket_1743504.pdf", tmp_path / "relatorio.pdf")
    run_folder(tmp_path)
    assert (tmp_path / "relatorio (docx).md").exists() and (tmp_path / "relatorio (pdf).md").exists()


def test_arquivos_arrastados_preservam_md_do_usuario(tmp_path: Path):
    src = tmp_path / "ticket.pdf"
    shutil.copy(FIXTURES / "ticket_1743504.pdf", src)
    (tmp_path / "ticket.md").write_text("meu texto", encoding="utf-8")
    report = run_files([src])
    assert report.converted[0].output.name == "ticket (ALLtoMD).md"
    assert (tmp_path / "ticket.md").read_text(encoding="utf-8") == "meu texto"


def test_instancia_unica_por_pasta(tmp_path: Path):
    with single_instance(tmp_path) as first:
        assert first
        report = run_folder(tmp_path)
        assert report.busy
        assert summary(report)[0].startswith("Já existe")


def test_pasta_vazia_explica_o_que_fazer(tmp_path: Path):
    report = run_folder(tmp_path)
    title, _ = summary(report)
    assert title == "Nenhum arquivo para converter"
    assert "Formatos aceitos" in text_report(report)


def test_resumo_da_janela(folder: Path, no_trash):
    report = run_folder(folder)
    title, _ = summary(report)
    assert title == "⚠ 3 convertidos, 1 com erro"
    texts = [t for t, _ in lines(report)]
    assert any(t.startswith("✔ ticket_1743504.pdf → ticket_1743504.md") for t in texts)
    assert any("Removidos 1 .md antigos" in t for t in texts)


def test_linha_de_comando_sem_janela(folder: Path, no_trash, capsys):
    from mdconverter.__main__ import main

    code = main([str(folder), "--sem-janela"])
    out = capsys.readouterr().out
    assert code == 1  # houve um erro (o PDF com senha)
    assert "3 convertidos, 1 com erro" in out
