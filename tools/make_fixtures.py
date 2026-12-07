"""Gera os arquivos de teste em tests/fixtures/.

Os PDFs imitam os documentos reais que deram problema na versao anterior
(diario tecnico de integracao, requisitos, ticket de relatorio Delphi):
caixas de destaque com fundo colorido, tabelas zebradas sem bordas
verticais, numeros de secao em "badge", marcadores de lista vetoriais,
JSON em fonte monoespacada Type3, SQL em sequencia, metadados lado a lado,
cabecalho/rodape repetidos, duas colunas e pagina escaneada.

Requer (so para desenvolvimento): playwright com Chromium, fonttools,
python-docx, python-pptx, openpyxl e pymupdf.

    python tools/make_fixtures.py
"""

from __future__ import annotations

import csv
import glob
import io
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures"

MONO_SRC = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf"


def _restricted_mono_font(dest: Path) -> Path:
    """Copia de uma fonte mono com nome neutro e incorporacao proibida.

    O Chrome (Skia) nao pode embutir uma fonte assim e a exporta como Type3
    sem nome util ("Unnamed-T3" no PyMuPDF): o cenario real em que a
    deteccao de codigo pelo nome da fonte falha.
    """
    from fontTools.ttLib import TTFont

    font = TTFont(MONO_SRC)
    font["OS/2"].fsType = 0x0002
    names = {1: "CodeFace", 2: "Regular", 3: "CodeFace-Regular", 4: "CodeFace Regular",
             6: "CodeFace-Regular", 16: "CodeFace", 17: "Regular"}
    for record in font["name"].names:
        if record.nameID in names:
            record.string = names[record.nameID]
    path = dest / "CodeFace-Regular.ttf"
    font.save(path)
    return path


BASE_CSS = """
@font-face { font-family: 'CodeFace'; src: url('CodeFace-Regular.ttf'); }
* { box-sizing: border-box; }
body { font-family: 'Carlito', 'Liberation Sans', sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1d2433; }
h1 { font-size: 22pt; margin: 0 0 4pt 0; }
.meta { color: #5b6478; font-size: 9pt; margin-bottom: 14pt; }
h2 { font-size: 14pt; margin: 0; }
h3 { font-size: 12pt; margin: 14pt 0 6pt 0; }
p { margin: 0 0 8pt 0; }
code, pre { font-family: 'CodeFace', monospace; font-size: 9pt; }
code { background: #eef1f6; padding: 0 2pt; border-radius: 2pt; }
pre { background: #f6f8fa; border: 1px solid #d8dee8; border-radius: 4pt; padding: 8pt 10pt; margin: 6pt 0 10pt 0; white-space: pre; }
.callout { background: #eef4ff; border-left: 4px solid #3b6fd8; border-radius: 4pt; padding: 8pt 12pt; margin: 8pt 0 12pt 0; }
.callout.warn { background: #fff6df; border-left-color: #d89b1b; }
.callout strong.t { display: block; font-size: 11pt; margin-bottom: 4pt; }
.sec { display: flex; align-items: center; gap: 8pt; margin: 16pt 0 8pt 0; }
.badge { display: inline-block; width: 20pt; height: 20pt; border-radius: 10pt; background: #3b6fd8; color: white;
         font-size: 11pt; font-weight: 700; text-align: center; line-height: 20pt; }
ul { margin: 4pt 0 8pt 0; padding-left: 16pt; }
li { margin-bottom: 3pt; }
table.zebra { border-collapse: collapse; width: 100%; margin: 6pt 0 12pt 0; font-size: 9.5pt; }
table.zebra th { background: #1f2a44; color: white; text-align: left; padding: 5pt 6pt; }
table.zebra td { padding: 5pt 6pt; vertical-align: top; }
table.zebra tr:nth-child(even) td { background: #eef1f6; }
"""


def _json_block(payload: str) -> str:
    return f"<pre>{payload}</pre>"


DIARIO = """
<h1>Integração JS+ × ERP Citel</h1>
<div class="meta">Diário técnico · Versão 1.3 · Atualizado em 02/12/2025 · Responsável: João Barreto</div>

<div class="callout">
  <strong class="t">Visão geral</strong>
  <p>Este diário descreve como o ERP envia cadastros, preços, estoque e pedidos para a plataforma
  Juntos Somos Mais (JS+). Cada loja é identificada pelo <code>centerCode</code>, que deve acompanhar
  todas as chamadas.</p>
  <ul>
    <li>As chamadas usam autenticação por token renovado a cada 24 horas.</li>
    <li>O <code>centerCode</code> vem do campo <code>CFG_SLDEMP</code> da empresa e nunca deve ser
        enviado vazio, mesmo para lojas que ainda não têm centro de distribuição configurado.</li>
    <li>Os erros de validação retornam HTTP 422 com a lista de campos.</li>
  </ul>
</div>

<div class="sec"><span class="badge">1</span><h2>Lojista cadastrado no ERP</h2></div>
<p>Quando um cliente é marcado como lojista, o ERP envia o cadastro completo. O vínculo com a loja
é feito pelo <code>centerCode</code> e a tabela de origem é <code>JSM_CPGPLA</code>.</p>
<p>Endpoint: <code>POST /customer/v2/</code> (criação) e <code>PUT /customer/v2/</code> (alteração).</p>
""" + _json_block("""{
  "centerCode": "0101",
  "document": "12.345.678/0001-90",
  "name": "Mercado Bom Preço Ltda",
  "segment": "SUPERMERCADO",
  "address": {
    "street": "Rua das Flores",
    "number": "120",
    "city": "Campinas",
    "state": "SP"
  },
  "active": true
}""") + """
<p>O limite financeiro é enviado separadamente pelo endpoint <code>POST /financial/v1/</code>,
sempre depois do cadastro, para lojas com e sem centro de distribuição. Lojas que não têm CD.</p>
""" + _json_block("""{
  "centerCode": "0101",
  "creditLimit": 15000.00,
  "paymentTerms": ["28D", "35D", "42D"],
  "blocked": false
}""") + """

<div class="sec"><span class="badge">2</span><h2>Produto na vitrine</h2></div>
<p>Os produtos aparecem na vitrine depois que o lote e o preço são publicados. O lote informa a
validade e a quantidade mínima; o preço é sempre por <code>centerCode</code>.</p>
<p>Lotes: <code>POST /catalog/v1/lots</code></p>
""" + _json_block("""{
  "centerCode": "0101",
  "sku": "7891000100103",
  "lot": "L2025-11-A",
  "expiration": "2026-05-30",
  "minimumQuantity": 6,
  "packaging": {
    "unit": "CX",
    "quantity": 12
  }
}""") + """
<p>Preços: <code>POST /catalog/v1/price</code></p>
""" + _json_block("""{
  "centerCode": "0101",
  "sku": "7891000100103",
  "price": 89.90,
  "promotionalPrice": 79.90,
  "validFrom": "2025-12-01",
  "validTo": "2025-12-31",
  "tiers": [
    { "from": 1, "to": 9, "price": 89.90 },
    { "from": 10, "to": 49, "price": 84.90 },
    { "from": 50, "to": null, "price": 79.90 }
  ]
}""") + """

<div class="sec"><span class="badge">3</span><h2>Estoque disponível</h2></div>
<p>O estoque é enviado a cada 15 minutos para o endpoint <code>POST /sphinx/v1/stocks</code>,
somente com os itens que mudaram desde o último envio.</p>
""" + _json_block("""{
  "centerCode": "0101",
  "items": [
    { "sku": "7891000100103", "available": 340, "reserved": 12 },
    { "sku": "7891000100110", "available": 0, "reserved": 0 }
  ]
}""") + """

<div class="sec"><span class="badge">4</span><h2>Pedidos do dia</h2></div>
<p>Os pedidos são lidos pelo método <code>GetDailyOrders</code>, que devolve todos os pedidos
aprovados no dia para cada <code>centerCode</code>.</p>
""" + _json_block("""{
  "date": "2025-12-02",
  "orders": [
    {
      "orderId": "JSM-998877",
      "centerCode": "0101",
      "customerDocument": "12.345.678/0001-90",
      "items": [
        { "sku": "7891000100103", "quantity": 24, "price": 84.90 }
      ],
      "total": 2037.60
    }
  ]
}""") + """

<h3>Resumo: onde vai o CenterCode</h3>
<table class="zebra">
  <tr><th>#</th><th>Fluxo</th><th>Endpoint</th><th>Onde vai o centerCode</th></tr>
  <tr><td>1</td><td>Cadastro</td><td><code>POST / PUT /customer/v2/</code></td><td>Campo raiz do corpo</td></tr>
  <tr><td>2</td><td>Limite financeiro</td><td><code>POST /financial/v1/</code></td><td>Campo raiz do corpo</td></tr>
  <tr><td>3</td><td>Lotes</td><td><code>POST /catalog/v1/lots</code></td><td>Campo raiz, um por lote</td></tr>
  <tr><td>4</td><td>Preços</td><td><code>POST /catalog/v1/price</code></td><td>Campo raiz, preço por loja</td></tr>
  <tr><td>5</td><td>Estoque</td><td><code>POST /sphinx/v1/stocks</code></td><td>Campo raiz do lote de itens</td></tr>
  <tr><td>6</td><td>Pedidos</td><td><code>GetDailyOrders</code></td><td>Dentro de cada pedido</td></tr>
</table>

<div class="callout warn">
  <strong class="t">Cuidados e pontos em aberto</strong>
  <ul>
    <li>Confirmar com a JS+ se o <code>centerCode</code> das lojas sem CD deve ser o da matriz ou o
        da própria loja, porque hoje o ERP envia o da matriz.</li>
    <li>O token expira à meia-noite; agendar a renovação para 23h50.</li>
    <li>Preços promocionais com vigência no passado são rejeitados sem mensagem clara.</li>
  </ul>
</div>
"""

REQ_472142 = """
<h1>Requisito 472142</h1>
<div class="meta">Integração de pedidos com a plataforma Duda · Solicitante: Comercial · Prioridade: Alta</div>

<h3>Contexto</h3>
<p>A plataforma Duda passará a receber pedidos de clientes atacadistas e precisa consultar estoque,
preço, cadastro de clientes e situação dos pedidos diretamente no ERP. Este requisito descreve o que
foi analisado e o que precisa ser construído.</p>
<p>A integração será feita por serviço REST publicado no servidor de aplicação, com autenticação por
usuário técnico.</p>

<h3>Análise da Duda</h3>
<ul>
  <li><strong>Estoque</strong>: a consulta deve considerar o saldo disponível por empresa, descontando
      reservas de pedidos ainda não faturados e bloqueios de qualidade, e retornar a data da última
      atualização do saldo.</li>
  <li><strong>Preço</strong>: o preço deve respeitar a tabela vinculada ao cliente; quando não houver
      tabela vinculada, usar a tabela padrão da empresa e informar isso no retorno.</li>
  <li><strong>Cliente</strong>: somente clientes ativos e com limite de crédito liberado podem receber
      pedidos pela Duda.</li>
  <li><strong>Pedido</strong>: o pedido entra com situação "Em análise" e só é liberado para
      faturamento depois da conferência do comercial.</li>
</ul>

<h3>Regras</h3>
<ol>
  <li>Toda consulta deve registrar log com usuário, data e parâmetros enviados.</li>
  <li>Respostas com mais de 500 itens devem ser paginadas, com o número da página e o total de
      páginas no cabeçalho da resposta.</li>
  <li>Erros devem seguir o padrão de mensagens do ERP.</li>
</ol>

<h3>Consultas utilizadas na análise</h3>
""" + "".join(
    f'<p style="margin:0">SELECT * FROM {t};</p>'
    for t in [
        "CFG_SLDEMP", "CFG_EMPRESA", "CAD_CLIENTE", "CAD_CLIENTE_END", "CAD_CLIENTE_CRED",
        "EST_SALDO", "EST_RESERVA", "EST_BLOQUEIO", "EST_LOTE", "PRC_TABELA", "PRC_TABELA_ITEM",
        "PRC_CLIENTE_TAB", "PED_CAB", "PED_ITEM", "PED_SITUACAO", "PED_LOG", "FIN_LIMITE",
        "FIN_TITULO", "JSM_CPGPLA", "JSM_PARAM", "INT_DUDA_LOG", "INT_DUDA_TOKEN", "INT_DUDA_FILA",
    ]
)

REQ_476073 = """
<h1>Requisito 476073</h1>
<div class="meta">Parametrizações por empresa para o novo faturamento</div>
<p>Este requisito lista as parametrizações que precisam existir por empresa antes de ativar o novo
fluxo de faturamento. Cada item indica o parâmetro do ERP entre colchetes.</p>

<p style="font-weight:700; margin-top:12pt">1.CLIENTE</p>
<ul>
  <li>Validar limite de crédito antes de liberar o pedido [CFG_LIMCRED].</li>
  <li>Bloquear clientes com títulos vencidos há mais de 30 dias [CFG_BLQVENC], exceto quando o
      gerente autorizar manualmente.</li>
  <li>Exigir e-mail de faturamento no cadastro [CFG_EMAILNF].</li>
</ul>
<p style="font-weight:700; margin-top:12pt">2.PRODUTO</p>
<ul>
  <li>Usar a unidade de venda do cadastro do produto [CFG_UNVENDA].</li>
  <li>Permitir venda fracionada somente para produtos marcados [CFG_FRACIONA].</li>
</ul>
<p style="font-weight:700; margin-top:12pt">3.PEDIDO</p>
<ul>
  <li>Gerar o número do pedido pela sequência da empresa [CFG_SEQPED].</li>
  <li>Enviar o pedido para conferência quando o valor passar de R$ 50.000,00 [CFG_VLRCONF].</li>
</ul>
"""

TICKET = """
<style>
.rep { position: relative; height: 150pt; border-bottom: 1px solid #999; margin-bottom: 10pt; }
.f { position: absolute; font-size: 9.5pt; white-space: nowrap; }
.l { font-weight: 700; }
</style>
<h1>Ticket 1743504</h1>
<div class="rep">
  <span class="f l" style="left:0;top:4pt">Operador:</span><span class="f" style="left:52pt;top:4pt">MARIA SOUZA</span>
  <span class="f l" style="left:190pt;top:4pt">Cliente:</span><span class="f" style="left:232pt;top:4pt">0101 - MERCADO BOM PREÇO</span>
  <span class="f l" style="left:400pt;top:4pt">Requisito:</span><span class="f" style="left:452pt;top:4pt">472142</span>
  <span class="f l" style="left:0;top:22pt">Abertura:</span><span class="f" style="left:52pt;top:22pt">01/12/2025 08:12</span>
  <span class="f l" style="left:190pt;top:22pt">Situação:</span><span class="f" style="left:232pt;top:22pt">Em atendimento</span>
  <span class="f l" style="left:400pt;top:22pt">Prioridade:</span><span class="f" style="left:452pt;top:22pt">Alta</span>
</div>
<h3>Descrição</h3>
<p>Cliente relata que os pedidos enviados pela integração não aparecem no ERP desde a atualização
de ontem. Passos já verificados pelo suporte:</p>
<ul>
  <li>O serviço de integração está ativo e respondendo, mas os logs mostram erro de autenticação em
      todas as chamadas feitas depois das 23h50.</li>
  <li>O token foi renovado manualmente às 07h30 e os pedidos novos voltaram a entrar normalmente.</li>
  <li>Os pedidos do intervalo sem integração precisam ser reprocessados.</li>
</ul>
<h3>Histórico</h3>
<table style="border-collapse:collapse;width:100%;font-size:9.5pt">
  <tr><td style="font-weight:700;padding:3pt 6pt 3pt 0">Data</td><td style="font-weight:700;padding:3pt 6pt">Usuário</td><td style="font-weight:700;padding:3pt 6pt">Ocorrência</td></tr>
  <tr><td style="padding:3pt 6pt 3pt 0">01/12/2025 08:12</td><td style="padding:3pt 6pt">MARIA SOUZA</td><td style="padding:3pt 6pt">Abertura do chamado</td></tr>
  <tr><td style="padding:3pt 6pt 3pt 0">01/12/2025 09:40</td><td style="padding:3pt 6pt">CARLOS LIMA</td><td style="padding:3pt 6pt">Token renovado manualmente</td></tr>
  <tr><td style="padding:3pt 6pt 3pt 0">01/12/2025 10:05</td><td style="padding:3pt 6pt">CARLOS LIMA</td><td style="padding:3pt 6pt">Reprocessamento solicitado</td></tr>
</table>
"""

TWO_COLUMNS = """
<style> .cols { column-count: 2; column-gap: 24pt; text-align: justify; } </style>
<h1>Boletim interno</h1>
<div class="cols">
<h3>Coluna da esquerda começa aqui</h3>
<p>""" + " ".join(["Primeira coluna com texto corrido que precisa ser lido inteiro antes da segunda."] * 9) + """</p>
<p>Fim do texto da primeira coluna, que termina antes da quebra.</p>
<h3>Coluna da direita começa aqui</h3>
<p>""" + " ".join(["Segunda coluna com outro assunto, que só pode aparecer depois da primeira."] * 9) + """</p>
<p>Última frase da segunda coluna.</p>
</div>
"""

LONG_TABLE = """
<h1>Tabela longa</h1>
<p>A tabela abaixo continua na página seguinte e repete o cabeçalho.</p>
<table style="border-collapse:collapse;width:100%;font-size:10pt">
<thead><tr><th style="border:1px solid #888;padding:4pt">Código</th><th style="border:1px solid #888;padding:4pt">Descrição</th><th style="border:1px solid #888;padding:4pt">Valor</th></tr></thead>
<tbody>
""" + "".join(
    f'<tr><td style="border:1px solid #888;padding:4pt">{i:03d}</td>'
    f'<td style="border:1px solid #888;padding:4pt">Item de teste número {i}</td>'
    f'<td style="border:1px solid #888;padding:4pt">R$ {i * 10},00</td></tr>'
    for i in range(1, 61)
) + "</tbody></table><p>Texto depois da tabela.</p>"

LINKS = """
<h1>Guia de integração</h1>
<p>Antes de começar, consulte a <a href="https://example.com/docs/api-pedidos">documentação da API de pedidos</a>
e confirme o ambiente com o time de infraestrutura.</p>
<p style="width:62mm">O cadastro segue as regras do <a href="https://example.com/manuais/cadastro-de-clientes">manual
de cadastro de clientes e fornecedores da empresa</a>, revisado em 2025.</p>
<p>Portal: <a href="https://portal.example.com/inicio">https://portal.example.com/inicio</a></p>
<p>Dúvidas: <a href="mailto:suporte@example.com">suporte@example.com</a> ou leia os
<a href="https://example.com/termos">termos de uso.</a></p>
<p>Atalho interno: <a href="#fim">ir para o fim</a>.</p>
<table class="zebra">
  <tr><th>Sistema</th><th>Manual</th></tr>
  <tr><td>ERP</td><td><a href="https://example.com/erp">Manual do ERP</a></td></tr>
  <tr><td>WMS</td><td><a href="https://example.com/wms">Manual do WMS</a></td></tr>
</table>
<p id="fim">Fim do guia.</p>
"""


def _print_pdfs(tmp: Path, only: set[str] | None = None) -> None:
    from playwright.sync_api import sync_playwright

    # Corpo em Carlito (metricas do Calibri, TrueType: nome e flags preservados) e codigo
    # em Type3 sem nome. "duas_colunas" usa Inter (OpenType/CFF): o Chrome converte TUDO
    # em Type3 sem flags, o pior caso para deteccao de negrito/monoespacado.
    carlito, inter, arial = "Carlito", "Inter", "Liberation Sans"
    docs = {
        "diario_citel.pdf": (DIARIO, "Integração JS+ · Diário Citel", carlito),
        "requisito_472142.pdf": (REQ_472142, "Requisito 472142 · Duda", carlito),
        "requisito_476073.pdf": (REQ_476073, "Requisito 476073", carlito),
        "ticket_1743504.pdf": (TICKET, "Autcom · Relatório de ticket", arial),
        "duas_colunas.pdf": (TWO_COLUMNS, "Boletim interno", inter),
        "tabela_longa.pdf": (LONG_TABLE, "Tabela longa", inter),
        "links.pdf": (LINKS, "Guia de integração", carlito),
    }
    docs = {name: doc for name, doc in docs.items() if only is None or name in only}
    exe = glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=exe[0] if exe else None)
        page = browser.new_page()
        for name, (body, header, font) in docs.items():
            html = tmp / (name + ".html")
            css = BASE_CSS + f"body {{ font-family: '{font}', sans-serif; }}"
            html.write_text(f"<html><head><meta charset='utf-8'><style>{css}</style></head>"
                            f"<body>{body}</body></html>", encoding="utf-8")
            page.goto(html.as_uri())
            page.wait_for_timeout(200)
            page.pdf(
                path=str(OUT / name), format="A4", print_background=True,
                display_header_footer=True,
                header_template=(f'<div style="font-size:8px;width:100%;padding:0 18mm;color:#666;'
                                 f'display:flex;justify-content:space-between"><span>{header}</span>'
                                 f'<span>Uso interno</span></div>'),
                footer_template=('<div style="font-size:8px;width:100%;text-align:center;color:#666">'
                                 'Página <span class="pageNumber"></span> de <span class="totalPages"></span></div>'),
                margin={"top": "22mm", "bottom": "20mm", "left": "18mm", "right": "18mm"},
            )
        browser.close()


def _scanned_pdf() -> None:
    """PDF com uma pagina de texto e uma pagina que e so imagem (escaneada)."""
    import pymupdf

    src = pymupdf.open(OUT / "requisito_476073.pdf")
    pix = src[0].get_pixmap(dpi=60, colorspace=pymupdf.csGRAY)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 80), "Página com texto normal antes da digitalização.", fontsize=12)
    img_page = doc.new_page()
    img_page.insert_image(img_page.rect, stream=pix.tobytes("jpeg", jpg_quality=60))
    doc.save(OUT / "escaneado.pdf")


def _protected_pdf() -> None:
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 80), "Conteúdo secreto", fontsize=12)
    doc.save(OUT / "protegido.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256,
             owner_pw="dono", user_pw="senha")


def _docx() -> None:
    import docx
    from docx.enum.text import WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    d = docx.Document()
    d.add_heading("Manual de Integração", level=1)
    p = d.add_paragraph("Este documento usa ")
    p.add_run("negrito").bold = True
    p.add_run(", ")
    p.add_run("itálico").italic = True
    p.add_run(" e o campo ")
    code = p.add_run("CFG_SLDEMP")
    code.font.name = "Consolas"
    p.add_run(".")
    d.add_heading("Fluxo", level=2)
    d.add_paragraph("Primeiro passo do fluxo", style="List Number")
    d.add_paragraph("Segundo passo do fluxo", style="List Number")
    d.add_paragraph("Detalhe do segundo passo", style="List Bullet 2")
    d.add_paragraph("Parágrafo entre a lista e a tabela.")
    table = d.add_table(rows=3, cols=3)
    table.style = "Table Grid"
    rows = [["Campo", "Tipo", "Descrição"], ["centerCode", "texto", "Código da loja | filial"],
            ["creditLimit", "número", "Limite de crédito"]]
    for r, values in enumerate(rows):
        for c, value in enumerate(values):
            table.cell(r, c).text = value
    d.add_paragraph("Parágrafo depois da tabela, que precisa continuar depois dela.")

    # Controle de conteudo (SDT): texto que o python-docx ignora em document.paragraphs.
    sdt = OxmlElement("w:sdt")
    content = OxmlElement("w:sdtContent")
    para = OxmlElement("w:p")
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.text = "Texto dentro de um controle de conteúdo."
    run.append(text)
    para.append(run)
    content.append(para)
    sdt.append(content)
    d.element.body.insert(len(d.element.body) - 1, sdt)

    last = d.add_paragraph("Linha final com ")
    last.add_run("quebra").add_break(WD_BREAK.LINE)
    last.add_run("de linha.")
    link_par = d.add_paragraph("Veja ")
    hyperlink = OxmlElement("w:hyperlink")
    rel = d.part.relate_to("https://example.com/docs", docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK,
                           is_external=True)
    hyperlink.set(qn("r:id"), rel)
    hr = OxmlElement("w:r")
    ht = OxmlElement("w:t")
    ht.text = "a documentação"
    hr.append(ht)
    hyperlink.append(hr)
    link_par._p.append(hyperlink)
    d.save(OUT / "manual.docx")


def _pptx() -> None:
    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    s1 = prs.slides.add_slide(prs.slide_layouts[0])
    s1.shapes.title.text = "Projeto Integração"
    s1.placeholders[1].text = "Apresentação de kickoff"
    s2 = prs.slides.add_slide(prs.slide_layouts[1])
    s2.shapes.title.text = "Escopo"
    body = s2.placeholders[1].text_frame
    body.text = "Cadastro de clientes"
    sub = body.add_paragraph()
    sub.text = "Somente lojistas ativos"
    sub.level = 1
    body.add_paragraph().text = "Pedidos do dia"
    s2.notes_slide.notes_text_frame.text = "Lembrar de validar o token."
    s3 = prs.slides.add_slide(prs.slide_layouts[5])
    s3.shapes.title.text = "Cronograma"
    shape = s3.shapes.add_table(3, 2, Inches(1), Inches(2), Inches(6), Inches(1.5))
    for r, (a, b) in enumerate([("Fase", "Data"), ("Homologação", "15/12"), ("Produção", "05/01")]):
        shape.table.cell(r, 0).text = a
        shape.table.cell(r, 1).text = b
    prs.save(OUT / "apresentacao.pptx")


def _xlsx() -> None:
    import datetime as dt

    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Vendas"
    ws.append(["Região", "Receita", "Variação", "Atualizado em"])
    ws.append(["Sudeste", 120000, 0.18, dt.datetime(2025, 12, 1)])
    ws.append(["Sul", 45000.5, -0.02, dt.datetime(2025, 12, 1, 14, 30)])
    ws.append([None, None, None, None])
    ws.append(["Total", "=SUM(B2:B3)", None, None])
    for row in (2, 3):
        ws.cell(row=row, column=3).number_format = "0%"
    ws.merge_cells("E1:F1")
    ws["E1"] = "Observação | importante"
    hidden = wb.create_sheet("Parâmetros")
    hidden.append(["Chave", "Valor"])
    hidden.append(["CFG_SLDEMP", "0101"])
    hidden.sheet_state = "hidden"
    wb.create_sheet("Vazia")
    wb.save(OUT / "planilha.xlsx")


def _csvs() -> None:
    rows = [["Código", "Descrição", "Preço"], ["001", "Café torrado 500g", "18,90"],
            ["002", "Açúcar refinado; 1kg", "5,49"]]
    buf = io.StringIO()
    csv.writer(buf, delimiter=";", lineterminator="\r\n").writerows(rows)
    (OUT / "produtos_excel_br.csv").write_bytes(buf.getvalue().encode("cp1252"))
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    (OUT / "produtos_utf8.csv").write_text(buf.getvalue(), encoding="utf-8")


def _text_formats() -> None:
    (OUT / "notas_cp1252.txt").write_bytes(
        "Anotações da reunião\r\nPreço médio: R$ 10,00\r\nAção: revisar cadastro\r\n".encode("cp1252"))
    (OUT / "pagina.html").write_text(
        "<html><head><meta charset='utf-8'><title>Página</title><style>p{color:red}</style>"
        "<script>alert(1)</script></head><body><h1>Página de teste</h1>"
        "<p>Parágrafo com <b>negrito</b> e <a href='https://example.com'>link</a>.</p>"
        "<ul><li>Item A<ul><li>Sub item</li></ul></li><li>Item B</li></ul>"
        "<pre><code>SELECT * FROM CFG_SLDEMP;</code></pre>"
        "<table><tr><th>Col 1</th><th>Col 2</th></tr><tr><td colspan='2'>Junta | duas</td></tr>"
        "<tr><td>a</td><td>b</td></tr></table></body></html>", encoding="utf-8")
    (OUT / "documento.rtf").write_text(
        r"{\rtf1\ansi\ansicpg1252\deff0{\fonttbl{\f0 Arial;}}\f0\fs22 Documento RTF\par"
        r" Pre\'e7o e a\'e7\'e3o.\par}", encoding="ascii")
    (OUT / "mensagem.eml").write_text(
        "From: Maria <maria@example.com>\nTo: suporte@example.com\nSubject: =?utf-8?q?Pedido_n=C3=A3o_integrado?=\n"
        "Date: Mon, 01 Dec 2025 08:12:00 -0300\nMIME-Version: 1.0\n"
        "Content-Type: multipart/mixed; boundary=XYZ\n\n--XYZ\nContent-Type: text/plain; charset=utf-8\n"
        "Content-Transfer-Encoding: 8bit\n\nBom dia,\n\nO pedido 998877 não entrou no ERP.\n\nMaria\n"
        "--XYZ\nContent-Type: application/pdf\nContent-Disposition: attachment; filename=\"log.pdf\"\n"
        "Content-Transfer-Encoding: base64\n\nJVBERi0=\n--XYZ--\n", encoding="utf-8")


# Relatorio "diagramado" (tema escuro, cards, letras espacadas, grafico de barras), gerado pelo
# WeasyPrint como os relatorios reais que motivaram as correcoes. Conteudo ficticio.
DIAGRAMADO = """
<html><head><meta charset="utf-8"><style>
@page { size: A4; margin: 18mm 16mm; background: #0b0b0b; }
body { font-family: 'Liberation Sans', sans-serif; color: #e8e4dc; font-size: 9.5pt; line-height: 1.5; }
.label { letter-spacing: 2.2pt; font-size: 7.5pt; color: #c9a961; text-transform: uppercase; }
.pill { display: inline-block; border: 0.7pt solid #c9a961; border-radius: 8pt; padding: 1pt 7pt; font-size: 7.5pt;
        color: #c9a961; margin-right: 6pt; }
h2 { font-size: 19pt; font-weight: 400; margin: 6pt 0 6pt 0; }
h2 .num { color: #c9a961; font-size: 13pt; margin-right: 4pt; }
h3 { font-size: 11pt; margin: 14pt 0 6pt 0; }
.callout { background: rgba(255,255,255,0.06); border-radius: 6pt; padding: 10pt 14pt; margin: 10pt 0; }
.callout .big { font-size: 13pt; line-height: 1.35; margin: 6pt 0; }
.cards { display: flex; gap: 8pt; margin: 10pt 0; }
.card { flex: 1; background: rgba(255,255,255,0.07); border-radius: 6pt; padding: 10pt 6pt; text-align: center; }
.card .v { font-size: 24pt; color: #c9a961; }
.card .l { letter-spacing: 1.8pt; font-size: 6.5pt; color: #9a948a; }
.cap { font-size: 7.5pt; color: #8a857c; text-align: center; margin-top: 4pt; }
ul.dash { list-style: none; padding-left: 0; }
ul.dash li { position: relative; padding-left: 14pt; margin-bottom: 5pt; }
ul.dash li::before { content: ""; position: absolute; left: 0; top: 7pt; width: 5pt; height: 0.5pt; background: #c9a961; }
.chart { background: rgba(255,255,255,0.05); padding: 10pt 12pt; border-radius: 6pt; }
.bar { display: flex; align-items: center; margin: 5pt 0; }
.bar .n { width: 150pt; font-size: 8pt; }
.bar .t { flex: 1; height: 4pt; background: #2a2a2a; margin: 0 10pt; }
.bar .t div { height: 4pt; background: #c9a961; }
.bar .s { width: 24pt; text-align: right; font-size: 8pt; color: #c9a961; }
table { border-collapse: collapse; width: 100%; font-size: 8pt; margin: 8pt 0; }
th { background: rgba(201,169,97,0.15); color: #c9a961; text-align: left; padding: 6pt; letter-spacing: 1pt; font-size: 7pt; }
td { padding: 6pt; border-bottom: 0.5pt solid rgba(255,255,255,0.15); vertical-align: top; }
td.c { width: 150pt; }
</style></head><body>
<div class="label">Relatório estratégico · Uso interno</div>
<h1 style="font-size:26pt;font-weight:300">Expansão do canal digital</h1>
<p><span class="pill">01</span><span class="label">Sumário executivo</span></p>
<h2><span class="num">01</span>Diagnóstico em uma página</h2>
<p>O projeto apresenta crescimento consistente no canal digital, mas a operação ainda depende de processos manuais
que limitam a escala.</p>
<div class="callout">
<div class="label">Conclusão central</div>
<div class="big">A operação não tem um problema de demanda. Tem um problema de capacidade: os pedidos chegam mais
rápido do que a equipe consegue faturar, e a correção é de processo, não de marketing.</div>
<div style="font-size:8pt;color:#9a948a">Leitura feita a partir dos relatórios de 2025 e das entrevistas com a operação.</div>
</div>
<div class="cards">
<div class="card"><div class="v">8.2</div><div class="l">Nota geral do projeto</div></div>
<div class="card"><div class="v">12</div><div class="l">Anos de operação</div></div>
<div class="card"><div class="v">+3.500</div><div class="l">Pedidos por dia no pico</div></div>
<div class="card"><div class="v">R$ 1,2 mi</div><div class="l">Faturamento mensal estimado</div></div>
</div>
<h3>As três descobertas principais</h3>
<ul class="dash">
<li><b>O gargalo é o faturamento.</b> Pedidos aprovados esperam em média 6 horas para serem faturados, porque a
conferência de estoque ainda é feita em planilha.</li>
<li><b>A integração com o marketplace é estável.</b> Não houve indisponibilidade relevante no período analisado.</li>
<li><b>O cadastro de produtos está incompleto.</b> Um terço dos itens não tem peso e dimensões, o que bloqueia o frete.</li>
</ul>
<p>Os números foram revisados por Maria Souza, responsável pela área de integrações e pelo time de suporte<br>— analista de operações há oito anos, com o time financeiro.</p>
<div style="break-before: page"></div>
<p><span class="pill">02</span><span class="label">Avaliação geral</span></p>
<h2><span class="num">02</span>Nota detalhada por dimensão</h2>
<div class="chart">
<div class="label">Decomposição das dimensões</div>
<div class="bar"><div class="n">Estabilidade da integração</div><div class="t"><div style="width:92%"></div></div><div class="s">9.2</div></div>
<div class="bar"><div class="n">Qualidade do cadastro de produtos e das fichas técnicas</div><div class="t"><div style="width:55%"></div></div><div class="s">5.5</div></div>
<div class="bar"><div class="n">Velocidade de faturamento</div><div class="t"><div style="width:40%"></div></div><div class="s">4.0</div></div>
<div class="bar"><div class="n">Atendimento ao cliente e tratamento de devoluções</div><div class="t"><div style="width:78%"></div></div><div class="s">7.8</div></div>
</div>
<h3>Indicadores do mercado</h3>
<div class="cards">
<div><div class="card"><div class="v">41%</div><div class="l">Pedidos vindos de marketplace</div></div><div class="cap">Média do setor em 2025.</div></div>
<div><div class="card"><div class="v">2,3 dias</div><div class="l">Prazo médio de entrega</div></div><div class="cap">Capitais do Sudeste.</div></div>
<div><div class="card"><div class="v">7%</div><div class="l">Taxa de devolução</div></div><div class="cap">Moda e calçados ficam acima.</div></div>
</div>
<h3>Custos por canal</h3>
<table>
<tr><th>Canal</th><th>Comissão</th><th>Frete médio</th><th>Prazo de repasse</th></tr>
<tr><td class="c">Loja própria</td><td>0%</td><td>R$ 18,00</td><td>2 dias</td></tr>
<tr><td class="c">Marketplace A</td><td>16% + R$ 5,00 por pedido</td><td>R$ 22,00</td><td>30 dias</td></tr>
<tr><td class="c">Marketplace B (moda e acessórios)</td><td>19%</td><td>R$ 21,50</td><td>15 dias</td></tr>
<tr><td class="c">Atacado</td><td>0%</td><td>Por conta do cliente</td><td>28 dias</td></tr>
</table>
</body></html>
"""


# Folha de atividade (estilo Canva): moldura, cabecalho em duas colunas, perguntas em caixas e respostas digitadas.
FORMULARIO = """
<html><head><meta charset="utf-8"><style>
@page { size: A4; margin: 12mm; }
body { font-family: 'Liberation Sans', sans-serif; font-size: 10pt; color: #333; }
.frame { border: 2pt solid #7a5cc0; border-radius: 10pt; padding: 14pt; min-height: 250mm; }
.head { display: flex; gap: 16pt; margin-bottom: 12pt; }
.head .a { width: 45%; font-size: 16pt; font-weight: bold; color: #7a5cc0; border: 1.5pt solid #7a5cc0; padding: 8pt; }
.head .b { width: 55%; font-size: 9pt; border: 1.5pt solid #7a5cc0; padding: 8pt; }
.box { border: 1.5pt solid #7a5cc0; padding: 6pt 10pt; }
.q { border: 1pt solid #cbbde8; border-radius: 6pt; padding: 8pt 10pt; margin: 10pt 0; }
.q .p { font-weight: bold; margin-bottom: 4pt; }
</style></head><body><div class="frame">
<div class="head"><div class="a">ATIVIDADE 1<br>IDENTIFICANDO MOMENTOS DE CALMA</div>
<div class="b"><b>INTRODUÇÃO</b> Pense nos últimos meses e responda às perguntas abaixo com calma e sinceridade.</div></div>
<div class="box"><div class="q"><div class="p">Quais atividades trouxeram tranquilidade nos últimos meses?</div>
Caminhar no parque perto de casa no fim da tarde, cozinhar receitas novas no domingo e conversar com amigos sem
pressa. Nessas horas o tempo passa diferente e a cabeça desacelera, mesmo quando a semana foi pesada no trabalho.
Também ajudou organizar a mesa de trabalho e desligar as notificações depois das 20h.</div>
<div class="q"><div class="p">Quando foi a última vez que você se sentiu realmente descansado?</div>
Nas férias de julho, quando passei uma semana na casa de família no interior, sem computador e sem compromissos.
Dormi cedo todos os dias, li dois livros e voltei com a sensação de que tinha recuperado energia de verdade.</div>
<div class="q"><div class="p">O que você gostaria de fazer mais vezes?</div>
Ler antes de dormir em vez de ficar no celular, e reservar uma manhã por semana para um hobby manual.</div>
</div></div></body></html>
"""


def _realistic_scans() -> None:
    """Escaneamento realista (200 dpi, torto 0,8°, sujeira, JPEG) e foto deitada do mesmo documento."""
    import io
    import random

    import pymupdf
    from PIL import Image, ImageFilter

    src = pymupdf.open(OUT / "requisito_476073.pdf")
    pix = src[0].get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
    img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
    img = img.rotate(0.8, expand=False, fillcolor=255, resample=Image.BICUBIC)
    rnd = random.Random(1)
    px = img.load()
    for _ in range(40000):
        px[rnd.randrange(img.width), rnd.randrange(img.height)] = rnd.choice((0, 120, 200))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=55)
    doc = pymupdf.open()
    page = doc.new_page(width=src[0].rect.width, height=src[0].rect.height)
    page.insert_image(page.rect, stream=buf.getvalue())
    doc.save(OUT / "escaneado_200dpi.pdf", garbage=4, deflate=True)
    img.crop((0, 0, img.width, img.height // 2)).rotate(90, expand=True).save(OUT / "foto_documento.jpg", quality=70)


def _legacy_and_email() -> None:
    """Formatos antigos (gerados pelo LibreOffice a partir dos modernos) e e-mail com anexos."""
    import shutil
    import subprocess
    import tempfile
    from email.message import EmailMessage

    soffice = shutil.which("soffice")
    if soffice:
        with tempfile.TemporaryDirectory() as tmp:
            for src, fmt in (("manual.docx", "doc"), ("manual.docx", "odt"), ("apresentacao.pptx", "ppt"),
                             ("planilha.xlsx", "xls")):
                subprocess.run([soffice, "--headless", "--convert-to", fmt, "--outdir", tmp, str(OUT / src)],
                               check=True, capture_output=True)
                name = Path(src).stem + "." + fmt
                shutil.copy(Path(tmp) / name, OUT / name)
    m = EmailMessage()
    m["Subject"] = "Requisitos do faturamento"
    m["From"] = "Maria <maria@example.com>"
    m["To"] = "joao@example.com"
    m["Date"] = "Mon, 01 Dec 2025 10:00:00 -0300"
    m.set_content("Segue o requisito em PDF e a planilha de parâmetros.\n\nAbraço,\nMaria")
    m.add_attachment((OUT / "requisito_476073.pdf").read_bytes(), maintype="application", subtype="pdf",
                     filename="requisito 476073.pdf")
    m.add_attachment((OUT / "planilha.xlsx").read_bytes(), maintype="application",
                     subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename="parametros.xlsx")
    m.add_attachment(b"\x89PNG\r\n\x1a\n", maintype="image", subtype="png", filename="logo.png")
    (OUT / "com_anexos.eml").write_bytes(bytes(m))


def _weasy_pdfs() -> None:
    from weasyprint import HTML

    HTML(string=DIAGRAMADO).write_pdf(OUT / "relatorio_diagramado.pdf")
    HTML(string=FORMULARIO).write_pdf(OUT / "formulario.pdf")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        _restricted_mono_font(tmp)
        _print_pdfs(tmp)
    _weasy_pdfs()
    _scanned_pdf()
    _realistic_scans()
    _protected_pdf()
    _docx()
    _pptx()
    _xlsx()
    _csvs()
    _text_formats()
    _legacy_and_email()
    for path in sorted(OUT.iterdir()):
        print(f"{path.stat().st_size:>8}  {path.name}")


if __name__ == "__main__":
    main()
