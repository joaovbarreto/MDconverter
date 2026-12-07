from __future__ import annotations

import os
import shutil
import time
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

    def fake(path: Path) -> bool:
        sent.append(path.name)
        path.unlink()
        return True

    monkeypatch.setattr(app, "to_trash", fake)
    return sent


def _age(path: Path, seconds: float = 3600) -> None:
    """Simula um .md gerado numa conversao anterior (mais velho que STALE_AFTER)."""
    old = time.time() - seconds
    os.utime(path, (old, old))


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    for name in ("ticket_1743504.pdf", "manual.docx", "produtos_excel_br.csv", "protegido.pdf"):
        shutil.copy(FIXTURES / name, tmp_path / name)
    (tmp_path / "fotos.zip").write_bytes(b"PK")
    (tmp_path / "~$manual.docx").write_bytes(b"lock")
    (tmp_path / "run.bat").write_text("@echo off\n", encoding="utf-8")  # sobra da versao 1
    (tmp_path / "minhas_notas.md").write_text("# minhas notas\n", encoding="utf-8")
    (tmp_path / "antigo.md").write_text(f"{MARKER} 1.0 · origem: antigo.pdf -->\n# velho\n", encoding="utf-8")
    _age(tmp_path / "antigo.md")
    _age(tmp_path / "minhas_notas.md")
    return tmp_path


def test_converte_deixa_md_na_raiz_e_original_vai_para_a_lixeira(folder: Path, no_trash):
    report = run_folder(folder)
    assert sorted(r.source.name for r in report.converted) == [
        "manual.docx", "produtos_excel_br.csv", "ticket_1743504.pdf"]
    for name in ("manual.md", "produtos_excel_br.md", "ticket_1743504.md"):
        assert (folder / name).read_text(encoding="utf-8").startswith(MARKER)
    assert sorted(report.trashed) == ["manual.docx", "produtos_excel_br.csv", "ticket_1743504.pdf"]
    assert not (folder / "manual.docx").exists()
    assert (folder / "protegido.pdf").exists()  # o que falhou fica na pasta para o usuario ver


def test_manter_originais(folder: Path, no_trash):
    report = run_folder(folder, keep_originals=True)
    assert report.trashed == [] and (folder / "manual.docx").exists()


def test_md_antigo_vai_para_a_lixeira_mas_nunca_o_do_usuario(folder: Path, no_trash):
    report = run_folder(folder)
    assert report.removed == ["antigo.md"] and "antigo.md" in no_trash
    assert (folder / "minhas_notas.md").exists()


def test_cada_conversao_limpa_os_md_da_anterior(folder: Path, no_trash):
    run_folder(folder)
    _age(folder / "manual.md")
    shutil.copy(FIXTURES / "planilha.xlsx", folder / "planilha.xlsx")
    report = run_folder(folder)
    assert [r.source.name for r in report.converted] == ["planilha.xlsx"]
    assert "manual.md" in report.removed and not (folder / "manual.md").exists()
    assert (folder / "planilha.md").exists()


def test_conversoes_seguidas_nao_apagam_o_resultado_recente(folder: Path, no_trash):
    run_folder(folder)
    shutil.copy(FIXTURES / "planilha.xlsx", folder / "planilha.xlsx")
    report = run_folder(folder)  # segundos depois: manual.md ainda e recente
    assert "manual.md" not in report.removed and (folder / "manual.md").exists()


def test_md_do_usuario_com_mesmo_nome_nao_e_sobrescrito(tmp_path: Path, no_trash):
    shutil.copy(FIXTURES / "manual.docx", tmp_path / "manual.docx")
    (tmp_path / "manual.md").write_text("minhas anotações", encoding="utf-8")
    report = run_folder(tmp_path)
    assert report.converted[0].output.name == "manual (ALLtoMD).md"
    assert (tmp_path / "manual.md").read_text(encoding="utf-8") == "minhas anotações"


def test_erro_claro_e_ignorados(folder: Path, no_trash):
    report = run_folder(folder)
    assert [r.source.name for r in report.failed] == ["protegido.pdf"]
    assert "senha" in report.failed[0].error
    assert ("fotos.zip", "Arquivo compactado (.zip): extraia o conteúdo nesta pasta.") in report.ignored
    assert [name for name, _ in report.ignored] == ["fotos.zip"]  # sem o ~$ do Word e o run.bat da v1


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
    assert any(t.startswith(".md de conversões anteriores enviados para a Lixeira: antigo.md") for t in texts)
    assert any(t.startswith("Originais convertidos enviados para a Lixeira:") for t in texts)


def test_linha_de_comando_sem_janela(folder: Path, no_trash, capsys):
    from mdconverter.__main__ import main

    code = main([str(folder), "--sem-janela"])
    out = capsys.readouterr().out
    assert code == 1  # houve um erro (o PDF com senha)
    assert "3 convertidos, 1 com erro" in out
