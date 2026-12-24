# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""EternalFanEdit_en.py - interface em inglês: {texto em português: texto em inglês}.

A chave é o modelo exato passado a _t() no código, com os mesmos campos (%s, %d, {nome}...). Para melhorar uma
tradução, mude só o segundo texto. tests/test_idioma.py (ou rodar este arquivo) confere campos e sobras.
"""

EN = {
    "esticada 33% na largura: o erro de 4:3 mostrado como 16:9":
        "stretched 33% in width: the 4:3 shown as 16:9 error",
    "achatada 25% na largura: o erro de 16:9 anamórfico mostrado como 4:3":
        "squeezed 25% in width: the anamorphic 16:9 shown as 4:3 error",
    "NTSC 720x480 marcado com pixel quadrado (esticada 12,5%)":
        "NTSC 720x480 flagged with square pixels (stretched 12.5%)",
    "PAL 720x576 marcado com pixel quadrado (achatada 6%)":
        "PAL 720x576 flagged with square pixels (squeezed 6%)",
    "16:9 anamórfico NTSC marcado com pixel quadrado":
        "anamorphic 16:9 NTSC flagged with square pixels",
    "16:9 anamórfico PAL marcado com pixel quadrado":
        "anamorphic 16:9 PAL flagged with square pixels",
    "esquerda":
        "left",
    "direita":
        "right",
    "em cima":
        "top",
    "embaixo":
        "bottom",
    "proporção real %s (%s)":
        "real aspect ratio %s (%s)",
    "pixel corrigido":
        "corrected pixel",
    "proporção real %s":
        "real aspect ratio %s",
    "barras: ":
        "bars: ",
    "bordas sujas ignoradas: ":
        "dirty edges ignored: ",
    "imagem fora do centro (vai para o centro)":
        "picture off center (will be centered)",
    "falta imagem numa borda":
        "picture missing at one edge",
    "imagem recortada (zoom)":
        "cropped picture (zoom)",
    "mais larga que o esperado (%s): mostra mais imagem dos lados":
        "wider than expected (%s): shows more picture at the sides",
    "zoom de %s%% para cobrir a borda que falta":
        "%s%% zoom to cover the missing edge",
    "como esperado (%s)":
        "as expected (%s)",
    ". INCERTO: %s":
        ". UNCERTAIN: %s",
    "confira":
        "check it",
    " · confiança %s":
        " · confidence %s",
    "alta":
        "high",
    "média":
        "medium",
    "não deu para ler quadros":
        "could not read frames",
    "cena escura demais":
        "scene too dark",
    "cena em fade":
        "scene in a fade",
    "imagem lisa demais":
        "picture too flat",
    "poucos quadros com imagem":
        "few frames with picture",
    " (%d de %d quadros serviram)":
        " (%d of %d frames were usable)",
    "não achei a imagem":
        "could not find the picture",
    "as bordas mudam de um quadro para outro (cena escura nas beiradas?)":
        "the edges change from one frame to another (dark scene around the borders?)",
    "a imagem enche o quadro: pode ter sido %s ou cortada; a comparação com a base decide, ou confira à mão":
        "the picture fills the frame: it may have been %s or cropped; the comparison with the base decides, or "
        "check it by hand",
    "esticada":
        "stretched",
    "achatada":
        "squeezed",
    "Sem vídeo: %s":
        "No video: %s",
    "quadros escuros demais para achar a imagem":
        "frames too dark to find the picture",
    "poucos quadros com imagem (%d)":
        "few frames with picture (%d)",
    "Como a base (sem mexer na imagem)":
        "Like the base (picture untouched)",
    "Sem as bordas pretas (%dx%d, %s)":
        "Without the black borders (%dx%d, %s)",
    "Sem as bordas pretas (não há bordas)":
        "Without the black borders (there are none)",
    "dos lados":
        "at the sides",
    "de cada lado":
        "on each side",
    "de cima e de baixo":
        "at the top and bottom",
    "em cima e embaixo":
        "at top and bottom",
    "4:3 cortando a sobra (a imagem já é 4:3: só tira as bordas)":
        "4:3 cropping the excess (the picture is already 4:3: only removes the borders)",
    "4:3 cortando: a imagem já é 4:3 e ocupa o quadro todo":
        "4:3 cropping: the picture is already 4:3 and fills the whole frame",
    "4:3 cortando a sobra %s: %s px %s (%s%%), sem esticar":
        "4:3 cropping the excess %s: %s px %s (%s%%), no stretching",
    "4:3 cortando: NÃO (cortaria %s%% da imagem, %s)":
        "4:3 cropping: NO (it would cut %s%% of the picture, %s)",
    "mais estreita":
        "narrower",
    "mais larga":
        "wider",
    "4:3 ajustando a proporção (a imagem já é 4:3%s)":
        "4:3 adjusting the aspect ratio (the picture is already 4:3%s)",
    " e ocupa o quadro todo":
        " and fills the whole frame",
    "4:3 ajustando a proporção: a imagem fica %s%% %s (imperceptível)":
        "4:3 adjusting the aspect ratio: the picture becomes %s%% %s (imperceptible)",
    "4:3 ajustando: NÃO (ficaria %s%% %s: esticada artificialmente)":
        "4:3 adjusting: NO (it would be %s%% %s: artificially stretched)",
    "Não deu para medir a imagem com segurança (%s): o vídeo fica como está.":
        "Could not measure the picture reliably (%s): the video stays as it is.",
    "Sem bordas pretas: a imagem ocupa o quadro todo (%dx%d, %s).":
        "No black borders: the picture fills the whole frame (%dx%d, %s).",
    "Bordas pretas: %s. Imagem útil: %dx%d (%s).":
        "Black borders: %s. Useful picture: %dx%d (%s).",
    " Em alguns trechos a imagem começa mais para dentro (%s): o corte vai até ali, para não sobrar faixa "
    "preta neles.":
        " In some parts the picture starts further in (%s): the crop goes that far, so no black strip is left in "
        "them.",
    "medida pela imagem da base: %s %s%% na largura":
        "measured against the base picture: %s %s%% in width",
    "O FFmpeg não foi encontrado (ffmpeg e ffprobe).":
        "FFmpeg was not found (ffmpeg and ffprobe).",
    "Este FFmpeg é antigo demais (falta o filtro '%s' com a opção '%s'). Instale o FFmpeg 6 ou mais novo "
    "(winget install Gyan.FFmpeg).":
        "This FFmpeg is too old (the '%s' filter lacks the '%s' option). Install FFmpeg 6 or newer (winget "
        "install Gyan.FFmpeg).",
    "Este FFmpeg não tem o libx264: não dá para emendar bases H.264 (a maioria dos Blu-ray).":
        "This FFmpeg does not have libx264: H.264 bases (most Blu-rays) cannot be spliced.",
    "Este FFmpeg não tem o libx265: não dá para emendar bases HEVC (UHD).":
        "This FFmpeg does not have libx265: HEVC bases (UHD) cannot be spliced.",
    "Este FFmpeg não tem o libaom-av1: não dá para emendar bases AV1 (clipes do YouTube).":
        "This FFmpeg does not have libaom-av1: AV1 bases (YouTube videos) cannot be spliced.",
    "Este FFmpeg não tem o libvpx-vp9: não dá para emendar bases VP9 (vídeos antigos do YouTube, WebM).":
        "This FFmpeg does not have libvpx-vp9: VP9 bases (older YouTube videos, WebM) cannot be spliced.",
    "Este FFmpeg não decodifica AV1 sem placa de vídeo (falta o libdav1d e o libaom): arquivos AV1 não abrem.":
        "This FFmpeg cannot decode AV1 without a graphics card (libdav1d and libaom are missing): AV1 files do "
        "not open.",
    "Falta o filtro '%s' neste FFmpeg.":
        "The '%s' filter is missing in this FFmpeg.",
    "O vídeo desta base é %s. O EternalFanEdit emenda bases H.264 e HEVC (quase todos os Blu-ray e UHD), AV1 "
    "e VP9 (vídeos do YouTube e WebM) e MPEG-2 (TV, DVD, capturas .mpeg).":
        "This base's video is %s. EternalFanEdit splices H.264 and HEVC bases (nearly all Blu-rays and UHDs), "
        "AV1 and VP9 (YouTube and WebM videos) and MPEG-2 (TV, DVD, .mpeg captures).",
    "A base é %s, mas este FFmpeg não tem o codificador %s, que grava as cenas e as emendas nesse formato. "
    "Instale um FFmpeg completo (winget install Gyan.FFmpeg).":
        "The base is %s, but this FFmpeg does not have the %s encoder, which writes the scenes and splices in "
        "that format. Install a full FFmpeg (winget install Gyan.FFmpeg).",
    "Programa não encontrado (%s). Instale o FFmpeg ou indique o caminho em Opções.":
        "Program not found (%s). Install FFmpeg or set its path in Options.",
    "O FFmpeg falhou":
        "FFmpeg failed",
    "Digite um tempo (por exemplo 1:02:03.456).":
        "Type a time (for example 1:02:03.456).",
    "Para usar quadros (hh:mm:ss:qq) o filme precisa estar aberto.":
        "To use frames (hh:mm:ss:ff) the movie must be open.",
    "Não entendi o tempo \"%s\". Use por exemplo 1:02:03.456":
        "Could not understand the time \"%s\". Use for example 1:02:03.456",
    "Vídeo":
        "Video",
    "Áudio":
        "Audio",
    "Legenda":
        "Subtitle",
    "Anexo":
        "Attachment",
    "Dados":
        "Data",
    "entrelaçado":
        "interlaced",
    "%d canais":
        "%d channels",
    "padrão":
        "default",
    "forçada":
        "forced",
    "comentário":
        "commentary",
    "O arquivo não existe ou não pode ser lido:\n%s":
        "The file does not exist or cannot be read:\n%s",
    "Não consegui abrir o arquivo:\n%s\n%s":
        "Could not open the file:\n%s\n%s",
    "O ffprobe não conseguiu ler os pacotes:\n%s":
        "ffprobe could not read the packets:\n%s",
    "O arquivo base não tem vídeo.":
        "The base file has no video.",
    "%s (por cima)":
        "%s (on top)",
    "Este arquivo não é um projeto do EternalFanEdit.":
        "This file is not an EternalFanEdit project.",
    "Versão da fonte":
        "Source version",
    "Não consegui pôr a versão da fonte na linha do tempo para comparar.":
        "Could not put the source version on the timeline to compare.",
    "Esse trecho da base não está no filme (foi cortado?).":
        "This part of the base is not in the movie (was it cut?).",
    "sem ajuste":
        "no adjustment",
    "cores (diferença média de %s para %s níveis em 255)":
        "colors (average difference from %s to %s levels out of 255)",
    "cores já parecidas (sem ajuste)":
        "colors already similar (no adjustment)",
    "nitidez (realce %s, largura %s px: detalhe da base de %d%% para %d%% do da fonte)":
        "sharpness (boost %s, width %s px: base detail from %d%% to %d%% of the source's)",
    "nitidez já parecida (sem realce)":
        "sharpness already similar (no boost)",
    "Falta o PySide6:   python -m pip install PySide6 numpy":
        "PySide6 is missing:   python -m pip install PySide6 numpy",
    "Falta o numpy:   python -m pip install PySide6 numpy":
        "numpy is missing:   python -m pip install PySide6 numpy",
    "EternalFanEdit_core.py (versão %s) e EternalFanEdit_gui.py (versão %s) não combinam.":
        "EternalFanEdit_core.py (version %s) and EternalFanEdit_gui.py (version %s) do not match.",
    "Falta um arquivo do EternalFanEdit ao lado do EternalFanEdit_gui.py (%s).":
        "An EternalFanEdit file is missing next to EternalFanEdit_gui.py (%s).",
    "Registro":
        "Log",
    "Copiar o registro":
        "Copy the log",
    "Abrir ou fechar o registro":
        "Open or close the log",
    " · começo":
        " · start",
    " · fim":
        " · end",
    "com a proporção da própria fonte (pixels quadrados)":
        "with the source's own aspect ratio (square pixels)",
    "igual à da base depois da análise":
        "same as the base after the analysis",
    "igual à da base (proporção e posição medidas comparando quadros)":
        "same as the base (aspect ratio and position measured by comparing frames)",
    "não deu para igualar à da base pelos quadros: ficou a proporção da própria fonte":
        "could not match the base from the frames: kept the source's own aspect ratio",
    "Esta instalação do Qt não tem suporte a áudio (QtMultimedia).":
        "This Qt installation has no audio support (QtMultimedia).",
    "Não encontrei nenhuma saída de áudio.":
        "No audio output found.",
    "Abra a base":
        "Open the base",
    "Antes":
        "Before",
    "1º da cena":
        "Scene's 1st",
    "Último da cena":
        "Scene's last",
    "Depois":
        "After",
    "Nada escolhido":
        "Nothing selected",
    "Cena":
        "Scene",
    "Nome:":
        "Name:",
    "Início:":
        "Start:",
    "Fim:":
        "End:",
    "Ponto:":
        "Point:",
    "Começa neste tempo da fonte":
        "Starts at this time of the source",
    "Termina neste tempo da fonte":
        "Ends at this time of the source",
    "Entra na base antes deste quadro":
        "Goes into the base before this frame",
    "Duração:":
        "Duration:",
    "Duração na saída":
        "Duration in the output",
    "Imagem":
        "Picture",
    "Automático":
        "Automatic",
    "Automático (da análise)":
        "Automatic (from the analysis)",
    "Preencher":
        "Fill",
    "Preencher a tela da base":
        "Fill the base's screen",
    "Encaixar":
        "Fit",
    "Encaixar inteira (com barras)":
        "Fit whole (with bars)",
    "Esticar":
        "Stretch",
    "Esticar até a área da base":
        "Stretch to the base's area",
    "Zoom, proporção e posição à mão":
        "Zoom, aspect ratio and position by hand",
    "Enquadramento:":
        "Framing:",
    "Igual à base":
        "Same as base",
    "Imagem igual à da base (mesma proporção)":
        "Picture same as the base's (same aspect ratio)",
    "Liga: a imagem da fonte entra com a MESMA proporção e a mesma posição da imagem da base, medidas "
    "comparando quadros iguais das duas. Assim a imagem não estica nem encolhe quando um trecho dá lugar ao "
    "outro (mesmo que um dos dois tenha sido capturado com a proporção um pouco errada, como é comum em "
    "VHS). Onde a imagem da fonte não cobre a tela num pedaço \"por cima\", a base aparece por baixo.\nDesliga: "
    "cada trecho fica com a proporção dele (a fonte com pixels quadrados, como o arquivo dela diz).\nVale "
    "para todos os pedaços desta fonte.":
        "On: the source picture goes in with the SAME aspect ratio and position as the base picture, measured by "
        "comparing matching frames of both. This way the picture neither stretches nor shrinks when one part "
        "gives way to the other (even if one of them was captured with a slightly wrong aspect ratio, as is "
        "common with VHS). Where the source picture does not cover the screen in an \"on top\" piece, the base "
        "shows underneath.\nOff: each part keeps its own aspect ratio (the source with square pixels, as its file "
        "says).\nApplies to every piece of this source.",
    "Proporção (%):":
        "Aspect (%):",
    "Mover → (px):":
        "Move → (px):",
    "Mover ↓ (px):":
        "Move ↓ (px):",
    "Medir":
        "Measure",
    "Medir a proporção desta cena":
        "Measure this scene's aspect ratio",
    "Lê quadros da cena e acha a área útil (sem barras e sem bordas sujas de VHS), a proporção real e se a "
    "imagem está esticada, recortada ou fora do centro.":
        "Reads frames of the scene and finds the useful area (without bars and dirty VHS edges), the real aspect "
        "ratio and whether the picture is stretched, cropped or off center.",
    "Ajustar":
        "Adjust",
    "Ajustar à mão":
        "Adjust by hand",
    "Passa o enquadramento desta cena para Manual (zoom, proporção e posição).":
        "Switches this scene's framing to Manual (zoom, aspect ratio and position).",
    "Progressiva":
        "Progressive",
    "Telecine → IVTC (NTSC 29,97 de filme)":
        "Telecine → IVTC (NTSC 29.97 from film)",
    "Desentrelaçar":
        "Deinterlace",
    "Entrelaçamento:":
        "Interlacing:",
    "Som da cena":
        "Scene sound",
    "Tom natural":
        "Natural pitch",
    "Tom natural (como uma fita: desfaz o PAL)":
        "Natural pitch (like a tape: undoes PAL)",
    "Manter tom":
        "Keep pitch",
    "Manter o tom (atempo)":
        "Keep the pitch (atempo)",
    "Legenda da cena (opcional)":
        "Scene subtitles (optional)",
    "Escolher...":
        "Choose...",
    "Tirar":
        "Remove",
    "▶ Emendas":
        "▶ Splices",
    "▶ Prévia das emendas":
        "▶ Splice preview",
    "Remover":
        "Remove",
    "Remover da linha do tempo":
        "Remove from the timeline",
    "Um quadro para %s":
        "One frame %s",
    "trás":
        "back",
    "a frente":
        "forward",
    "Escolha um pedaço ou uma cena":
        "Choose a piece or a scene",
    "Clique num pedaço da linha do tempo, ou marque uma cena encontrada na lista da esquerda.":
        "Click a piece of the timeline, or tick a found scene in the list on the left.",
    "%d quadros\nSai do arquivo base sem recodificar (só os quadros perto de uma emenda podem ser "
    "recodificados, se for preciso).":
        "%d frames\nTaken from the base file without re-encoding (only frames near a splice may be re-encoded, if "
        "needed).",
    "Cortar":
        "Cut",
    "Cortar este pedaço do filme":
        "Cut this piece out of the movie",
    "↺ Análise":
        "↺ Analysis",
    "Voltar este pedaço ao da análise":
        "Return this piece to the analysis result",
    "Tirar de cima":
        "Take off top",
    "Desligar \"por cima\" desta fonte":
        "Turn off \"on top\" for this source",
    "Por cima: %s":
        "On top: %s",
    "Imagem e som da fonte":
        "Picture and sound from the source",
    "Neste pedaço a fonte está por cima da base: a imagem e o som dela entram no filme, no mesmo tempo da "
    "base (os pedaços são refeitos sozinhos pela análise; o começo e o fim não precisam de ajuste). Para ver "
    "a base de novo aqui, desligue \"por cima\" na faixa da fonte.":
        "In this piece the source is on top of the base: its picture and sound go into the movie, at the same "
        "time as the base (the pieces are rebuilt automatically by the analysis; start and end need no "
        "adjustment). To see the base here again, turn off \"on top\" on the source's track.",
    "Remover a cena":
        "Remove the scene",
    "Cena inserida":
        "Inserted scene",
    "Fonte: %s":
        "Source: %s",
    "%s · q%d":
        "%s · f%d",
    "substitui":
        "replaces",
    "%d quadros":
        "%d frames",
    "Velocidade: ×%.5f":
        "Speed: ×%.5f",
    "fonte PAL acelerada: volta para a velocidade do filme":
        "sped-up PAL source: goes back to the movie's speed",
    "fonte mais lenta":
        "slower source",
    "\nDe trás para frente (a edição da base toca este pedaço da fonte ao contrário).":
        "\nBackwards (the base's edit plays this piece of the source in reverse).",
    "\nO som da fonte está %d ms %s em relação à imagem dela: corrigido.":
        "\nThe source's sound is %d ms %s relative to its picture: corrected.",
    "atrasado":
        "late",
    "adiantado":
        "early",
    " · ◀ ao contrário":
        " · ◀ reversed",
    "Tom:":
        "Pitch:",
    "Correção do som":
        "Sound correction",
    "Silêncio":
        "Silence",
    "Ganho do som da cena (o automático iguala o volume da fonte ao da base)":
        "Scene sound gain (automatic matches the source's volume to the base's)",
    " · pela proporção desta cena":
        " · from this scene's aspect ratio",
    "Medir de novo":
        "Measure again",
    "Proporção desta cena: ":
        "This scene's aspect ratio: ",
    "\nO automático fica com o enquadramento da fonte. Confira na imagem e, se precisar, use Ajustar à mão.":
        "\nAutomatic keeps the source's framing. Check the picture and, if needed, use Adjust by hand.",
    "\nEsta cena tem outro enquadramento que o resto da fonte: o automático usa o dela.":
        "\nThis scene has a different framing from the rest of the source: automatic uses its own.",
    "Proporção da fonte: ":
        "Source aspect ratio: ",
    "Proporção da cena \"%s\": %s":
        "Aspect ratio of scene \"%s\": %s",
    "sem nome":
        "unnamed",
    "Medindo a proporção da cena \"%s\"":
        "Measuring the aspect ratio of scene \"%s\"",
    "Legenda da cena (.srt no tempo da fonte)":
        "Scene subtitles (.srt in source time)",
    "Legendas SRT (*.srt)":
        "SRT subtitles (*.srt)",
    "2 s antes":
        "2 s before",
    "começo":
        "start",
    "2 s depois":
        "2 s after",
    "Comparar — %s":
        "Compare — %s",
    "%s\nAs duas versões na mesma minutagem: 0:00 é onde a base e a fonte começam a ser diferentes. Cada uma "
    "aparece como vai sair no filme, com 2 s antes e depois para você ver as emendas.":
        "%s\nBoth versions at the same time: 0:00 is where the base and the source start to differ. Each one "
        "looks as it will in the movie, with 2 s before and after so you can see the splices.",
    "Preparando...":
        "Preparing...",
    "▶ Tocar":
        "▶ Play",
    "Ouvir:":
        "Listen to:",
    "Fonte":
        "Source",
    "Preparando…":
        "Preparing…",
    "Preparando as duas versões (como vão sair no filme)...":
        "Preparing both versions (as they will look in the movie)...",
    "Manter a base":
        "Keep the base",
    "Usar a versão da fonte":
        "Use the source version",
    "Fechar":
        "Close",
    "Som: %s":
        "Sound: %s",
    "⚠ Sem comparação":
        "⚠ No comparison",
    "Não consegui preparar a comparação: %s":
        "Could not prepare the comparison: %s",
    "(sem prévia)":
        "(no preview)",
    "✓ fonte %s s":
        "✓ source %s s",
    "✓ mesma duração":
        "✓ same duration",
    "Pronto. A versão da fonte é %s s %s que a da base. Toque as duas ou arraste a barra; a tira de imagens "
    "mostra os mesmos pontos das duas.":
        "Ready. The source version is %s s %s than the base's. Play both or drag the bar; the image strip shows "
        "the same points of the two.",
    "mais longa":
        "longer",
    "mais curta":
        "shorter",
    "Pronto. As duas versões têm a mesma duração.":
        "Ready. Both versions have the same duration.",
    " antes":
        " before",
    "■ Parar":
        "■ Stop",
    "Comparação: %s — ficou %s.":
        "Comparison: %s — kept %s.",
    "a versão da fonte":
        "the source version",
    "a base":
        "the base",
    "Gerar o fan edit":
        "Generate the fan edit",
    "Escolher…":
        "Choose…",
    "Arquivo:":
        "File:",
    "opcional":
        "optional",
    "Título:":
        "Title:",
    "Sem perda":
        "Lossless",
    "Quase":
        "Near",
    "Base de mais de 5 GB (o remux de um filme): os quadros recodificados (cenas inseridas e pontes) usam "
    "CRF. Menor = melhor e maior. 14 é visualmente sem perda.":
        "Base over 5 GB (a movie remux): the re-encoded frames (inserted scenes and bridges) use CRF. Lower = "
        "better and larger. 14 is visually lossless.",
    "Qualidade:":
        "Quality:",
    "Qualidade das cenas (só o que é recodificado)":
        "Scene quality (only what is re-encoded)",
    "Codificador:":
        "Encoder:",
    "Velocidade do codificador:":
        "Encoder speed:",
    "Capítulos":
        "Chapters",
    "Criar um capítulo no começo de cada cena inserida":
        "Create a chapter at the start of each inserted scene",
    "Conferir":
        "Verify",
    "Conferir o arquivo no fim (emendas e cenas quadro a quadro, áudio da base)":
        "Verify the file at the end (splices and scenes frame by frame, base audio)",
    "Fonte %d · %s · %s":
        "Source %d · %s · %s",
    "O arquivo escolhido aqui é copiado SEM recodificar onde ele aparece; o resto é recodificado (em alta "
    "qualidade) no formato dele.\nUse o de uma fonte \"por cima\" quando ela tem a imagem melhor que a base "
    "(ex.: base VHS, fonte remux).":
        "The file chosen here is copied WITHOUT re-encoding wherever it appears; the rest is re-encoded (in high "
        "quality) in its format.\nUse an \"on top\" source's format when its picture is better than the base's "
        "(e.g. VHS base, remux source).",
    "Formato:":
        "Format:",
    "Vídeo final no formato de:":
        "Final video in the format of:",
    "Tira as bordas pretas em volta da imagem e, se quiser, enche um quadro 4:3.\n• Cortando a sobra: corta "
    "um pouquinho dos lados (ou de cima e de baixo) para dar 4:3, sem esticar nada. Numa captura de TV, a "
    "sobra dos lados é a margem que fica fora do quadro 4:3 (e que as TVs de tubo escondiam).\n• Ajustando a "
    "proporção: muda só o formato do pixel (nenhum pixel é refeito; o player estica na tela). Só é oferecido "
    "até 3% de diferença: acima disso a imagem ficaria esticada artificialmente.\nA imagem é medida de novo "
    "no vídeo pronto (num remux de várias fontes, cada trecho pode ter a imagem num lugar), e o corte é "
    "sempre por dentro: não sobra faixa preta.\nCortar exige gravar o vídeo INTEIRO de novo, na qualidade "
    "escolhida acima: sem perda, cada pixel que fica sai idêntico (conferido quadro a quadro), mas o arquivo "
    "fica muito maior.":
        "Removes the black borders around the picture and, if you want, fills a 4:3 frame.\n• Cropping the "
        "excess: cuts a little off the sides (or top and bottom) to reach 4:3, without stretching anything. In a "
        "TV capture, the excess at the sides is the margin outside the 4:3 frame (which tube TVs used to hide).\n"
        "• Adjusting the aspect ratio: only changes the pixel shape (no pixel is redone; the player stretches it "
        "on screen). Only offered up to a 3% difference: above that the picture would look artificially "
        "stretched.\nThe picture is measured again on the finished video (in a remux of several sources, each "
        "part may have the picture in a different place), and the crop is always inwards: no black strip is "
        "left.\nCropping requires writing the WHOLE video again, at the quality chosen above: when lossless, "
        "every pixel kept is identical (verified frame by frame), but the file gets much larger.",
    "Moldura:":
        "Border:",
    "Imagem do vídeo final":
        "Final video picture",
    "Gerar":
        "Generate",
    "Cancelar":
        "Cancel",
    "Pasta":
        "Folder",
    "Remux de mais de 5 GB":
        "Remux over 5 GB",
    "Quase sem perda e compatível: CRF 4 no perfil e no nível da própria base, com o limite de taxa do "
    "Blu-ray. Diferença invisível; toca em tudo que toca a base (TVs, sticks).":
        "Near lossless and compatible: CRF 4 in the base's own profile and level, with the Blu-ray rate limit. "
        "Invisible difference; plays on everything that plays the base (TVs, sticks).",
    "Quase sem perda: %s CRF 4. Diferença invisível e um arquivo bem menor que o sem perda.":
        "Near lossless: %s CRF 4. Invisible difference and a much smaller file than lossless.",
    "Perda mínima":
        "Minimal loss",
    "Perda mínima (MPEG-2 quantizador 1, ~50 dB): o mais perto de sem perda.\nO MPEG-2 não tem modo sem "
    "perda. As cenas e as pontes das emendas são gravadas com o menor quantizador (1), entrelaçadas como o "
    "vídeo (campo por campo), e conferidas quadro a quadro: diferença invisível (~50 dB). Tudo o que vem do "
    "arquivo MPEG-2 é copiado sem perda nenhuma.":
        "Minimal loss (MPEG-2 quantizer 1, ~50 dB): the closest to lossless.\nMPEG-2 has no lossless mode. Scenes "
        "and splice bridges are written with the lowest quantizer (1), interlaced like the video (field by "
        "field), and verified frame by frame: invisible difference (~50 dB). Everything that comes from the "
        "MPEG-2 file is copied with no loss at all.",
    "Sem perda: as cenas e as pontes das emendas são gravadas em %s lossless e conferidas quadro a quadro "
    "(cada quadro sai idêntico ao calculado). O arquivo fica bem maior, e a taxa dessas partes passa do que "
    "alguns aparelhos aguentam.\n":
        "Lossless: scenes and splice bridges are written in lossless %s and verified frame by frame (every frame "
        "is identical to the computed one). The file gets much larger, and the bitrate of these parts exceeds "
        "what some devices can handle.\n",
    "Perda mínima: o H.264 só tem modo sem perda no perfil High 4:4:4 Predictive, e depois de um trecho "
    "nesse perfil os players (VLC, mpv, MPC, Kodi: todos usam o decodificador do FFmpeg) erram a cor dos "
    "quadros copiados da base que vêm em seguida. Por isso as cenas e as pontes são gravadas com o menor "
    "quantizador do perfil da própria base (qp %d): 1 ou 2 níveis em 255 (acima de 60 dB), conferido quadro "
    "a quadro. O arquivo fica bem maior.\n":
        "Minimal loss: H.264 only has a lossless mode in the High 4:4:4 Predictive profile, and after a stretch "
        "in that profile players (VLC, mpv, MPC, Kodi: all use FFmpeg's decoder) get the colors wrong on the "
        "copied base frames that follow. So scenes and bridges are written with the lowest quantizer of the "
        "base's own profile (qp %d): 1 or 2 levels out of 255 (above 60 dB), verified frame by frame. The file "
        "gets much larger.\n",
    "Quase · CRF 4":
        "Near · CRF 4",
    "Quase · TV":
        "Near · TV",
    "Medindo…":
        "Measuring…",
    "Medindo as bordas pretas da imagem (uns segundos)...":
        "Measuring the picture's black borders (a few seconds)...",
    "⚠ Sem medida":
        "⚠ Not measured",
    "Não deu para medir a imagem: %s":
        "Could not measure the picture: %s",
    "Como está":
        "As is",
    "Sem bordas":
        "No borders",
    "4:3 cortando":
        "4:3 cropping",
    "4:3 ajustando":
        "4:3 adjusting",
    "  (recomendado)":
        "  (recommended)",
    " Com a moldura, o vídeo inteiro é gravado de novo na qualidade acima: sem perda, o arquivo fica bem "
    "maior (num clipe do YouTube, umas 30 vezes; quase sem perda, umas 10).":
        " With the border option, the whole video is written again at the quality above: when lossless, the file "
        "gets much larger (for a YouTube video, about 30 times; near lossless, about 10).",
    " No H.264 o vídeo inteiro sai sem perda de verdade (perfil High 4:4:4: toca no computador; para TVs e "
    "sticks, use Quase sem perda).":
        " In H.264 the whole video comes out truly lossless (High 4:4:4 profile: plays on a computer; for TVs "
        "and sticks, use Near lossless).",
    "⚠ incerto":
        "⚠ uncertain",
    " · grava tudo de novo":
        " · rewrites everything",
    "Arquivo final":
        "Final file",
    "O arquivo já existe. Substituir?\n\n%s":
        "The file already exists. Replace it?\n\n%s",
    "Cancelando...":
        "Canceling...",
    "\nPRONTO em %d min %02d s: %s":
        "\nDONE in %d min %02d s: %s",
    "✓ Pronto\n\n%s\n\n%s":
        "✓ Done\n\n%s\n\n%s",
    "Cancelado.":
        "Canceled.",
    "⚠ A conferência encontrou problemas. O arquivo ficou como .parcial.mkv:\n\n":
        "⚠ Verification found problems. The file was kept as .parcial.mkv:\n\n",
    "ERRO: ":
        "ERROR: ",
    "Erro inesperado. Veja o registro.":
        "Unexpected error. See the log.",
    "Opções":
        "Options",
    "Versão:":
        "Version:",
    "não encontrado":
        "not found",
    "Comparar imagem ao analisar":
        "Compare picture when analyzing",
    "Depois de analisar uma fonte, comparar a imagem dela com a da base (EternalQuality): a melhor fica por "
    "cima; a pior só completa o que falta":
        "After analyzing a source, compare its picture with the base's (EternalQuality): the better one goes on "
        "top; the worse one only fills in what is missing",
    "Limpar cache":
        "Clear cache",
    "Limpar o cache (sons já lidos)":
        "Clear the cache (sound already read)",
    "Programas (*.exe);;Todos (*)":
        "Programs (*.exe);;All (*)",
    "Pasta do EternalQuality (a que tem o EternalQuality_comparar.py)":
        "EternalQuality folder (the one with EternalQuality_comparar.py)",
    "Essa pasta não tem o EternalQuality (EternalQuality_comparar.py).":
        "That folder does not have EternalQuality (EternalQuality_comparar.py).",
    "Cache limpo (%.1f MB).":
        "Cache cleared (%.1f MB).",
    "Inserir cena":
        "Insert scene",
    "Fonte:":
        "Source:",
    "ex.: 0:12:31.200":
        "e.g. 0:12:31.200",
    "ex.: 0:13:36.050":
        "e.g. 0:13:36.050",
    "Entra na base antes deste quadro (o da agulha)":
        "Goes into the base before this frame (the playhead's)",
    "⚠ Agulha fora da base":
        "⚠ Playhead off the base",
    "Ponha a agulha num pedaço da base, no ponto onde a cena deve entrar.":
        "Put the playhead on a piece of the base, at the point where the scene should go in.",
    "O fim precisa vir depois do começo.":
        "The end must come after the start.",
    "Não consegui ler a prévia: %s":
        "Could not read the preview: %s",
    "A prévia saiu vazia.":
        "The preview came out empty.",
    "Só o lugar":
        "Slot only",
    "Volta para o começo do lugar":
        "Back to the start of the slot",
    "◀ quadro":
        "◀ frame",
    "Um quadro para trás":
        "One frame back",
    "Toca o trecho (o lugar e um pouco antes e depois)":
        "Plays the clip (the slot and a bit before and after)",
    "quadro ▶":
        "frame ▶",
    "Um quadro para frente":
        "One frame forward",
    "Vai para o fim do lugar":
        "Goes to the end of the slot",
    "Quanto mostrar antes e depois do lugar":
        "How much to show before and after the slot",
    "Repetir":
        "Loop",
    "Escolha um lugar":
        "Choose a slot",
    "preparando…":
        "preparing…",
    "preparando a simulação…":
        "preparing the simulation…",
    "não deu para preparar: %s":
        "could not prepare: %s",
    "Depois · igual":
        "After · same",
    "no lugar (%d de %d)":
        "in the slot (%d of %d)",
    "%s antes do lugar":
        "%s before the slot",
    "%s depois do lugar":
        "%s after the slot",
    "%s · q%d · %s":
        "%s · f%d · %s",
    "antes":
        "before",
    "depois":
        "after",
    "Reordenar cenas":
        "Reorder scenes",
    "Cada linha é um <b>lugar</b> do filme (o tempo dele não muda) com a <b>cena da fonte</b> que toca nele. "
    "Troque as cenas de lugar, junte dois lugares emendados (o mesmo plano repetido vira um só, esticado) ou "
    "mude o trecho da fonte. <b>Esticar para caber</b>: a cena fica mais lenta (ou mais rápida) para durar "
    "exatamente o lugar, e o que vem depois continua no mesmo ponto. A coluna da referência mostra o que a "
    "base tem naquele lugar. ⚠ = a mesma imagem de um lugar logo antes (o efeito de repetição).":
        "Each row is a <b>slot</b> of the movie (its time does not change) with the <b>source scene</b> that "
        "plays in it. Swap scenes between slots, join two adjacent slots (the same repeated shot becomes one, "
        "stretched) or change the stretch of the source. <b>Stretch to fit</b>: the scene gets slower (or "
        "faster) to last exactly as long as the slot, and what comes after stays at the same point. The "
        "reference column shows what the base has in that slot. ⚠ = the same picture as a slot just before (the "
        "repetition effect).",
    "Lugar":
        "Slot",
    "Trecho":
        "Clip",
    "Vel.":
        "Spd.",
    "Aviso":
        "Notice",
    "▲  Subir":
        "▲  Move up",
    "Troca a cena deste lugar com a do lugar de cima (Alt+↑)":
        "Swaps this slot's scene with the one in the slot above (Alt+↑)",
    "▼  Descer":
        "▼  Move down",
    "Troca a cena deste lugar com a do lugar de baixo (Alt+↓)":
        "Swaps this slot's scene with the one in the slot below (Alt+↓)",
    "⇄  Trocar":
        "⇄  Swap",
    "Escolha dois lugares (Ctrl+clique) e troque as cenas deles":
        "Choose two slots (Ctrl+click) and swap their scenes",
    "⊕  Juntar":
        "⊕  Join",
    "Junta este lugar com o seguinte num lugar só (emendados, ou com até 3 quadros da base entre eles, que "
    "passam a fazer parte do lugar). Se as duas cenas forem o mesmo plano (a repetição), fica o plano "
    "inteiro, esticado para durar os dois. Com outra cena depois (um \"rebobinar\"), fica a primeira, esticada "
    "até o fim do lugar juntado.":
        "Joins this slot with the next one into a single slot (adjacent, or with up to 3 base frames between "
        "them, which become part of the slot). If both scenes are the same shot (the repetition), the whole shot "
        "stays, stretched to last both. With another scene after it (a \"rewind\"), the first one stays, stretched "
        "to the end of the joined slot.",
    "Este lugar volta a mostrar a base (a referência); a fonte não entra mais nele":
        "This slot shows the base again (the reference); the source no longer goes into it",
    "⚠  Próxima":
        "⚠  Next",
    "Vai para o próximo lugar que repete a imagem de um lugar logo antes":
        "Goes to the next slot that repeats the picture of a slot just before",
    "Esticar para caber: a cena muda de velocidade para durar exatamente o lugar (o tempo do filme fica "
    "igual).\nVelocidade normal: a cena na velocidade do arquivo da fonte; se for mais longa, termina no fim "
    "do lugar; se for mais curta, o resto do lugar fica com a base.":
        "Stretch to fit: the scene changes speed to last exactly as long as the slot (the movie's time stays the "
        "same).\nNormal speed: the scene at the source file's speed; if longer, it ends at the end of the slot; "
        "if shorter, the rest of the slot shows the base.",
    "Encaixe:":
        "Fit:",
    "ex.: 0:00:28.100":
        "e.g. 0:00:28.100",
    "De:":
        "From:",
    "Até:":
        "To:",
    "Usar este trecho":
        "Use this stretch",
    "Voltar tudo ao da análise":
        "Return everything to the analysis",
    "Desfaz tudo o que foi mudado aqui nesta fonte (também o que foi aplicado antes)":
        "Undoes everything changed here for this source (including what was applied before)",
    "Aplicar":
        "Apply",
    "Trocar de fonte perde o que foi mexido nesta (ainda não aplicado). Continuar?":
        "Switching sources loses the changes made to this one (not applied yet). Continue?",
    "mudado":
        "changed",
    "reordenada":
        "reordered",
    "Repete a imagem do lugar %d":
        "Repeats the picture of slot %d",
    "Mudado (ainda não aplicado)":
        "Changed (not applied yet)",
    "Reordenada":
        "Reordered",
    "De trás para frente":
        "Reversed",
    "Mais lenta":
        "Slower",
    "Mais rápida":
        "Faster",
    "%d lugares%s":
        "%d slots%s",
    "%d repete(m) a imagem de um lugar logo antes":
        "%d repeat(s) the picture of a slot just before",
    "Lugar: %s (%d quadros).":
        "Slot: %s (%d frames).",
    " Cena: %s; toca a %s.":
        " Scene: %s; plays at %s.",
    "Nenhum lugar repete a imagem de um lugar logo antes.":
        "No slot repeats the picture of a slot just before.",
    "Voltar tudo desta fonte ao que a análise pôs (também o que já tinha sido aplicado antes)?":
        "Return everything from this source to what the analysis set (including what had been applied before)?",
    "sem base":
        "no base",
    "Sem base":
        "No base",
    "Use Escolher a base (o BDRemux) ou arraste o arquivo para a janela.":
        "Use Choose the base (the BDRemux) or drag the file onto the window.",
    "★ melhor":
        "★ best",
    "completa":
        "fills in",
    "igual":
        "same",
    "⚠ não encontrado":
        "⚠ not found",
    "⚠ ilegível":
        "⚠ unreadable",
    "na fila":
        "in queue",
    "não analisada":
        "not analyzed",
    "imagem · %d · %d%%":
        "picture · %d · %d%%",
    "%d cena%s · %d%%":
        "%d scene%s · %d%%",
    "Prévia: %s":
        "Preview: %s",
    "Novo projeto":
        "New project",
    "Abrir projeto...":
        "Open project...",
    "Salvar projeto":
        "Save project",
    "Salvar projeto como...":
        "Save project as...",
    "Escolher a base...":
        "Choose the base...",
    "O arquivo de melhor qualidade (o BDRemux) que recebe as cenas":
        "The best-quality file (the BDRemux), which receives the scenes",
    "Adicionar fontes...":
        "Add sources...",
    "Um ou mais arquivos que têm as cenas extras (DVD, TV, VHS, outra versão...)":
        "One or more files that have the extra scenes (DVD, TV, VHS, another version...)",
    "Analisar fontes":
        "Analyze sources",
    "Sincroniza cada fonte com a base e acha as cenas que só ela tem":
        "Syncs each source with the base and finds the scenes only it has",
    "Inserir cena manualmente...":
        "Insert scene manually...",
    "Remover o escolhido":
        "Remove selected",
    "Reordenar e esticar cenas...":
        "Reorder and stretch scenes...",
    "Troca as cenas de uma fonte \"por cima\" de lugar, junta repetições e estica as cenas para caber no tempo "
    "de cada lugar":
        "Swaps the scenes of an \"on top\" source, joins repetitions and stretches scenes to fit the time of each "
        "slot",
    "Marcar início do corte":
        "Mark cut start",
    "Marcar fim do corte":
        "Mark cut end",
    "Cortar o trecho marcado do filme":
        "Cut the marked part out of the movie",
    "Tira do filme os quadros da base entre as marcas I e O":
        "Removes from the movie the base frames between the I and O marks",
    "Desfazer":
        "Undo",
    "Refazer":
        "Redo",
    "Prévia (tocar)":
        "Preview (play)",
    "Gera e toca uma prévia da saída a partir da agulha (ou das emendas da cena)":
        "Generates and plays a preview of the output from the playhead (or of the scene's splices)",
    "Gerar fan edit...":
        "Generate fan edit...",
    "Gera o MKV final":
        "Generates the final MKV",
    "Fontes":
        "Sources",
    "Analisar":
        "Analyze",
    "Inserir":
        "Insert",
    "Reordenar":
        "Reorder",
    "Prévia":
        "Preview",
    "Salvar":
        "Save",
    "Opções...":
        "Options...",
    "Sobre o EternalFanEdit":
        "About EternalFanEdit",
    "Quadro anterior":
        "Previous frame",
    "Quadro seguinte":
        "Next frame",
    "Voltar 1 s":
        "Back 1 s",
    "Avançar 1 s":
        "Forward 1 s",
    "Emenda anterior":
        "Previous splice",
    "Emenda seguinte":
        "Next splice",
    "Aproximar":
        "Zoom in",
    "Afastar":
        "Zoom out",
    "Ver tudo":
        "See all",
    "Marcar o começo do trecho para cortar (I)":
        "Mark the start of the part to cut (I)",
    "Marcar o fim do trecho para cortar (O)":
        "Mark the end of the part to cut (O)",
    "Cortar da base o trecho marcado (Ctrl+X)":
        "Cut the marked part from the base (Ctrl+X)",
    "Desfazer (Ctrl+Z)":
        "Undo (Ctrl+Z)",
    "Refazer (Ctrl+Y)":
        "Redo (Ctrl+Y)",
    "Inserir uma cena na mão no ponto da agulha (Ctrl+I)":
        "Insert a scene by hand at the playhead (Ctrl+I)",
    "Reordenar e esticar as cenas de uma fonte \"por cima\" (Ctrl+R)":
        "Reorder and stretch the scenes of an \"on top\" source (Ctrl+R)",
    "Aproximar (+ ou roda do mouse)":
        "Zoom in (+ or mouse wheel)",
    "Afastar (−)":
        "Zoom out (−)",
    "Ver o filme inteiro (0)":
        "See the whole movie (0)",
    "Principal":
        "Main",
    "&Arquivo":
        "&File",
    "Sair":
        "Exit",
    "&Editar":
        "&Edit",
    "&Ver":
        "&View",
    "A&juda":
        "&Help",
    "BASE  ·  o arquivo de melhor qualidade (o BDRemux)":
        "BASE  ·  the best-quality file (the BDRemux)",
    "FONTES":
        "SOURCES",
    "FONTES  ·  de onde vêm as cenas":
        "SOURCES  ·  where the scenes come from",
    "Arraste arquivos para cá (ou use \"Adicionar fontes\")":
        "Drag files here (or use \"Add sources\")",
    "Ajustes":
        "Settings",
    "Ajustes da análise da fonte escolhida":
        "Analysis settings of the chosen source",
    "Som":
        "Sound",
    "Som (se o som for outro, vai pela imagem sozinho)":
        "Sound (if the sound is different, it switches to picture on its own)",
    "Imagem (o mesmo vídeo com outra música)":
        "Picture (the same video with different music)",
    "Som: a fonte é encontrada na base pelo áudio (o mesmo filme/show com o mesmo som). É o padrão. Se o som "
    "da fonte não tiver nada a ver com o da base, a análise passa sozinha para a imagem.\nImagem: cada quadro "
    "da base é procurado na fonte. Serve para o mesmo videoclipe com outra música, uma edição diferente do "
    "mesmo material (cenas fora de ordem, repetidas, aceleradas) ou uma fonte sem som. Nos pedaços \"por "
    "cima\" só a IMAGEM da fonte entra: o som continua sempre o da base.\nMudar aqui pede uma análise nova "
    "(F5).":
        "Sound: the source is located in the base by audio (the same movie/show with the same sound). This is "
        "the default. If the source's sound has nothing to do with the base's, the analysis switches to picture "
        "on its own.\nPicture: each base frame is searched for in the source. For the same music video with "
        "another song, a different edit of the same material (scenes out of order, repeated, sped up) or a "
        "source without sound. In \"on top\" pieces only the source's PICTURE goes in: the sound is always the "
        "base's.\nChanging this requires a new analysis (F5).",
    "Sincronia:":
        "Sync:",
    "Sincronizar pela":
        "Sync by",
    "Suave 0,5 s":
        "Smooth 0.5 s",
    "Suave 1 s":
        "Smooth 1 s",
    "Suave 0,25 s":
        "Smooth 0.25 s",
    "Seca":
        "Hard",
    "Numa fonte sincronizada pela imagem, quando a imagem passa da fonte para a base (ou volta) no meio de "
    "uma cena (a fonte não tem aqueles quadros), a troca de qualidade e de cor aparece de repente. Suave: a "
    "imagem de uma se mistura aos poucos com a da outra, no mesmo momento, durante esse tempo (só nos "
    "quadros da fonte, perto da troca). Nos cortes de cena e nas telas pretas a troca continua seca.\nPrecisa "
    "da análise da 1.8 (se a fonte foi analisada antes, analise de novo).":
        "For a source synced by picture, when the picture goes from source to base (or back) in the middle of a "
        "scene (the source lacks those frames), the change in quality and color shows abruptly. Smooth: one "
        "picture gradually blends into the other, at the same moment, over this time (only on source frames, "
        "near the switch). At scene cuts and black screens the switch stays hard.\nRequires the 1.8 analysis (if "
        "the source was analyzed before that, analyze it again).",
    "Troca:":
        "Switch:",
    "Troca fonte ↔ base na mesma cena":
        "Source ↔ base switch within a scene",
    "Cores e nitidez":
        "Colors and sharpness",
    "Só cores":
        "Colors only",
    "Não":
        "No",
    "Quando o vídeo final sai no formato desta fonte, os pedaços que vêm da base são recodificados nesse "
    "formato. Com isto ligado, eles saem com as cores (brilho, contraste, tom, saturação) e a nitidez "
    "aproximadas das da fonte, para a troca entre as duas aparecer menos.\nSem IA e sem nada inventado: só "
    "filtros comuns do FFmpeg (curvas de cor, mistura de canais e máscara de nitidez, que realça as bordas "
    "que já existem), medidos nos quadros em que base e fonte são iguais.\nNo formato da base nada muda: a "
    "base continua copiada sem perda.":
        "When the final video uses this source's format, the pieces that come from the base are re-encoded in "
        "that format. With this on, their colors (brightness, contrast, tint, saturation) and sharpness are "
        "brought close to the source's, so the switch between the two is less visible.\nNo AI and nothing made "
        "up: only ordinary FFmpeg filters (color curves, channel mixing and an unsharp mask, which boosts edges "
        "that already exist), measured on the frames where base and source are the same.\nIn the base's format "
        "nothing changes: the base is still copied losslessly.",
    "Igualar base:":
        "Match base:",
    "Base parecida com a fonte":
        "Base similar to the source",
    "Som da fonte:":
        "Source sound:",
    "Som da fonte para sincronizar":
        "Source sound used to sync",
    "Som da base:":
        "Base sound:",
    "Som da base para comparar":
        "Base sound to compare with",
    "Comparar imagem":
        "Compare picture",
    "Comparar a imagem (EternalQuality)":
        "Compare the picture (EternalQuality)",
    "Mede qual cópia tem a melhor imagem num trecho que a fonte e a base têm em comum, com o motor do "
    "EternalQuality.\nMelhor que a base: a fonte fica por cima. Pior ou empatada: ela só completa o que falta "
    "na base.":
        "Measures which copy has the best picture on a stretch the source and the base share, with the "
        "EternalQuality engine.\nBetter than the base: the source goes on top. Worse or tied: it only fills in "
        "what the base lacks.",
    "Relatório…":
        "Report…",
    "Usar relatório...":
        "Use report...",
    "Um relatório que você já fez no EternalQuality (.eternalquality.json ou o .html) comparando a base com "
    "esta fonte.":
        "A report you already made in EternalQuality (.eternalquality.json or .html) comparing the base with "
        "this source.",
    "Adicionar":
        "Add",
    "Arquivos":
        "Files",
    "Marque uma cena para ela entrar no filme. Clique para ver onde ela fica.":
        "Tick a scene to put it in the movie. Click to see where it goes.",
    "Cenas encontradas":
        "Scenes found",
    "Comparar…":
        "Compare…",
    "Comparar as versões (base × fonte)...":
        "Compare the versions (base × source)...",
    "Para uma versão diferente: as duas versões lado a lado, tocando juntas e em imagens nos mesmos pontos, "
    "para escolher qual fica no filme. (Também com duplo clique na cena.)":
        "For a different version: both versions side by side, playing together and as images at the same points, "
        "to choose which stays in the movie. (Also by double-clicking the scene.)",
    "Cenas":
        "Scenes",
    "Faixas do vídeo final":
        "Final video tracks",
    "Faixas do arquivo final (as da base, na mesma ordem). Para mudar a ordem ou acrescentar dublagens, use "
    "o EternalDub depois (ou antes).":
        "Tracks of the final file (the base's, in the same order). To change the order or add dubs, use "
        "EternalDub afterwards (or before).",
    "Faixas":
        "Tracks",
    "⏮ emenda":
        "⏮ splice",
    "Emenda anterior (Ctrl+←)":
        "Previous splice (Ctrl+←)",
    "Quadro anterior (←)":
        "Previous frame (←)",
    "▶ Prévia":
        "▶ Preview",
    "Gerar e tocar a prévia (Espaço)":
        "Generate and play the preview (Space)",
    "Quadro seguinte (→)":
        "Next frame (→)",
    "emenda ⏭":
        "splice ⏭",
    "Emenda seguinte (Ctrl+→)":
        "Next splice (Ctrl+→)",
    "Emendas":
        "Splices",
    "Ver emendas da cena":
        "See the scene's splices",
    "Com uma cena escolhida: as 4 imagens das duas emendas (antes/depois)":
        "With a scene selected: the 4 images of its two splices (before/after)",
    "Linha do tempo":
        "Timeline",
    "Zoom da linha do tempo (do filme inteiro até quadro a quadro)":
        "Timeline zoom (from the whole movie down to single frames)",
    "%s não fica mais por cima da base (dela, só entram as cenas que você escolher).":
        "%s is no longer on top of the base (only the scenes you choose go in from it).",
    "%s vai ficar por cima da base assim que a análise dela terminar.":
        "%s will go on top of the base as soon as its analysis finishes.",
    "%s: não sobrou nenhum pedaço da base para ela cobrir (outra fonte por cima ou cenas já ocupam esses "
    "trechos).":
        "%s: there was no piece of the base left for it to cover (another source on top or scenes already take "
        "those parts).",
    "%s fica por cima da base em %d pedaço(s) (%s): ali a imagem e o som dela substituem os da base, na "
    "prévia e no arquivo final.":
        "%s is on top of the base in %d piece(s) (%s): there its picture and sound replace the base's, in the "
        "preview and in the final file.",
    "   Atenção: a imagem de %s (%s) é menor que a da base (%s). Se ela serve só para as cenas extras, "
    "desligue \"por cima\" na faixa dela.":
        "   Note: the picture of %s (%s) is smaller than the base's (%s). If it is only there for the extra "
        "scenes, turn off \"on top\" on its track.",
    "\n\nNo Prompt de Comando:  winget install Gyan.FFmpeg\nou indique o caminho em Ajuda > Opções.":
        "\n\nIn a Command Prompt:  winget install Gyan.FFmpeg\nor set the path in Help > Options.",
    "AVISO: ":
        "WARNING: ",
    "Espere a tarefa atual terminar (ou cancele).":
        "Wait for the current task to finish (or cancel it).",
    "Erro inesperado. Veja o Registro.":
        "Unexpected error. See the Log.",
    "Imagem de %s: %s.":
        "Picture of %s: %s.",
    "O projeto tem mudanças não salvas. Salvar agora?":
        "The project has unsaved changes. Save now?",
    "Abrir projeto":
        "Open project",
    "Projetos do EternalFanEdit (*.efe)":
        "EternalFanEdit projects (*.efe)",
    "Não consegui abrir o projeto:\n%s":
        "Could not open the project:\n%s",
    "Estes arquivos do projeto não foram encontrados:\n\n":
        "These project files were not found:\n\n",
    "Projeto consertado: tirei %s de trechos repetidos (fonte por cima + versão diferente, um erro da versão "
    "1.4).":
        "Project repaired: removed %s of repeated parts (source on top + different version, a bug in version "
        "1.4).",
    "Projeto do EternalFanEdit (*.efe)":
        "EternalFanEdit project (*.efe)",
    "Não consegui salvar:\n%s":
        "Could not save:\n%s",
    "Projeto salvo: %s":
        "Project saved: %s",
    "Arquivo base (o de melhor qualidade, ex.: BDRemux)":
        "Base file (the best quality, e.g. BDRemux)",
    "Vídeos (*.mkv *.mp4 *.webm *.m2ts *.ts *.mov);;Todos (*)":
        "Videos (*.mkv *.mp4 *.webm *.m2ts *.ts *.mov);;All (*)",
    "Trocar a base apaga a linha do tempo atual (as cenas inseridas). Continuar?":
        "Changing the base clears the current timeline (the inserted scenes). Continue?",
    "Lendo %s...":
        "Reading %s...",
    "O arquivo não tem vídeo.":
        "The file has no video.",
    " Escolha outro arquivo.":
        " Choose another file.",
    "Base: %s — %s, %d quadros (%s)":
        "Base: %s — %s, %d frames (%s)",
    "Abrindo a base":
        "Opening the base",
    "Escolha a base primeiro (o BDRemux).":
        "Choose the base first (the BDRemux).",
    "Adicionar fontes (um ou mais arquivos com as cenas extras)":
        "Add sources (one or more files with the extra scenes)",
    "Vídeos (*.mkv *.mp4 *.webm *.avi *.vob *.ts *.m2ts *.mpg *.mov *.wmv);;Todos (*)":
        "Videos (*.mkv *.mp4 *.webm *.avi *.vob *.ts *.m2ts *.mpg *.mov *.wmv);;All (*)",
    "%s é a base: não entra como fonte.":
        "%s is the base: it cannot be a source.",
    "%s já está nas fontes.":
        "%s is already in the sources.",
    "%s precisa ter vídeo.":
        "%s must have video.",
    "Fonte: %s — %s (depois da análise, a comparação da imagem decide: melhor que a base, ela fica por cima; "
    "pior, só completa o que falta. O menu da faixa dela muda isso)":
        "Source: %s — %s (after the analysis, the picture comparison decides: better than the base, it goes on "
        "top; worse, it only fills in what is missing. Its track's menu changes this)",
    "Esta fonte tem %d cena(s) na linha do tempo; elas saem também. Continuar?":
        "This source has %d scene(s) on the timeline; they will be removed too. Continue?",
    "Escolha a base e adicione pelo menos uma fonte.":
        "Choose the base and add at least one source.",
    "Os arquivos das fontes não foram encontrados.":
        "The source files were not found.",
    "Na fila":
        "In queue",
    "--- Fonte %d/%d: %s":
        "--- Source %d/%d: %s",
    "Começando":
        "Starting",
    "Comparando a imagem (EternalQuality)":
        "Comparing the picture (EternalQuality)",
    "%s: %d cena(s) encontrada(s).":
        "%s: %d scene(s) found.",
    "   Qualidade da imagem: %s":
        "   Picture quality: %s",
    "Analisando %d fonte(s)":
        "Analyzing %d source(s)",
    "Qualidade: usando o relatório %s":
        "Quality: using the report %s",
    "o EternalQuality não foi encontrado na pasta EternalTools: a fonte fica por cima da base, como antes. "
    "Escolha a pasta dele em Opções para o EternalFanEdit saber qual cópia tem a melhor imagem.":
        "EternalQuality was not found in the EternalTools folder: the source goes on top of the base, as before. "
        "Choose its folder in Options so EternalFanEdit knows which copy has the best picture.",
    "o EternalQuality falhou (%s: %s)":
        "EternalQuality failed (%s: %s)",
    "   Papel: %s %s.":
        "   Role: %s %s.",
    "Ordem das fontes pela qualidade da imagem (a primeira tem prioridade por cima): ":
        "Source order by picture quality (the first has priority on top): ",
    "Parte a mais %d":
        "Extra part %d",
    "Cena extra %d":
        "Extra scene %d",
    "%s completou a base com %d parte(s) que só ela tem (%s no total): %s":
        "%s completed the base with %d part(s) only it has (%s in total): %s",
    "Analise a fonte primeiro (F5): a comparação da imagem usa um trecho que ela tem em comum com a base.":
        "Analyze the source first (F5): the picture comparison uses a stretch it shares with the base.",
    "Relatório do EternalQuality que compara a base com %s":
        "EternalQuality report comparing the base with %s",
    "Relatórios do EternalQuality (*.eternalquality.json *.json *.html);;Todos (*)":
        "EternalQuality reports (*.eternalquality.json *.json *.html);;All (*)",
    "Não achei o EternalQuality na pasta EternalTools. Escolha a pasta dele em Opções (ou use um relatório "
    "que ele já fez).":
        "EternalQuality was not found in the EternalTools folder. Choose its folder in Options (or use a report "
        "it already made).",
    "Comparando a imagem de %s com a base (EternalQuality)":
        "Comparing the picture of %s with the base (EternalQuality)",
    "Escolha a base e adicione uma fonte primeiro.":
        "Choose the base and add a source first.",
    "Nenhuma fonte \"por cima\" no filme ainda: analise uma fonte (F5) e deixe \"por cima\" ligado.":
        "No \"on top\" source in the movie yet: analyze a source (F5) and leave \"on top\" on.",
    "%s: as cenas voltaram ao que a análise pôs.":
        "%s: the scenes went back to what the analysis set.",
    "%s: %d lugar(es) mudado(s) (cenas reordenadas/esticadas). O tempo do filme continua o mesmo.%s":
        "%s: %d slot(s) changed (scenes reordered/stretched). The movie's time stays the same.%s",
    " Ainda há %d lugar(es) repetindo a imagem de um lugar logo antes.":
        " There are still %d slot(s) repeating the picture of a slot just before.",
    "O pedaço voltou ao que a análise tinha posto ali.":
        "The piece went back to what the analysis had put there.",
    "Não dá para tirar a base inteira.":
        "The whole base cannot be removed.",
    "Trecho marcado: %d quadros (Ctrl+X corta do filme)":
        "Marked part: %d frames (Ctrl+X cuts it out of the movie)",
    "Marque o começo (I) e o fim (O) do trecho na linha do tempo.":
        "Mark the start (I) and end (O) of the part on the timeline.",
    "Cortado do filme: %s (%d quadros).":
        "Cut out of the movie: %s (%d frames).",
    "Escolha a base primeiro.":
        "Choose the base first.",
    "Espere a tarefa atual terminar.":
        "Wait for the current task to finish.",
    "Sobre o %s":
        "About %s",
    "<h3>%s %s</h3><p>A versão definitiva de um filme: um BDRemux recebe as cenas que só existem em outras "
    "versões, com a imagem da base intacta (sem recodificar) e cada cena no enquadramento certo.</p><p>Da "
    "família EternalDub, EternalCut e EternalRemux. Só usa o FFmpeg.</p><p>Licença %s · <a "
    "href='%s'>%s</a></p>":
        "<h3>%s %s</h3><p>The definitive version of a movie: a BDRemux receives the scenes that only exist in "
        "other versions, with the base picture untouched (no re-encoding) and each scene in the right "
        "framing.</p><p>From the family of EternalDub, EternalCut and EternalRemux. Uses only FFmpeg.</p><p>%s "
        "license · <a href='%s'>%s</a></p>",
    "fonte":
        "source",
    "Prévia de %s a %s (imagem pequena, o mesmo enquadramento e o mesmo som do arquivo final)...":
        "Preview from %s to %s (small picture, same framing and same sound as the final file)...",
    "Preparando a prévia":
        "Preparing the preview",
    "Duração do filme":
        "Movie duration",
    "%s · %d q · base %s · cenas %d (+%s)":
        "%s · %d f · base %s · scenes %d (+%s)",
    " · por cima %s":
        " · on top %s",
    " · emendas %d":
        " · splices %d",
    " · cap. %d":
        " · ch. %d",
    "%s · %d quadros · %s":
        "%s · %d frames · %s",
    "arquivo não encontrado":
        "file not found",
    "Analisada em %s · velocidade ×%s · enquadramento: %s":
        "Analyzed at %s · speed ×%s · framing: %s",
    "Imagem: ":
        "Picture: ",
    "%d de trás para frente":
        "%d reversed",
    "%d com a cena reenquadrada pela edição":
        "%d with the scene reframed by the edit",
    "Sincronizada pela IMAGEM%s: %d trecho(s)%s, %d%% da base. Nos pedaços \"por cima\" só a imagem dela "
    "entra; o som é sempre o da base.":
        "Synced by PICTURE%s: %d stretch(es)%s, %d%% of the base. In \"on top\" pieces only its picture goes in; "
        "the sound is always the base's.",
    " (o som era outro)":
        " (the sound was different)",
    "Som da fonte corrigido em %+d ms.":
        "Source sound corrected by %+d ms.",
    "Proporção: ":
        "Aspect ratio: ",
    "Imagem: —":
        "Picture: —",
    "Qualidade da imagem: ainda não comparada com a base.":
        "Picture quality: not compared with the base yet.",
    " (EternalQuality não encontrado: veja Opções.)":
        " (EternalQuality not found: see Options.)",
    "A fonte":
        "The source",
    " (Você desligou \"por cima\": vale a sua escolha.)":
        " (You turned \"on top\" off: your choice stands.)",
    " (Você ligou \"por cima\": vale a sua escolha.)":
        " (You turned \"on top\" on: your choice stands.)",
    "★ Melhor":
        "★ Better",
    "Pior":
        "Worse",
    "Igual":
        "Same",
    " · por cima":
        " · on top",
    " · completa":
        " · fills in",
    "Contra: ":
        "Against: ",
    "Automático (o mesmo idioma)":
        "Automatic (same language)",
    "Base parecida com %s: %s (vale para o vídeo final no formato dela; medido ao gerar).":
        "Base similar to %s: %s (applies to a final video in its format; measured when generating).",
    "A troca suave precisa da análise da 1.8: analise %s de novo (F5).":
        "The smooth switch requires the 1.8 analysis: analyze %s again (F5).",
    "Troca na mesma cena: %s (%d troca(s) de qualidade no meio de uma cena).":
        "Switch within a scene: %s (%d quality switch(es) in the middle of a scene).",
    "%s vai ser sincronizada pela %s: analise de novo (F5).":
        "%s will be synced by %s: analyze it again (F5).",
    "imagem":
        "picture",
    "som":
        "sound",
    "A faixa de sincronia de %s mudou: analise de novo (F5).":
        "The sync track of %s changed: analyze it again (F5).",
    "Imagem melhor que a base (por cima)":
        "Better picture than the base (on top)",
    "Imagem pior: só completa a base":
        "Worse picture: only fills in the base",
    "Imagem igual: só completa a base":
        "Same picture: only fills in the base",
    "Imagem ainda não comparada":
        "Picture not compared yet",
    "não analisada (F5)":
        "not analyzed (F5)",
    "nenhuma diferença":
        "no difference",
    "\nEntra %s da base, emendada pelo atraso medido no som (no quadro exato).":
        "\nEnters %s of the base, spliced by the offset measured in the sound (at the exact frame).",
    "antes do primeiro quadro":
        "before the first frame",
    "depois do último quadro":
        "after the last frame",
    "\nBordas %s":
        "\nBoundaries %s",
    "conferidas na imagem (quadro exato)":
        "checked on the picture (exact frame)",
    "medidas pelo som (confira as emendas)":
        "measured by the sound (check the splices)",
    "Espere a análise desta fonte terminar.":
        "Wait for this source's analysis to finish.",
    "Espere a análise desta fonte terminar: o começo e o fim da cena ainda estão sendo conferidos na imagem.":
        "Wait for this source's analysis to finish: the scene's start and end are still being checked on the "
        "picture.",
    "Versão alternativa %d":
        "Alternate version %d",
    "Cena inserida: %s":
        "Scene inserted: %s",
    "   Duração do filme: %s%s":
        "   Movie duration: %s%s",
    " · padrão":
        " · default",
    " · forçada":
        " · forced",
    "O arquivo final precisa de pelo menos uma faixa de áudio.":
        "The final file needs at least one audio track.",
    "Há uma tarefa rodando. Cancelar e sair?":
        "A task is running. Cancel and quit?",
    "(FFmpeg não encontrado: normal neste teste)":
        "(FFmpeg not found: normal in this test)",
    "recursos ok":
        "resources ok",
    "Os arquivos do EternalFanEdit não combinam:\n\n%s\n\nExtraia o EternalFanEdit numa pasta nova e vazia.":
        "The EternalFanEdit files do not match:\n\n%s\n\nExtract EternalFanEdit to a new, empty folder.",
    "Ocorreu um erro inesperado.":
        "An unexpected error occurred.",
    "Copie o texto dos detalhes e relate o problema em:\n%s/issues":
        "Copy the details text and report the problem at:\n%s/issues",
    "%dx%d na tela (proporção %.2f:1), posição %+d, %+d":
        "%dx%d on screen (aspect ratio %.2f:1), position %+d, %+d",
    "Áudio %d":
        "Audio %d",
    "Fonte %d · %s":
        "Source %d · %s",
    "▲ por cima":
        "▲ on top",
    "por cima":
        "on top",
    "analisando":
        "analyzing",
    "cena":
        "scene",
    "Não analisada · F5":
        "Not analyzed · F5",
    "Analisando":
        "Analyzing",
    "silêncio":
        "silence",
    "♪ onda: F5":
        "♪ waveform: F5",
    "Tirar do filme":
        "Remove from the movie",
    "Pôr no filme":
        "Put in the movie",
    "Ir para a cena":
        "Go to the scene",
    "Por cima da base":
        "On top of the base",
    "Reordenar cenas...":
        "Reorder scenes...",
    "Voltar ao da análise":
        "Return to the analysis",
    "Remover \"%s\"":
        "Remove \"%s\"",
    "\nDuplo clique: põe/tira a cena do filme.":
        "\nDouble-click: puts the scene in/takes it out of the movie.",
    "Por cima (ligado por padrão): onde esta fonte casa com a base, a imagem (e o som) dela substitui a da "
    "base, na prévia e no arquivo final. A Fonte 1 tem prioridade sobre a 2, e assim por diante.\nClique para "
    "desligar: aí, desta fonte, só entram as cenas que você escolher.":
        "On top (on by default): where this source matches the base, its picture (and sound) replaces the "
        "base's, in the preview and in the final file. Source 1 has priority over 2, and so on.\nClick to turn "
        "off: then only the scenes you choose go in from this source.",
    "tela preta":
        "black screen",
    "outra coisa":
        "something else",
    "Os lugares mudaram enquanto a janela estava aberta: abra \"Reordenar cenas\" de novo.":
        "The slots changed while the window was open: open \"Reorder scenes\" again.",
    "%s (reordenada)":
        "%s (reordered)",
    "Não achei o EternalQuality (a pasta EternalQuality-1.0 dentro da pasta EternalTools). Escolha a pasta "
    "dele em Opções.":
        "EternalQuality was not found (the EternalQuality-1.0 folder inside the EternalTools folder). Choose its "
        "folder in Options.",
    "O EternalQuality precisa do Pillow, que não está instalado neste Python. Rode o "
    "Iniciar_EternalFanEdit.bat (ele instala) ou: pip install Pillow":
        "EternalQuality needs Pillow, which is not installed in this Python. Run Iniciar_EternalFanEdit.bat (it "
        "installs it) or: pip install Pillow",
    "Não consegui carregar o EternalQuality de %s: %s":
        "Could not load EternalQuality from %s: %s",
    "a fonte":
        "the source",
    "%s tem a imagem MELHOR que a base (nota %s × %s)":
        "%s has a BETTER picture than the base (score %s × %s)",
    "%s tem a imagem PIOR que a base (nota %s × %s)":
        "%s has a WORSE picture than the base (score %s × %s)",
    "%s e a base estão empatadas na imagem (nota %s × %s)":
        "%s and the base are tied on picture (score %s × %s)",
    "fica por cima da base onde casa (a imagem dela substitui a da base) e as partes que só ela tem podem "
    "entrar também":
        "goes on top of the base where it matches (its picture replaces the base's), and the parts only it has "
        "can go in too",
    "não cobre a base: só completa o que falta nela (as partes a mais que só ela tem)":
        "does not cover the base: only fills in what it lacks (the extra parts only the source has)",
    "A fonte não tem um trecho casado com a base longo o bastante (%d s) para comparar a imagem.":
        "The source has no stretch matching the base long enough (%d s) to compare the picture.",
    "Comparando a imagem com o EternalQuality %s (base %s → %s, fonte %s → %s)...":
        "Comparing the picture with EternalQuality %s (base %s → %s, source %s → %s)...",
    "O EternalQuality não conseguiu dar nota para as duas cópias.":
        "EternalQuality could not score both copies.",
    "Este HTML não é um relatório do EternalQuality (não tem os dados dentro).":
        "This HTML is not an EternalQuality report (it has no data inside).",
    "Não consegui ler o relatório do EternalQuality: %s":
        "Could not read the EternalQuality report: %s",
    "Este arquivo não é um relatório do EternalQuality.":
        "This file is not an EternalQuality report.",
    "esta fonte":
        "this source",
    "Este relatório do EternalQuality não tem %s (ele compara: %s).":
        "This EternalQuality report does not include %s (it compares: %s).",
    " nem ":
        " nor ",
    "as duas":
        "both",
    "O relatório não traz as notas das cópias.":
        "The report does not carry the copies' scores.",
    "relatório do %s":
        "report by %s",
    "(%s = base, %s = fonte)":
        "(%s = base, %s = source)",
    "%d quadros: %d copiados sem perda da base (%.3f%%), %d da base recodificados nas emendas, %d das cenas "
    "inseridas.":
        "%d frames: %d copied losslessly from the base (%.3f%%), %d from the base re-encoded at the splices, %d "
        "from the inserted scenes.",
    "Cenas e pontes: MPEG-2 com quantizador %d (o mais perto de sem perda que o MPEG-2 chega, ~50 dB; o "
    "MPEG-2 não tem modo lossless)%s. Tudo o que vem da base é copiado sem perda.":
        "Scenes and bridges: MPEG-2 with quantizer %d (the closest to lossless MPEG-2 gets, ~50 dB; MPEG-2 has "
        "no lossless mode)%s. Everything from the base is copied losslessly.",
    ", entrelaçado como a base":
        ", interlaced like the base",
    "Cenas e pontes: MPEG-2 com quantizador 2 (base de mais de 5 GB).":
        "Scenes and bridges: MPEG-2 with quantizer 2 (base over 5 GB).",
    "Cenas e pontes: SEM PERDA (%s lossless: cada quadro recodificado sai idêntico ao calculado; o vídeo "
    "fica maior).":
        "Scenes and bridges: LOSSLESS (%s lossless: every re-encoded frame is identical to the computed one; the "
        "video gets larger).",
    "Cenas e pontes: perda mínima (H.264 com quantizador %d no perfil da base: 1 ou 2 níveis em 255, "
    "invisível). O lossless do H.264 (High 4:4:4) faria os players errarem a cor dos quadros copiados da "
    "base depois de cada cena.":
        "Scenes and bridges: minimal loss (H.264 with quantizer %d in the base's profile: 1 or 2 levels out of "
        "255, invisible). H.264 lossless (High 4:4:4) would make players get the colors wrong on the copied base "
        "frames after each scene.",
    "Cenas e pontes: quase sem perda (%s CRF 4).":
        "Scenes and bridges: near lossless (%s CRF 4).",
    "Cenas e pontes: quase sem perda (CRF 4, no perfil e no nível da base, com o limite de taxa do Blu-ray).":
        "Scenes and bridges: near lossless (CRF 4, in the base's profile and level, with the Blu-ray rate limit).",
    "Cenas e pontes: %s CRF %d (base de mais de 5 GB).":
        "Scenes and bridges: %s CRF %d (base over 5 GB).",
    "Cenas e pontes: CRF %s (base de mais de 5 GB).":
        "Scenes and bridges: CRF %s (base over 5 GB).",
    "O vídeo da base é %s. O EternalFanEdit só consegue emendar bases H.264 (AVC) e HEVC (H.265), os "
    "formatos de quase todos os Blu-ray e UHD, AV1 e VP9 (vídeos do YouTube, WebM) e MPEG-2 (TV, DVD).":
        "The base's video is %s. EternalFanEdit can only splice H.264 (AVC) and HEVC (H.265) bases, the formats "
        "of nearly all Blu-rays and UHDs, AV1 and VP9 (YouTube videos, WebM) and MPEG-2 (TV, DVD).",
    "Não consegui preparar o pré-teste (codificador %s)":
        "Could not prepare the pre-test (%s encoder)",
    "Falhou o pré-teste da emenda":
        "The splice pre-test failed",
    "A base não tem um quadro-chave que sirva entre %s e %s: esse trecho foi recodificado inteiro.":
        "The base has no usable keyframe between %s and %s: that stretch was re-encoded entirely.",
    "fechado":
        "closed",
    "aberto":
        "open",
    "Falhou a cópia sem perda da base":
        "The lossless copy of the base failed",
    "O FFmpeg não conseguiu decodificar %s para conferir os quadros:\n%s":
        "FFmpeg could not decode %s to verify the frames:\n%s",
    "A fonte da cena \"%s\" não está no projeto.":
        "The source of scene \"%s\" is not in the project.",
    "O arquivo da fonte não existe mais:\n%s":
        "The source file no longer exists:\n%s",
    "(por baixo)":
        "(underneath)",
    "A peça %d do bloco saiu com %s quadros em vez de %d:\n%s":
        "Piece %d of the block came out with %s frames instead of %d:\n%s",
    "Falhou a gravação do bloco (codificador %s):\n%s":
        "Writing the block failed (%s encoder):\n%s",
    "Cenas e pontes recodificadas: só %d de %d quadros puderam ser comparados com os calculados":
        "Re-encoded scenes and bridges: only %d of %d frames could be compared with the computed ones",
    "Cenas e pontes recodificadas sem perda: %d de %d quadros idênticos aos calculados":
        "Scenes and bridges re-encoded losslessly: %d of %d frames identical to the computed ones",
    "todos idênticos aos calculados":
        "all identical to the computed ones",
    "diferença máxima de %d em %d, pior quadro com %s dB; %d de %d idênticos":
        "maximum difference of %d in %d, worst frame at %s dB; %d of %d identical",
    "Cenas e pontes recodificadas com perda mínima (quantizador 1): %d quadros conferidos, %s":
        "Scenes and bridges re-encoded with minimal loss (quantizer 1): %d frames verified, %s",
    "Falhou a gravação do áudio (%s):\n%s":
        "Writing the audio failed (%s):\n%s",
    "Cena estendida":
        "Extended scene",
    "Capítulo %d":
        "Chapter %d",
    "Não consegui copiar a capa %s":
        "Could not copy the cover %s",
    "AVISO: a capa %s fica de fora (%s).":
        "WARNING: the cover %s is left out (%s).",
    "Analise a fonte antes de usar o formato dela no vídeo final.":
        "Analyze the source before using its format for the final video.",
    "Para o vídeo final ficar no formato de \"%s\", a linha do tempo só pode ter pedaços da base e dessa "
    "fonte, mas tem cenas de: %s.\nEscolha o formato da base ou tire essas cenas.":
        "For the final video to use the format of \"%s\", the timeline can only have pieces of the base and of "
        "that source, but it has scenes from: %s.\nChoose the base's format or remove those scenes.",
    "O vídeo de \"%s\" (%s) não pode ser copiado sem recodificar; escolha o formato da base.":
        "The video of \"%s\" (%s) cannot be copied without re-encoding; choose the base's format.",
    "sem vídeo":
        "no video",
    "AVISO: a fonte roda %.2f%% %s que a base; os pedaços dela são copiados na velocidade dela mesma (sem "
    "recodificar), então a duração final muda um pouco.":
        "WARNING: the source runs %.2f%% %s than the base; its pieces are copied at its own speed (without "
        "re-encoding), so the final duration changes slightly.",
    "mais devagar":
        "slower",
    "mais rápido":
        "faster",
    "O som de \"%s\" está %+d ms fora da imagem dele (medido pela análise): no vídeo final ele entra junto da "
    "imagem.":
        "The sound of \"%s\" is %+d ms off its picture (measured by the analysis): in the final video it goes in "
        "together with the picture.",
    "A imagem da base cobre o quadro de \"%s\" com um zoom de %s%% (faltava um pouquinho numa borda).":
        "The base picture covers the frame of \"%s\" with a %s%% zoom (a little was missing at one edge).",
    "AVISO: no formato da fonte, as legendas que saem são as da fonte (as da base ficam de fora).":
        "WARNING: in the source's format, the subtitles written are the source's (the base's are left out).",
    "Base original":
        "Original base",
    "Vídeo final no formato de \"%s\": %s (os pedaços dela são copiados sem recodificar; os da base são "
    "recodificados e enquadrados nesse formato).":
        "Final video in the format of \"%s\": %s (its pieces are copied without re-encoding; the base's are "
        "re-encoded and framed into that format).",
    "Igualando a base à fonte: medindo cores e nitidez em %d quadros iguais...":
        "Matching the base to the source: measuring colors and sharpness on %d identical frames...",
    "AVISO: não deu para igualar a base à fonte (%s); a base fica como está.":
        "WARNING: could not match the base to the source (%s); the base stays as it is.",
    "Base igualada à fonte: %s.":
        "Base matched to the source: %s.",
    "Base e fonte já parecidas: a base fica como está.":
        "Base and source already similar: the base stays as it is.",
    "Pedaço inesperado na linha do tempo: %s":
        "Unexpected piece on the timeline: %s",
    "Vídeo final no formato de \"%s\": %s. %s de imagem copiados dela sem recodificar; %s recodificados (a "
    "base onde a fonte não tem a cena e os pedaços que a edição acelerou). O som é o da base, inteiro.":
        "Final video in the format of \"%s\": %s. %s of picture copied from it without re-encoding; %s re-encoded "
        "(the base where the source lacks the scene and the pieces the edit sped up). The sound is the base's, "
        "whole.",
    "Escolha o arquivo base primeiro.":
        "Choose the base file first.",
    "O arquivo de saída não pode ser o próprio arquivo base.":
        "The output file cannot be the base file itself.",
    "AVISO: pouco espaço livre em %s (%.1f GB livres; o EternalFanEdit pode precisar de uns %.1f GB durante "
    "a geração: a cópia das partes da base + o arquivo final).":
        "WARNING: little free space on %s (%.1f GB free; EternalFanEdit may need about %.1f GB while generating: "
        "the copy of the base parts + the final file).",
    "Planejando as emendas (lendo os quadros-chave da base perto de cada emenda)...":
        "Planning the splices (reading the base keyframes near each splice)...",
    "   a base volta em %s (quadro-chave %s, %d quadro(s) de ponte recodificados)":
        "   the base resumes at %s (keyframe %s, %d bridge frame(s) re-encoded)",
    "AVISO: a legenda %s (%s) não pode ser reposicionada e fica de fora.":
        "WARNING: the subtitle %s (%s) cannot be re-timed and is left out.",
    "Lendo o áudio e as legendas da base (uma passada pelo arquivo)...":
        "Reading the base's audio and subtitles (one pass through the file)...",
    "Lendo as legendas da base...":
        "Reading the base's subtitles...",
    "Não consegui ler o áudio/legendas da base":
        "Could not read the base's audio/subtitles",
    "Parte %d/%d: copiando a base sem perda (%s → %s)...":
        "Part %d/%d: copying the base losslessly (%s → %s)...",
    "cena \"%s\"":
        "scene \"%s\"",
    "%d quadro(s) da base":
        "%d base frame(s)",
    "Parte %d/%d: recodificando %s (%s)...":
        "Part %d/%d: re-encoding %s (%s)...",
    "A parte %d saiu com %d quadros em vez de %d.":
        "Part %d came out with %d frames instead of %d.",
    "   ATENÇÃO na parte %d: %s.":
        "   WARNING in part %d: %s.",
    "Montando o áudio %d/%d: %s...":
        "Building audio %d/%d: %s...",
    "%s: %d entradas reposicionadas.":
        "%s: %d entries re-timed.",
    "Juntando vídeo, áudio, legendas e capítulos no arquivo final...":
        "Joining video, audio, subtitles and chapters into the final file...",
    "Falhou a junção final":
        "The final join failed",
    "Conferindo o arquivo gerado (cada emenda, quadro a quadro)...":
        "Verifying the generated file (every splice, frame by frame)...",
    "A conferência encontrou problemas:\n":
        "Verification found problems:\n",
    "A conferência encontrou problemas:\n  ":
        "Verification found problems:\n  ",
    "Quadros de vídeo: %d (esperado %d)":
        "Video frames: %d (expected %d)",
    "Emenda: base %s → %s (%d quadros) %s":
        "Splice: base %s → %s (%d frames) %s",
    "idênticos à base":
        "identical to the base",
    "DIFERENTES da base":
        "DIFFERENT from the base",
    "Áudio %s: %s (esperado %s)":
        "Audio %s: %s (expected %s)",
    "Áudio %s: amostras da base idênticas (bit a bit)":
        "Audio %s: base samples identical (bit for bit)",
    "Áudio %s: o mesmo som da base, no mesmo lugar e volume (semelhança %.4f; codec com perdas decodificado "
    "do começo)":
        "Audio %s: the same sound as the base, in the same place and volume (similarity %.4f; lossy codec "
        "decoded from the start)",
    "Áudio %s: som DIFERENTE da base (semelhança %.4f)":
        "Audio %s: sound DIFFERENT from the base (similarity %.4f)",
    "Áudio %s: amostras da base DIFERENTES da base (%.0f dB)":
        "Audio %s: base samples DIFFERENT from the base (%.0f dB)",
    "Medindo a imagem do vídeo pronto (bordas pretas)...":
        "Measuring the finished video's picture (black borders)...",
    "AVISO: %s. Fica %s.":
        "WARNING: %s. Result: %s.",
    ": NÃO (":
        ": NO (",
    " não dá (":
        " not possible (",
    "só sem as bordas":
        "only without the borders",
    "como está":
        "as it is",
    "Imagem do vídeo final: %s.":
        "Final video picture: %s.",
    "Gravando o vídeo inteiro de novo com a moldura (%s; %dx%d)...":
        "Writing the whole video again with the new border (%s; %dx%d)...",
    "sem perda":
        "lossless",
    "quase sem perda":
        "near lossless",
    "Falhou a gravação com a moldura":
        "Writing with the new border failed",
    "Conferindo a moldura quadro a quadro...":
        "Verifying the border frame by frame...",
    "Moldura: %d quadros em vez de %d":
        "Border: %d frames instead of %d",
    "Moldura: só %d de %d quadros puderam ser comparados":
        "Border: only %d of %d frames could be compared",
    "Moldura: %d de %d quadros idênticos aos do vídeo pronto, cortados":
        "Border: %d of %d frames identical to the finished video's, cropped",
    "Moldura: %d quadros conferidos com os do vídeo pronto, cortados (%s: pior quadro %s dB)":
        "Border: %d frames verified against the finished video's, cropped (%s: worst frame %s dB)",
    "Preparando a versão %s (%s → %s)...":
        "Preparing the %s version (%s → %s)...",
    "da base":
        "base",
    "da fonte":
        "source",
    "Trecho curto demais para a prévia.":
        "Part too short for the preview.",
    "Falhou a prévia (imagem)":
        "The preview failed (picture)",
    "Falhou a prévia (imagem):\n%s":
        "The preview failed (picture):\n%s",
    "(prévia sem som: %s)":
        "(preview without sound: %s)",
    "Falhou a prévia":
        "The preview failed",
    "mesma velocidade":
        "same speed",
    "fonte 4,27% mais rápida (PAL 25 fps × 23,976)":
        "source 4.27% faster (PAL 25 fps × 23.976)",
    "fonte 4,10% mais lenta (23,976 × 25 fps)":
        "source 4.10% slower (23.976 × 25 fps)",
    "fonte 4,17% mais rápida (PAL 25 fps × 24)":
        "source 4.17% faster (PAL 25 fps × 24)",
    "fonte 4,00% mais lenta (24 × 25 fps)":
        "source 4.00% slower (24 × 25 fps)",
    "fonte 0,10% mais rápida (24 × 23,976)":
        "source 0.10% faster (24 × 23.976)",
    "fonte 0,10% mais lenta (23,976 × 24)":
        "source 0.10% slower (23.976 × 24)",
    "Não consegui ler o áudio de %s:\n%s":
        "Could not read the audio of %s:\n%s",
    "Áudio curto demais para analisar.":
        "Audio too short to analyze.",
    "   velocidade x%.5f (%s): semelhança %.2f":
        "   speed x%.5f (%s): similarity %.2f",
    "Medindo o enquadramento (área útil, proporção, barras e bordas)...":
        "Measuring the framing (useful area, aspect ratio, bars and edges)...",
    "Medindo o enquadramento":
        "Measuring the framing",
    "(não deu para medir a proporção pelos quadros: %s; vai pelas barras pretas)":
        "(could not measure the aspect ratio from the frames: %s; using the black bars)",
    "Enquadramento: %s (%s)":
        "Framing: %s (%s)",
    "ajustado pelos quadros da base":
        "adjusted by the base frames",
    "pela proporção real da fonte":
        "by the source's real aspect ratio",
    "pelas barras pretas":
        "by the black bars",
    "   A imagem da fonte é %s%% mais %s que a da base: com \"Imagem igual à da base\" (o padrão), ela entra "
    "igualada à da base, sem pulo nas emendas.":
        "   The source picture is %s%% %s than the base's: with \"Picture same as the base's\" (the default), it "
        "goes in matched to the base, with no jump at the splices.",
    "larga":
        "wider",
    "estreita":
        "narrower",
    "   Não deu para comparar a imagem da fonte com a da base (%s): ficou a proporção da própria fonte. "
    "Confira nas emendas; se a imagem pular, ajuste à mão no inspetor.":
        "   Could not compare the source picture with the base's (%s): kept the source's own aspect ratio. Check "
        "the splices; if the picture jumps, adjust it by hand in the inspector.",
    "poucos quadros com imagem nos trechos casados":
        "few frames with picture in the matched stretches",
    "as imagens não ficaram parecidas o bastante":
        "the pictures were not similar enough",
    "Verificando o entrelaçamento da fonte...":
        "Checking the source's interlacing...",
    "Imagem da fonte: %s":
        "Source picture: %s",
    "progressiva":
        "progressive",
    "telecine (vai passar por IVTC)":
        "telecine (will go through IVTC)",
    "entrelaçada (vai ser desentrelaçada)":
        "interlaced (will be deinterlaced)",
    "A fonte não tem vídeo: %s":
        "The source has no video: %s",
    "Sem áudio na %s: sincronizando pela imagem.":
        "No audio in the %s: syncing by picture.",
    "Base: comparando a faixa %s":
        "Base: comparing track %s",
    "Fonte: comparando a faixa %s":
        "Source: comparing track %s",
    "Lendo o som da base (só na primeira vez; depois fica guardado)...":
        "Reading the base's sound (only the first time; it is stored afterwards)...",
    "Lendo o som da base":
        "Reading the base's sound",
    "(não deu para ler todas as faixas de uma vez: %s; lendo só a da análise)":
        "(could not read all tracks at once: %s; reading only the one for the analysis)",
    "Lendo o som da fonte...":
        "Reading the source's sound...",
    "Lendo o som da fonte":
        "Reading the source's sound",
    "Medindo a velocidade da fonte...":
        "Measuring the source's speed...",
    "Medindo a velocidade da fonte":
        "Measuring the source's speed",
    "Velocidade ×%.4f":
        "Speed ×%.4f",
    "Velocidade: x%.5f (%s)":
        "Speed: x%.5f (%s)",
    "ATENÇÃO: a fonte quase não se parece com a base pelo som (semelhança %.2f). Confira se é o mesmo filme "
    "e se a faixa de áudio escolhida é a certa.":
        "WARNING: the source's sound hardly resembles the base's (similarity %.2f). Check that it is the same "
        "movie and that the chosen audio track is the right one.",
    "Procurando cada pedaço da fonte no filme inteiro da base...":
        "Searching for each piece of the source in the whole base movie...",
    "Encaixando a fonte na base":
        "Fitting the source to the base",
    "%d de %d janelas casaram (%d trechos com o mesmo atraso).":
        "%d of %d windows matched (%d stretches with the same offset).",
    "O som da fonte é diferente do da base: sincronizando pela imagem.":
        "The source's sound is different from the base's: syncing by picture.",
    "%d cena(s) achada(s); conferindo na imagem":
        "%d scene(s) found; checking on the picture",
    "Acertando o começo e o fim de %d cena(s) no quadro exato...":
        "Setting the start and end of %d scene(s) to the exact frame...",
    "Acertando a cena %d de %d no quadro exato":
        "Setting scene %d of %d to the exact frame",
    "   (não deu para conferir pela imagem a cena %s: %s)":
        "   (could not check scene %s on the picture: %s)",
    "   cena %s com outro enquadramento: %s":
        "   scene %s with a different framing: %s",
    "   (não deu para medir a proporção da cena %s: %s)":
        "   (could not measure the aspect ratio of scene %s: %s)",
    "Conferindo a sincronia som × imagem da fonte":
        "Checking the source's sound × picture sync",
    "O som da fonte está %d ms %s em relação à imagem dela: as cenas inseridas vão ser corrigidas.":
        "The source's sound is %d ms %s relative to its picture: the inserted scenes will be corrected.",
    "Som e imagem da fonte estão em sincronia (medido pela imagem em %d trechos).":
        "The source's sound and picture are in sync (measured on the picture at %d points).",
    "(não deu para conferir a sincronia som x imagem da fonte: %s)":
        "(could not check the source's sound x picture sync: %s)",
    "Aviso: uma cena começava em %s na fonte, depois do fim dela (%s): ignorada.":
        "Note: a scene started at %s in the source, after its end (%s): ignored.",
    "Aviso: uma cena ia até %s na fonte, mas a fonte acaba em %s: cortada no fim da fonte.":
        "Note: a scene ran to %s in the source, but the source ends at %s: cut at the source's end.",
    "Parte a mais de %s %s da base (fonte %s → %s)":
        "Extra part of %s %s of the base (source %s → %s)",
    "antes do começo":
        "before the start",
    "depois do fim":
        "after the end",
    "%s diferente: base %s → %s, fonte %s → %s":
        "Different %s: base %s → %s, source %s → %s",
    "Começo":
        "Start",
    "Final":
        "End",
    "Cena extra de %s em %s da base (fonte %s → %s)":
        "Extra scene of %s at %s of the base (source %s → %s)",
    "Versão diferente: base %s → %s, fonte %s → %s":
        "Different version: base %s → %s, source %s → %s",
    "A fonte não tem %s da base em %s":
        "The source lacks %s of the base at %s",
    "Não deu para ler os quadros de %s:\n%s":
        "Could not read the frames of %s:\n%s",
    "(muita coisa sem casar para procurar reenquadrada: %d × %d quadros; ficou só a comparação direta)":
        "(too much unmatched material to search for reframing: %d × %d frames; only the direct comparison was "
        "done)",
    "(arquivos longos: procurando a imagem reenquadrada de %d jeitos, e não de %d)":
        "(long files: searching for the reframed picture in %d ways instead of %d)",
    "Para sincronizar pela imagem, a base e a fonte precisam ter vídeo.":
        "To sync by picture, the base and the source must have video.",
    "Medindo a área útil das imagens":
        "Measuring the useful area of the pictures",
    "(não deu para medir as barras pretas: %s; comparando o quadro inteiro)":
        "(could not measure the black bars: %s; comparing the whole frame)",
    "Lendo os quadros da base (só na primeira vez; depois fica guardado)...":
        "Reading the base frames (only the first time; they are stored afterwards)...",
    "Lendo os quadros da base":
        "Reading the base frames",
    "Lendo os quadros da fonte...":
        "Reading the source frames...",
    "Lendo os quadros da fonte":
        "Reading the source frames",
    "(arquivos longos: o caminho é procurado em 1 a cada %d quadros e conferido no quadro exato depois)":
        "(long files: the path is searched in 1 of every %d frames and then checked at the exact frame)",
    "Procurando cada quadro da base na fonte (%d × %d quadros)...":
        "Searching for each base frame in the source (%d × %d frames)...",
    "Encaixando a fonte na base pela imagem":
        "Fitting the source to the base by picture",
    "Procurando de novo %d quadro(s) sem par, com a imagem da fonte ampliada e deslocada...":
        "Searching again for %d unmatched frame(s), with the source picture enlarged and shifted...",
    "Procurando cenas reenquadradas":
        "Searching for reframed scenes",
    "%d quadro(s) a mais nas pontas das cenas casadas (a mesma cena até o corte).":
        "%d more frame(s) at the ends of the matched scenes (the same scene up to the cut).",
    "%d quadro(s) em que a base toca a fonte de trás para frente.":
        "%d frame(s) where the base plays the source in reverse.",
    "%d quadro(s) achados com a imagem da fonte reenquadrada.":
        "%d frame(s) found with the source picture reframed.",
    "%d trecho(s) casado(s) com a imagem da fonte reenquadrada (a edição ampliou ou deslocou a cena).":
        "%d stretch(es) matched with the source picture reframed (the edit enlarged or shifted the scene).",
    "%d de %d quadros da base têm a imagem da fonte (%d trecho(s); %d quadro(s) liso(s) na base, como telas "
    "pretas, ficam com a base).":
        "%d of %d base frames have the source picture (%d stretch(es); %d flat frame(s) in the base, such as "
        "black screens, stay with the base).",
    "A imagem da fonte não foi achada na base. Confira se é o mesmo vídeo.":
        "The source picture was not found in the base. Check that it is the same video.",
    "%d trecho(s) casados pela imagem":
        "%d stretch(es) matched by picture",
    "Sincronia pela imagem: %.1f s.":
        "Sync by picture: %.1f s.",
    "Não consegui guardar o idioma: %s":
        "Could not save the language: %s",
}
