from __future__ import annotations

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
