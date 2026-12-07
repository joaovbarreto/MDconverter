from __future__ import annotations

import sys

import pytest

from mdconverter.result import ConversionError
from conftest import convert


def test_docx_ordem_formatacao_e_conteudos_escondidos():
    text = convert("manual.docx").markdown
    assert text.startswith("# Manual de Integração")
    assert "**negrito**, *itálico* e o campo `CFG_SLDEMP`." in text
    # a tabela fica onde estava, entre os dois paragrafos
    assert text.index("Parágrafo entre a lista") < text.index("| Campo | Tipo | Descrição |") < text.index(
        "Parágrafo depois da tabela")
    assert "Código da loja \\| filial" in text  # pipe escapado nao quebra a tabela
    assert "Texto dentro de um controle de conteúdo." in text
    assert "[a documentação](https://example.com/docs)" in text
    assert "1. Primeiro passo do fluxo" in text


def test_docx_invalido(tmp_path):
    from mdconverter.formats.docx import convert_docx

    fake = tmp_path / "antigo.docx"
    fake.write_bytes(b"\xd0\xcf\x11\xe0 documento antigo")
    with pytest.raises(ConversionError, match="Salvar como"):
        convert_docx(fake)


def test_pptx_slides_niveis_tabela_e_notas():
    result = convert("apresentacao.pptx")
    text = result.markdown
    assert result.details == "3 slides"
    assert "## Slide 2: Escopo" in text
    assert "- Cadastro de clientes\n  - Somente lojistas ativos\n- Pedidos do dia" in text
    assert "| Homologação | 15/12 |" in text
    assert "**Notas do apresentador:** Lembrar de validar o token." in text


def test_xlsx_valores_como_no_excel():
    result = convert("planilha.xlsx")
    text = result.markdown
    assert "| Sudeste | 120000 | 18% | 2025-12-01 |" in text
    assert "| Sul | 45000.5 | -2% | 2025-12-01 14:30 |" in text
    assert "=SUM(B2:B3)" in text  # formula sem valor calculado aparece como formula
    assert "Observação \\| importante | Observação \\| importante" in text  # celula mesclada
    assert "## Parâmetros (oculta)" in text
    assert "Abas vazias: Vazia." in text


def test_csv_do_excel_brasileiro_cp1252_ponto_e_virgula():
    text = convert("produtos_excel_br.csv").markdown
    assert "| Código | Descrição | Preço |" in text
    assert "| 002 | Açúcar refinado; 1kg | 5,49 |" in text


def test_csv_utf8_virgula():
    assert "| 001 | Café torrado 500g | 18,90 |" in convert("produtos_utf8.csv").markdown


def test_html_limpo():
    text = convert("pagina.html").markdown
    assert text.startswith("# Página de teste")
    assert "alert(1)" not in text and "color:red" not in text
    assert "- Item A\n  - Sub item\n- Item B" in text
    assert "```\nSELECT * FROM CFG_SLDEMP;\n```" in text
    assert "| Junta \\| duas |  |" in text


def test_txt_cp1252():
    text = convert("notas_cp1252.txt").markdown
    assert "Anotações da reunião" in text and "Ação: revisar cadastro" in text


def test_rtf_acentos():
    text = convert("documento.rtf").markdown
    assert "Preço e ação." in text


def test_eml_cabecalhos_corpo_e_anexos():
    text = convert("mensagem.eml").markdown
    assert text.startswith("# Pedido não integrado")
    assert "- **De:** Maria <maria@example.com>" in text
    assert "- **Anexos:** log.pdf" in text
    assert "O pedido 998877 não entrou no ERP." in text


def test_pptx_hyperlink(tmp_path):
    from pptx import Presentation

    from mdconverter.formats.pptx import convert_pptx

    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Links"
    paragraph = slide.placeholders[1].text_frame.paragraphs[0]
    paragraph.add_run().text = "Veja o "
    link = paragraph.add_run()
    link.text = "manual do ERP"
    link.hyperlink.address = "https://example.com/erp"
    paragraph.add_run().text = " antes."
    prs.save(tmp_path / "links.pptx")
    assert "Veja o [manual do ERP](https://example.com/erp) antes." in convert_pptx(tmp_path / "links.pptx").markdown


def test_xlsx_hyperlink(tmp_path):
    import openpyxl

    from mdconverter.formats.xlsx import convert_xlsx

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Sistema", "Manual"])
    ws.append(["ERP", "Manual do ERP"])
    ws["B2"].hyperlink = "https://example.com/erp"
    wb.save(tmp_path / "links.xlsx")
    assert "| ERP | [Manual do ERP](https://example.com/erp) |" in convert_xlsx(tmp_path / "links.xlsx").markdown


def test_xls_antigo_lido_direto():
    result = convert("planilha.xls")
    assert "| Sudeste | 120000 | 18% | 2025-12-01 |" in result.markdown
    assert "Observação \\| importante | Observação \\| importante" in result.markdown  # celula mesclada
    assert result.details == "2 abas"


@pytest.mark.parametrize("name", ["manual.doc", "manual.odt"])
def test_doc_antigo_pelo_office_ou_libreoffice(name):
    from mdconverter.formats.legacy import _soffice

    if _soffice() is None and sys.platform != "win32":
        with pytest.raises(ConversionError, match="LibreOffice"):
            convert(name)
        return
    try:
        result = convert(name)
    except ConversionError as exc:  # Windows sem Office nem LibreOffice (ex.: CI): explica o que fazer
        assert "Word ou o LibreOffice" in str(exc)
        return
    assert "**negrito**, *itálico* e o campo `CFG_SLDEMP`." in result.markdown
    assert "convertido pelo" in result.details


def test_ppt_antigo():
    from mdconverter.formats.legacy import _soffice

    try:
        result = convert("apresentacao.ppt")
    except ConversionError as exc:
        assert _soffice() is None and "PowerPoint ou o LibreOffice" in str(exc)
        return
    assert "## Slide 2: Escopo" in result.markdown and result.details.startswith("3 slides")


def test_eml_com_anexos_convertidos():
    result = convert("com_anexos.eml")
    text = result.markdown
    assert result.details == "2 anexos convertidos"
    assert "## Anexo: requisito 476073.pdf" in text and "#### 1. CLIENTE" in text
    assert "## Anexo: parametros.xlsx" in text and "| Sudeste | 120000 | 18% |" in text
    assert "Anexo: logo.png" not in text  # imagem anexada (logo/assinatura) nao vira texto


def test_formato_antigo_sem_office_nem_libreoffice_explica(monkeypatch):
    from conftest import FIXTURES
    from mdconverter.formats import legacy

    monkeypatch.setattr(legacy, "_soffice", lambda: None)
    monkeypatch.setattr(legacy, "_via_office", lambda *a: "New-Object : Cannot load COM type Word.Application.")
    with pytest.raises(ConversionError, match="é preciso ter o Word ou o LibreOffice"):
        legacy.convert_legacy(FIXTURES / "manual.doc")
