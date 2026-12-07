"""Checklist do guia de refatoracao, aplicado aos PDFs de teste (tools/make_fixtures.py)."""

from __future__ import annotations

import json
import re

import pytest

from mdconverter.result import ConversionError
from conftest import FIXTURES, convert


def md(name: str) -> str:
    return convert(name).markdown


def code_blocks(text: str, lang: str) -> list[str]:
    return re.findall(rf"```{lang}\n(.*?)\n```", text, flags=re.S)


def table_rows(text: str, header: str) -> list[list[str]]:
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("|") and header in ln)
    rows = []
    for ln in lines[start:]:
        if not ln.startswith("|"):
            break
        rows.append([c.strip() for c in re.split(r"(?<!\\)\|", ln.strip())[1:-1]])
    return rows


class TestDiarioTecnico:
    def test_callouts_viram_texto_e_lista(self):
        text = md("diario_citel.pdf")
        assert "**Visão geral**" in text
        assert "**Cuidados e pontos em aberto**" in text
        assert "- As chamadas usam autenticação por token renovado a cada 24 horas." in text
        assert not re.search(r"\|\s*Visão geral", text)

    def test_tabela_zebrada_completa(self):
        rows = table_rows(md("diario_citel.pdf"), "Onde vai o centerCode")
        assert rows[0] == ["#", "Fluxo", "Endpoint", "Onde vai o centerCode"]
        body = [r for r in rows[2:]]
        assert [r[0] for r in body] == ["1", "2", "3", "4", "5", "6"]
        assert all(len(r) == 4 and all(r) for r in body)
        assert body[0][2] == "`POST / PUT /customer/v2/`"

    def test_payloads_json_completos_e_validos(self):
        blocks = code_blocks(md("diario_citel.pdf"), "json")
        assert len(blocks) == 6
        for block in blocks:
            json.loads(block)
        assert '"price": 89.90' in md("diario_citel.pdf")  # numero preservado como no PDF

    def test_secoes_com_badge_numeradas(self):
        text = md("diario_citel.pdf")
        for title in ("1. Lojista cadastrado no ERP", "2. Produto na vitrine", "3. Estoque disponível",
                      "4. Pedidos do dia"):
            assert f"## {title}" in text
        assert "não têm CD. 2" not in text

    def test_codigo_inline_em_fonte_type3(self):
        text = md("diario_citel.pdf")
        assert "pelo `centerCode`, que deve acompanhar" in text
        assert "`CFG_SLDEMP`" in text and "`JSM_CPGPLA`" in text

    def test_cabecalho_e_rodape_removidos(self):
        text = md("diario_citel.pdf")
        assert "Página 1 de 3" not in text and "Uso interno" not in text

    def test_paragrafo_nao_quebra_no_codigo_inline(self):
        assert "O vínculo com a loja é feito pelo `centerCode` e a tabela de origem é `JSM_CPGPLA`." in md(
            "diario_citel.pdf")


class TestRequisito472142:
    def test_23_selects_um_por_linha(self):
        blocks = code_blocks(md("requisito_472142.pdf"), "sql")
        assert len(blocks) == 1
        lines = blocks[0].splitlines()
        assert len(lines) == 23
        assert all(re.fullmatch(r"SELECT \* FROM [A-Z_]+;", ln) for ln in lines)

    def test_itens_de_lista_nao_quebram(self):
        text = md("requisito_472142.pdf")
        assert ("- **Estoque**: a consulta deve considerar o saldo disponível por empresa, descontando reservas "
                "de pedidos ainda não faturados e bloqueios de qualidade, e retornar a data da última atualização "
                "do saldo.") in text
        for item in ("- **Preço**:", "- **Cliente**:", "- **Pedido**:"):
            assert item in text

    def test_lista_numerada(self):
        text = md("requisito_472142.pdf")
        assert "\n1. Toda consulta deve registrar log" in text
        assert "\n2. Respostas com mais de 500 itens devem ser paginadas, com o número da página" in text


class TestRequisito476073:
    def test_secoes_viram_subtitulos(self):
        text = md("requisito_476073.pdf")
        for sec in ("1. CLIENTE", "2. PRODUTO", "3. PEDIDO"):
            assert f"## {sec}" in text

    def test_tags_intactas_em_itens_inteiros(self):
        text = md("requisito_476073.pdf")
        assert ("- Bloquear clientes com títulos vencidos há mais de 30 dias [CFG_BLQVENC], exceto quando o "
                "gerente autorizar manualmente.") in text
        assert len(re.findall(r"\[CFG_[A-Z]+\]", text)) == 7


class TestTicket:
    def test_metadados_lado_a_lado_legiveis(self):
        text = md("ticket_1743504.pdf")
        assert "**Operador:** MARIA SOUZA | **Cliente:** 0101 - MERCADO BOM PREÇO | **Requisito:** 472142" in text
        assert "**Situação:** Em atendimento" in text

    def test_historico_sem_bordas_vira_tabela(self):
        rows = table_rows(md("ticket_1743504.pdf"), "Ocorrência")
        assert rows[0] == ["Data", "Usuário", "Ocorrência"]
        assert len(rows) == 5

    def test_itens_continuos(self):
        assert ("- O serviço de integração está ativo e respondendo, mas os logs mostram erro de autenticação em "
                "todas as chamadas feitas depois das 23h50.") in md("ticket_1743504.pdf")


def test_duas_colunas_em_ordem_de_leitura():
    text = md("duas_colunas.pdf")
    left_end = text.index("Fim do texto da primeira coluna")
    right_start = text.index("Coluna da direita começa aqui")
    assert left_end < right_start
    assert "Uso interno" not in text


def test_tabela_longa_unida_entre_paginas():
    rows = table_rows(md("tabela_longa.pdf"), "Código")
    assert len(rows) == 62  # cabecalho + separador + 60 linhas
    assert sum(1 for r in rows if r[0] == "Código") == 1


def test_pagina_escaneada_lida_por_ocr_e_avisada():
    result = convert("escaneado.pdf")  # imagem de 60 dpi, de proposito ruim
    assert "Página com texto normal" in result.markdown
    assert "<!-- página 2: texto lido por OCR, confira nomes e números -->" in result.markdown
    assert "Requisito 476073" in result.markdown
    assert result.warnings == ["Páginas lidas por OCR (confira nomes e números): 2."]


class TestOCR:
    def test_escaneamento_torto_e_sujo(self):
        text = md("escaneado_200dpi.pdf")
        assert "# Requisito 476073" in text
        assert "## 1. CLIENTE" in text and "## 2. PRODUTO" in text
        assert "- Validar limite de crédito antes de liberar o pedido" in text
        assert "- Bloquear clientes com títulos vencidos há mais de 30 dias" in text
        assert "gerente autorizar manualmente." in text  # linha quebrada voltou para o item
        assert len(re.findall(r"\[CFG_[A-Z]+\]", text)) >= 6  # sublinhado que o OCR perde e restaurado
        assert "`" not in text  # texto de OCR nao vira codigo

    def test_foto_deitada_e_girada_e_lida(self):
        result = convert("foto_documento.jpg")
        assert result.details == "imagem lida por OCR"
        assert "Requisito 476073" in result.markdown
        assert "[CFG_LIMCRED]" in result.markdown


def test_pdf_com_senha_tem_mensagem_clara():
    from mdconverter.pdf import convert_pdf

    with pytest.raises(ConversionError, match="senha"):
        convert_pdf(FIXTURES / "protegido.pdf")


def test_pdf_corrompido(tmp_path):
    from mdconverter.pdf import convert_pdf

    bad = tmp_path / "ruim.pdf"
    bad.write_bytes(b"isto nao e um pdf")
    with pytest.raises(ConversionError, match="não é um PDF válido"):
        convert_pdf(bad)


@pytest.mark.parametrize("name", ["diario_citel.pdf", "requisito_472142.pdf", "ticket_1743504.pdf",
                                  "duas_colunas.pdf", "tabela_longa.pdf"])
def test_linhas_curtas_para_o_claude_code(name):
    for line in md(name).splitlines():
        assert len(line) <= (1500 if line.startswith("|") else 1000)


def test_marcadores_de_pagina():
    text = md("diario_citel.pdf")
    assert "<!-- página 2 -->" in text and "<!-- página 3 -->" in text


def test_links_viram_markdown_sem_duplicar_enderecos_visiveis():
    text = md("links.pdf")
    assert "consulte a [documentação da API de pedidos](https://example.com/docs/api-pedidos) e confirme" in text
    # link quebrado em tres linhas continua um link so
    assert ("[manual de cadastro de clientes e fornecedores da empresa]"
            "(https://example.com/manuais/cadastro-de-clientes), revisado em 2025.") in text
    assert "Portal: https://portal.example.com/inicio\n" in text  # endereco visivel nao vira [url](url)
    assert "Dúvidas: suporte@example.com ou leia os [termos de uso](https://example.com/termos)." in text
    assert "Atalho interno: ir para o fim." in text  # link interno do documento fica so o texto
    assert "| ERP | [Manual do ERP](https://example.com/erp) |" in text


class TestRelatorioDiagramado:
    """Relatorio com tema escuro gerado pelo WeasyPrint: cards, letras espacadas, grafico de barras."""

    def test_letras_espacadas_viram_palavras(self):
        text = md("relatorio_diagramado.pdf")
        assert "RELATÓRIO ESTRATÉGICO · USO INTERNO" in text
        assert "CONCLUSÃO CENTRAL" in text and "DECOMPOSIÇÃO DAS DIMENSÕES" in text

    def test_numero_de_secao_vira_titulo_e_destaque_vira_paragrafo(self):
        text = md("relatorio_diagramado.pdf")
        assert "## 01 Diagnóstico em uma página" in text and "## 02 Nota detalhada por dimensão" in text
        assert "[^01]" not in text
        assert "\nA operação não tem um problema de demanda." in text  # texto grande de destaque, nao titulo

    def test_cards_de_indicadores_com_legendas(self):
        text = md("relatorio_diagramado.pdf")
        assert "- **8.2** — Nota geral do projeto\n- **12** — Anos de operação" in text
        assert "- **R$ 1,2 mi** — Faturamento mensal estimado" in text
        assert "- **2,3 dias** — Prazo médio de entrega (Capitais do Sudeste.)" in text

    def test_travessoes_desenhados_viram_lista(self):
        text = md("relatorio_diagramado.pdf")
        assert "- **O gargalo é o faturamento.** Pedidos aprovados esperam" in text
        assert text.count("\n- **") >= 10

    def test_travessao_que_continua_a_frase_nao_vira_item(self):
        assert "pelo time de suporte — analista de operações há oito anos" in md("relatorio_diagramado.pdf")

    def test_grafico_de_barras_vira_lista_rotulo_valor(self):
        text = md("relatorio_diagramado.pdf")
        assert ("- Estabilidade da integração: 9.2\n"
                "- Qualidade do cadastro de produtos e das fichas técnicas: 5.5\n"
                "- Velocidade de faturamento: 4.0\n") in text

    def test_tabela_sobre_fundo_escuro_sem_palavras_cortadas(self):
        rows = table_rows(md("relatorio_diagramado.pdf"), "Comissão")
        assert rows[0] == ["Canal", "Comissão", "Frete médio", "Prazo de repasse"]
        assert rows[3] == ["Marketplace A", "16% + R$ 5,00 por pedido", "R$ 22,00", "30 dias"]
        assert len(rows) == 6


def test_formulario_em_caixas_vira_texto_corrido():
    text = md("formulario.pdf")
    assert "## ATIVIDADE 1 IDENTIFICANDO MOMENTOS DE CALMA" in text
    assert "**Quais atividades trouxeram tranquilidade nos últimos meses?**\n\nCaminhar no parque" in text
    assert "Registro" not in text and "|" not in text
