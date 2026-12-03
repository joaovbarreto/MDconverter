# ALLtoMD

[![CI](https://github.com/joaovbarreto/MDconverter/actions/workflows/ci.yml/badge.svg)](https://github.com/joaovbarreto/MDconverter/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/joaovbarreto/MDconverter?label=download)](https://github.com/joaovbarreto/MDconverter/releases/latest)
[![Licença: AGPL-3.0](https://img.shields.io/badge/licen%C3%A7a-AGPL--3.0-blue)](LICENSE)

Converte **PDF, Word, Excel, PowerPoint, CSV, HTML, TXT, RTF e e-mail** em Markdown limpo, pensado para ser lido por LLMs como o Claude Code. Local, offline, um clique.

![Janela de resultado do ALLtoMD](docs/janela.png)

**Por que Markdown?** Para uma LLM, `.md` custa muito menos contexto que PDF, dá para buscar com `grep` (`CFG_SLDEMP`, `centerCode`...), e tabelas, listas e JSON chegam prontos, sem a LLM reinterpretar o PDF a cada sessão.

## Como usar

1. Baixe o **[ALLtoMD.exe](https://github.com/joaovbarreto/MDconverter/releases/latest)** e coloque numa pasta (ex.: `Documentos\ALLtoMD`).
2. Jogue nessa pasta os arquivos que quer converter.
3. Dê **dois cliques** no `ALLtoMD.exe`.

Ele trabalha em segundo plano, sem janela de console, e no fim mostra a janela acima. **Enter** ou **Esc** fecha. Não precisa instalar nada nem ter Python.

Também dá para **arrastar arquivos ou pastas sobre o ícone** do `ALLtoMD.exe`: o `.md` fica ao lado de cada arquivo.

### O que acontece na pasta

- Cada arquivo conversível ganha um `.md` com o mesmo nome, **na própria pasta**. O original continua lá.
- A cada execução os `.md` gerados são refeitos. Se o original saiu da pasta, o `.md` dele vai para a **Lixeira**.
- `.md` que **você** criou nunca são tocados: o ALLtoMD só mexe nos que ele gerou (marcados na primeira linha).
- Arquivos que não dá para converter aparecem em "Ignorados", com o motivo e o que fazer (ex.: `.doc` antigo → salvar como `.docx`).
- Dois arquivos com o mesmo nome (`relatorio.pdf` e `relatorio.docx`) viram `relatorio (pdf).md` e `relatorio (docx).md`.
- Erros vêm explicados na janela (PDF com senha, arquivo aberto no Excel, arquivo corrompido...), e um arquivo com problema não impede os outros.

## Formatos

| Formato | O que é preservado |
|---|---|
| **PDF** | Títulos com hierarquia, parágrafos, listas (inclusive marcadores desenhados e aninhamento), tabelas (inclusive zebradas, sem bordas e quebradas entre páginas), código e JSON, links, notas de rodapé, ordem de leitura em colunas |
| **Word** (.docx) | Títulos, negrito/itálico, listas numeradas e com marcador, tabelas na posição certa (com células mescladas), links, notas de rodapé, código (fonte Consolas/Courier), texto em controles de conteúdo, alterações controladas já aceitas |
| **Excel** (.xlsx) | Cada aba vira uma tabela, com valores como o Excel mostra (percentuais, datas), células mescladas, links, fórmulas sem valor calculado, abas ocultas marcadas |
| **PowerPoint** (.pptx) | Um título por slide, textos com níveis de marcador, links, tabelas, notas do apresentador, texto alternativo de imagens |
| **CSV** | Separador detectado sozinho (`;` do Excel brasileiro, `,`, tab, `\|`), acentos de arquivos ANSI/cp1252 |
| **HTML** | Texto, listas, tabelas, links e código; scripts, estilos e menus são descartados |
| **TXT, RTF** | Texto, com acentuação correta mesmo em arquivos do Bloco de Notas antigo |
| **E-mail** (.eml) | Assunto, remetente, destinatários, data, lista de anexos e corpo |

## A conversão de PDF

PDF não tem "parágrafos" nem "tabelas": só letras soltas em coordenadas. O ALLtoMD reconstrói a estrutura pela geometria e pela tipografia. Os problemas tratados vieram de documentos reais (diário técnico de integração, requisitos, relatórios de ticket) e de manuais públicos com mais de 100 páginas:

- **Código e JSON** em fonte monoespaçada, mesmo quando o PDF usa fontes Type3 sem nome. O monoespaçamento é medido pela largura dos caracteres. Os payloads saem em blocos ` ```json ` completos, mesmo quebrados entre páginas, e com os números intactos (`89.90` continua `89.90`).
- **Marcadores de lista desenhados** (círculos e quadradinhos vetoriais, como o Chrome gera) viram `- item`. Itens de duas linhas continuam inteiros, e o aninhamento vem do recuo.
- **Caixas de destaque** ("Visão geral", "Cuidados") saem como texto e lista normais, não como tabelas falsas.
- **Tabelas zebradas** sem bordas verticais saem com todas as colunas em todas as linhas. Tabelas sem bordas viram tabela pelo alinhamento das colunas. Tabelas que continuam na página seguinte são unidas, sem repetir o cabeçalho.
- **Número de seção em "badge"** (o "2" dentro de um círculo ao lado do título) vira `## 2. Produto na vitrine`. Títulos numerados ganham nível pela numeração (`5.` → `##`, `5.1.` → `###`).
- **Campos lado a lado** de relatórios ficam na ordem certa: `**Operador:** MARIA | **Cliente:** 0101 | **Requisito:** 472142`.
- **SQL**: comandos colados ou um por linha vão para um bloco ` ```sql `, um por linha, com o `*` preservado.
- **Cabeçalho e rodapé** repetidos ("Página 3 de 117", nome do documento) são removidos.
- **Sumário** vira uma lista limpa, sem pontilhados nem números de página.
- **Duas colunas**: lê a coluna da esquerda inteira antes da direita.
- **Notas de rodapé** viram `palavra[^5]` e `[^5]: texto da nota`.
- **Links** viram `[texto](endereço)`, então o endereço por trás de "clique aqui" não se perde. Endereço que já aparece escrito fica como está, e endereço quebrado no fim da linha volta inteiro.

### Feito para LLMs

- Nenhuma linha passa de 1000 caracteres: o leitor de arquivos do Claude Code já cortou linhas muito longas.
- Marcadores `<!-- página 12 -->` permitem citar e conferir a página original.
- A primeira linha registra a origem: `<!-- ALLtoMD 2.0.0 · origem: REQS_WAP.pdf · 117 páginas -->`.
- Identificadores ficam buscáveis: `CFG_SLDEMP` não vira `CFG\_SLDEMP`, ligaduras (`ﬁ`) viram letras normais e espaços especiais viram espaço comum.
- Páginas digitalizadas (imagem sem texto) são avisadas na janela e marcadas no `.md`, para a LLM saber que falta conteúdo.

## Rodando pelo Python (sem o .exe)

Para quem já tem Python 3.10+ ou não pode rodar executáveis baixados:

```bat
git clone https://github.com/joaovbarreto/MDconverter
cd MDconverter
install.bat
```

Depois, jogue os arquivos na pasta `ALLtoMD\` do projeto e dê dois cliques em `ALLtoMD\ALLtoMD.pyw`. O comportamento é o mesmo do `.exe`.

Se faltar alguma biblioteca, ou se alguma estiver desatualizada, o `ALLtoMD.pyw` avisa quais são e oferece instalar na hora. Depois ele reabre sozinho e converte. Se a rede bloquear o `pip`, a janela mostra o erro.

Pela linha de comando:

```bash
python -m mdconverter                 # converte a pasta atual
python -m mdconverter pasta arquivo.pdf --sem-janela --relatorio resumo.txt
```

## Limitações

- **PDF digitalizado** (só imagem) precisa de OCR, que o ALLtoMD não faz. As páginas sem texto são avisadas.
- **Formatos antigos** (`.doc`, `.xls`, `.ppt`) e **e-mail do Outlook** (`.msg`) não são lidos. A janela diz como salvar no formato aceito (no Outlook: Salvar como → HTML).
- **Imagens e gráficos** não são descritos, só o texto alternativo, quando existe.
- **Tabelas muito complexas** de artigos científicos (células mescladas na vertical, sem nenhuma linha) podem sair desalinhadas.
- O Windows pode avisar "O Windows protegeu o computador" na primeira execução, porque o `.exe` não tem assinatura digital. Use **Mais informações → Executar assim mesmo**. O SHA-256 está publicado junto do `.exe`.

## Vindo da versão 1

A versão 2 é só o **ALLtoMD**. As pastas `MDtoPDF`, `PDFtoMD`, `allPDFtoMD` e o `watch_all` foram removidos. A subpasta `MDs` não é mais usada: o `.md` fica ao lado do original. Se você tinha arquivos em `ALLtoMD\MDs`, eles continuam lá e podem ser apagados quando quiser.

Quem usava pelo Python: depois de atualizar o projeto (`git pull`), dê dois cliques em `ALLtoMD\ALLtoMD.pyw`. A versão 2 usa bibliotecas novas (mammoth, python-pptx, Send2Trash) e um PyMuPDF mais recente, e o `.pyw` oferece instalar tudo com um clique.

## Desenvolvimento

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest                  # testes do motor, dos formatos e do app
python tools/make_fixtures.py     # regenera os documentos de teste (precisa de Playwright/Chromium)
python packaging/build.py         # gera dist/ALLtoMD.exe (rode no Windows)
```

- `mdconverter/pdf/`: motor de PDF (extração, tabelas, layout, montagem, renderização).
- `mdconverter/formats/`: Word, PowerPoint, Excel, CSV, HTML, texto, RTF e e-mail.
- `mdconverter/app.py` e `gui.py`: varredura da pasta, limpeza e janela de resultado.
- `tests/`: inclui o checklist do guia de refatoração aplicado a PDFs de teste que reproduzem os problemas reais.

O GitHub Actions roda os testes no Linux e no Windows, gera o `ALLtoMD.exe`, testa o executável convertendo uma pasta e, em cada tag `v*`, publica o executável na página de Releases.

## Licença

[AGPL-3.0](LICENSE). O motor de PDF usa o [PyMuPDF](https://pymupdf.readthedocs.io/), licenciado em AGPL-3.0, e o executável o inclui. Uso pessoal e interno na empresa é livre. Quem distribuir uma versão modificada precisa disponibilizar o código.
