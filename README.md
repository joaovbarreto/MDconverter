# ALLtoMD

[![CI](https://github.com/joaovbarreto/MDconverter/actions/workflows/ci.yml/badge.svg)](https://github.com/joaovbarreto/MDconverter/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/joaovbarreto/MDconverter?label=download)](https://github.com/joaovbarreto/MDconverter/releases/latest)
[![Licença: AGPL-3.0](https://img.shields.io/badge/licen%C3%A7a-AGPL--3.0-blue)](LICENSE)

Converte **PDF (inclusive escaneado), imagens, Word, Excel, PowerPoint, CSV, HTML, TXT, RTF, e-mail e formatos antigos do Office** em Markdown limpo, pensado para ser lido por LLMs como o Claude Code. Funciona local e offline, com um clique.

![Janela de resultado do ALLtoMD](docs/janela.png)

**Por que Markdown?** Para uma LLM, `.md` custa muito menos contexto que PDF e dá para buscar com `grep` (`CFG_SLDEMP`, `centerCode`...). Tabelas, listas e JSON chegam prontos, sem a LLM reinterpretar o PDF a cada sessão.

## Como usar

1. Baixe o **[ALLtoMD.exe](https://github.com/joaovbarreto/MDconverter/releases/latest)** e coloque numa pasta (ex.: `Documentos\ALLtoMD`).
2. Dê **dois cliques** no `ALLtoMD.exe`. Ele converte o que já estiver na pasta e fica na **bandeja**, perto do relógio, vigiando a pasta.
3. Coloque arquivos na pasta. Cada um é convertido sozinho, alguns segundos depois de terminar de copiar, e uma janelinha mostra o resultado. **Enter** ou **Esc** fecha a janela.

Não precisa instalar nada nem ter Python.

**Menu do ícone na bandeja** (botão direito):
- Abrir pasta
- Converter agora
- Originais convertidos vão para a Lixeira (liga/desliga)
- Iniciar com o Windows (liga/desliga)
- Mostrar no menu "Enviar para" (liga/desliga)
- Sair

**Outros jeitos de usar:**
- **Arquivos de qualquer lugar:** clique com o botão direito no arquivo → **Enviar para → ALLtoMD**, ou arraste o arquivo sobre o ícone do `ALLtoMD.exe`. O `.md` fica ao lado do arquivo, e o original não é apagado.
- **Converter uma vez, sem a bandeja:** `ALLtoMD.exe --uma-vez`.

### O que acontece na pasta

A pasta funciona como **caixa de entrada**:

- Cada arquivo convertido ganha um `.md` com o mesmo nome, na própria pasta, e o **original vai para a Lixeira**. Isso pode ser desligado no menu.
- A cada nova conversão, os `.md` gerados nas conversões anteriores vão para a Lixeira. Os de menos de 2 minutos ficam, para que arquivos colocados em sequência não apaguem o resultado um do outro.
- Os `.md` que **você** criou nunca são tocados: o ALLtoMD só mexe nos que ele mesmo gerou, marcados na primeira linha. Se um `.md` seu tiver o mesmo nome, o novo vira `nome (ALLtoMD).md`.
- Se um arquivo não puder ser convertido, ele continua na pasta, e a janela explica o motivo e o que fazer (PDF com senha, arquivo aberto no Excel, arquivo corrompido...).
- Dois arquivos com o mesmo nome (`relatorio.pdf` e `relatorio.docx`) viram `relatorio (pdf).md` e `relatorio (docx).md`.

## Formatos

| Formato | O que é preservado |
|---|---|
| **PDF** | Títulos com hierarquia, parágrafos, listas (inclusive marcadores desenhados), tabelas (zebradas, sem bordas, quebradas entre páginas), código e JSON, links, notas de rodapé, colunas, cards de indicadores e gráficos de barras |
| **PDF escaneado e imagens** (.png, .jpg, .tif, .bmp, .gif, .webp) | Texto por **OCR em português**, com títulos e listas; páginas tortas são endireitadas e fotos deitadas são giradas |
| **Word** (.docx; .doc e .odt antigos) | Títulos, negrito/itálico, listas, tabelas na posição certa, links, notas de rodapé, código, controles de conteúdo, alterações controladas já aceitas |
| **Excel** (.xlsx; .xls, .ods e .xlsb) | Cada aba vira uma tabela, com valores como o Excel mostra (percentuais, datas), células mescladas, links, abas ocultas marcadas |
| **PowerPoint** (.pptx; .ppt e .odp) | Um título por slide, níveis de marcador, links, tabelas, notas do apresentador, texto alternativo de imagens |
| **E-mail** (.eml, o "Fazer download da mensagem" do Gmail) | Assunto, remetente, destinatários, data e corpo. Os **anexos** (PDF, Word, Excel, e-mails encaminhados...) são convertidos no mesmo `.md` |
| **CSV** | Separador detectado sozinho (`;` do Excel brasileiro, `,`, tab, `\|`) e acentos de arquivos ANSI/cp1252 |
| **HTML, TXT, RTF** | Texto, listas, tabelas e links, com a acentuação correta |

Os formatos antigos (`.doc`, `.ppt`, `.odt`...) são convertidos pelo **Office instalado no computador**, de forma invisível, ou pelo LibreOffice, se não houver Office. O `.xls` é lido direto, sem precisar de nenhum dos dois.

## A conversão de PDF

PDF não tem "parágrafos" nem "tabelas": só letras soltas em coordenadas. O ALLtoMD reconstrói a estrutura pela geometria e pela tipografia. Os casos tratados vieram de documentos reais: diário técnico de integração, requisitos, relatórios de ticket, relatórios diagramados com tema escuro, e manuais públicos com mais de 100 páginas.

- **Código e JSON** em fonte monoespaçada, mesmo com fontes Type3 sem nome: payloads em blocos ` ```json ` completos e com os números intactos.
- **Tabelas zebradas, sem bordas, sobre fundo escuro e com células de várias linhas** saem com todas as colunas. Tabelas que continuam na página seguinte são unidas.
- **Relatórios diagramados:** letras espaçadas (`D É F I C I T`) voltam a ser palavras; cards de indicadores viram `- **530k** — Déficit acumulado de TI (fonte)`; gráficos de barras viram `- Rótulo: 8.8`; caixas de destaque saem como texto, não como tabela.
- **Títulos numerados** (`01 Diagnóstico`, `5.1.`) ganham o nível certo. Número de seção em "badge" entra no título.
- **Listas** com marcadores desenhados (bolinhas, quadrados, travessões), itens de várias linhas e aninhamento. Um travessão que só continua a frase ("— analista de...") não vira item.
- **Campos lado a lado** ficam na ordem certa: `**Operador:** MARIA | **Cliente:** 0101`.
- **SQL**, cabeçalho e rodapé removidos, sumário limpo, duas colunas, notas de rodapé (`[^5]`).
- **Links** viram `[texto](endereço)`. Endereço quebrado no fim da linha volta inteiro.

### OCR

Páginas que são só imagem (escaneadas, fotografadas) são lidas pelo Tesseract com o modelo de português. Ele já vem dentro do ALLtoMD, funciona offline e não precisa instalar nada.

Antes da leitura, a imagem é endireitada e limpa (sujeira e contraste). Depois, a leitura é corrigida:
- fragmentos de ruído são descartados;
- marcadores lidos como "e" ou "«" viram itens de lista;
- códigos como `[CFG_LIMCRED]` recuperam o sublinhado que o OCR costuma perder.

As páginas lidas por OCR são marcadas no `.md` e avisadas na janela: confira nomes e números. Cada página leva cerca de 5 segundos.

### Feito para LLMs

- Nenhuma linha passa de 1000 caracteres, porque o leitor de arquivos do Claude Code corta linhas longas.
- Marcadores `<!-- página 12 -->` permitem citar e conferir a página original.
- A primeira linha registra a origem: `<!-- ALLtoMD 2.1.0 · origem: REQS_WAP.pdf · 117 páginas -->`.
- Identificadores ficam buscáveis: `CFG_SLDEMP` não vira `CFG\_SLDEMP`, e ligaduras e espaços especiais são normalizados.

## O aviso do Windows na primeira vez

O `.exe` não tem assinatura digital paga, então o Windows pode mostrar "O Windows protegeu o computador". Para liberar **uma vez**, sem custo, use um destes caminhos:

- **Antes de abrir:** clique com o botão direito no `ALLtoMD.exe` → **Propriedades** → marque **Desbloquear** → **OK**.
- **No aviso:** clique em **Mais informações → Executar assim mesmo**.

O SHA-256 do arquivo é publicado junto do `.exe`, para quem quiser conferir.

## Rodando pelo Python (sem o .exe)

Para quem já tem Python 3.10+ ou não pode rodar executáveis baixados:

```bat
git clone https://github.com/joaovbarreto/MDconverter
cd MDconverter
install.bat
```

Depois, dê dois cliques em `ALLtoMD\ALLtoMD.pyw`. Ele funciona igual ao `.exe`, vigiando a pasta `ALLtoMD\` do projeto. Se faltar alguma biblioteca ou alguma estiver desatualizada, o `.pyw` avisa e oferece instalar na hora.

Pela linha de comando:

```bash
python -m mdconverter pasta --uma-vez                 # converte a pasta uma vez
python -m mdconverter arquivo.pdf --sem-janela        # só o resumo no terminal
python -m mdconverter pasta --manter-originais        # não manda os originais para a Lixeira
```

## Limitações

- **OCR** depende da qualidade da imagem: abaixo de ~150 dpi ou com foto tremida, nomes e números podem sair errados. Escrita à mão não é reconhecida.
- **Formatos antigos** (`.doc`, `.ppt`, `.odt`...) precisam do Office ou do LibreOffice instalado. O `.xls` não precisa.
- **E-mail do Outlook** (`.msg`) não é lido; no Gmail, use "Fazer download da mensagem" (`.eml`).
- **Imagens e gráficos** dentro de documentos não são descritos, só o texto alternativo, quando existe.
- **Tabelas muito complexas** de artigos científicos (células mescladas na vertical, sem nenhuma linha) podem sair desalinhadas.
- O `.exe` roda no Windows 8.1 / Server 2012 R2 ou mais novo.

## Vindo de versões anteriores

- **Da 2.0:** a pasta virou caixa de entrada (os originais vão para a Lixeira) e o duplo clique deixa o ALLtoMD na bandeja. Para o comportamento antigo, use `--uma-vez --manter-originais`.
- **Da 1.x:** as pastas `MDtoPDF`, `PDFtoMD`, `allPDFtoMD`, a subpasta `MDs` e os `convert.py`/`run.bat` não existem mais. Quem usava pelo Python dá dois cliques no `ALLtoMD\ALLtoMD.pyw`, que oferece instalar as bibliotecas novas.

## Desenvolvimento

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest                  # motor de PDF, OCR, formatos, app, bandeja e janela
python tools/make_fixtures.py     # regenera os documentos de teste (Playwright, WeasyPrint e LibreOffice)
python packaging/build.py         # gera dist/ALLtoMD.exe (rode no Windows)
```

- `mdconverter/pdf/`: motor de PDF (extração, tabelas, cards, layout, montagem) e OCR (`ocr.py`).
- `mdconverter/formats/`: Word, PowerPoint, Excel, CSV, HTML, texto, RTF, e-mail e formatos antigos.
- `mdconverter/app.py`, `tray.py` e `gui.py`: caixa de entrada, bandeja e janela de resultado.
- `tests/`: documentos de teste fictícios que reproduzem os problemas reais (nenhum documento pessoal).

O GitHub Actions roda os testes no Linux e no Windows e gera o `ALLtoMD.exe`. Depois testa o executável de verdade no Windows:
- converte uma pasta, inclusive com OCR;
- fica na bandeja e converte um arquivo colocado na pasta com o programa rodando.

Em cada tag `v*`, ele publica o executável na página de Releases.

## Licença

[AGPL-3.0](LICENSE). O motor de PDF usa o [PyMuPDF](https://pymupdf.readthedocs.io/), em AGPL-3.0, que vai dentro do executável. Uso pessoal e interno na empresa é livre; quem distribuir uma versão modificada precisa disponibilizar o código.

Também vão dentro do executável o modelo de português do Tesseract ([tessdata_best](https://github.com/tesseract-ocr/tessdata_best), Apache-2.0) e o [pystray](https://github.com/moses-palmer/pystray) (LGPL-3.0).
