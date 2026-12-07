## Como usar

1. Baixe o **ALLtoMD.exe** abaixo e coloque numa pasta (por exemplo `Documentos\ALLtoMD`).
2. Dê dois cliques no **ALLtoMD.exe**. Ele converte o que estiver na pasta e fica na **bandeja** (perto do relógio), vigiando a pasta.
3. Coloque arquivos na pasta. Cada um é convertido sozinho, e uma janelinha mostra o resultado (Enter ou Esc fecha).

Aceita PDF (inclusive escaneado, por OCR), imagens, Word, Excel, PowerPoint, CSV, HTML, TXT, RTF, e-mail (.eml, com os anexos) e os formatos antigos do Office (.doc, .xls, .ppt).

Cada arquivo ganha um `.md` com o mesmo nome, na mesma pasta. O original convertido vai para a Lixeira, e os `.md` de conversões anteriores também (os seus próprios `.md` nunca são tocados). Pelo ícone da bandeja dá para ligar "Iniciar com o Windows", desligar o envio dos originais para a Lixeira e usar **Enviar para → ALLtoMD** no botão direito de qualquer arquivo.

Não precisa instalar nada nem ter Python. Na primeira vez, o Windows pode avisar "O Windows protegeu o computador" porque o executável não tem assinatura digital. Para liberar de vez: botão direito no `ALLtoMD.exe` → **Propriedades** → marque **Desbloquear** → OK. O SHA-256 do arquivo está em `ALLtoMD.exe.sha256.txt`.

O que mudou e como funciona: veja o [README](https://github.com/joaovbarreto/MDconverter#readme).
