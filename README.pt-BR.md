<p align="center">
  <img src="icone.png" alt="EternalFanEdit" width="128">
</p>

# EternalFanEdit

> Monte a **versão definitiva** de um filme: o seu **BDRemux** recebe as cenas que só existem em outras versões (DVD, TV, VHS, versão estendida, outro fan edit...). A imagem da base fica **intacta** (copiada sem recodificar) e cada cena entra **no quadro exato**, com o **enquadramento certo**, o **som sincronizado** e tudo **conferido** no fim. Da família do [EternalDub](https://github.com/EternalTools/EternalDub), do [EternalCut](https://github.com/EternalTools/EternalCut) e do [EternalRemux](https://github.com/EternalTools/EternalRemux).

**⬇️ O jeito mais fácil:** baixe o **[EternalTools-Instalador.exe](https://github.com/EternalTools/EternalTools/releases/latest/download/EternalTools-Instalador.exe)**, abra e clique em **Instalar** no EternalFanEdit. Ele cuida do FFmpeg e das atualizações, e não precisa de Python. Se o Windows avisar, clique em **Mais informações ▸ Executar assim mesmo**. [Conheça o EternalTools](https://github.com/EternalTools/EternalTools).

🇺🇸 **[Read in English](README.md)**

<!-- imagens -->
<p align="center">
  <img src="docs/demo.gif" alt="O EternalFanEdit acha as cenas que faltam numa cópia e as traz de outra" width="760">
</p>

<p align="center">
  <a href="docs/cena_inserida.png"><img src="docs/cena_inserida.png" alt="A cena final, que falta na base, já no lugar" title="A cena final, que falta na base, já no lugar" width="760"></a>
</p>

<sub>Nas imagens: <i>Viagem à Lua</i> (Georges Méliès, 1902) e música brasileira gravada entre 1902 e 1914 (Internet Archive), em domínio público.</sub>
<!-- /imagens -->

**Idioma:** português ou inglês, em **Opções**. A escolha vale para todas as ferramentas EternalTools (o EternalDub e o EternalSite têm a opção deles).

---

## Por que este projeto existe?

Muitos filmes têm cenas que sumiram das edições em alta qualidade: cortes da TV, versões estendidas que só saíram em DVD, cenas que apareceram numa exibição antiga. Os fan edits que juntam essas cenas costumam ser feitos de qualquer jeito: o filme inteiro recodificado (perdendo a qualidade do Blu-ray), cenas com a **proporção errada** (imagem achatada ou esticada, barras pretas que mudam de tamanho no meio do filme) e o som fora do lugar.

O EternalFanEdit nasceu de um caso assim (um fan edit de *Killer Klowns From Outer Space* com cenas raras, mas com trechos no aspect ratio errado e sem a qualidade de um BDRemux). A ideia é simples: **o BDRemux continua sendo o BDRemux**. Só as cenas que vêm de fora (e uns poucos quadros em volta de cada emenda) são recodificadas, em alta qualidade e no mesmo formato da base.

---

## Recursos

- **A base continua sem perda.** Os pacotes de vídeo da base são copiados byte a byte (como no EternalCut). Só são recodificadas as cenas inseridas e as **pontes**: os poucos quadros entre o ponto exato de uma emenda e o quadro-chave mais próximo (normalmente menos de 1 segundo por emenda).
- **E as cenas também, até 5 GB.** Num videoclipe, gravação de TV ou VHS (o arquivo copiado com até 5 GB), as cenas e as pontes saem **sem perda** (HEVC ou AV1 lossless) ou com a **perda mínima** que o H.264 permite sem estragar a base (1 ou 2 níveis em 255, invisível), conferidas quadro a quadro. O CRF fica só para os remuxes de mais de 5 GB. Veja *Qualidade das cenas*, abaixo.
- **Gravações de TV e DVDs em MPEG-2 (1.5).** Um arquivo MPEG-2 (720×480 ou 720×576, entrelaçado, com GOP aberto, como a gravação NNN do show do Michael Jackson) serve de base, ou de formato do vídeo final quando é a fonte por cima: os quadros dele são copiados sem perda, e as cenas e as pontes das emendas saem em MPEG-2 com quantizador 1 (~50 dB, o mais perto de sem perda que o MPEG-2 chega), entrelaçadas campo por campo como o original. A volta da cópia num quadro I de GOP aberto passa pelo pré-teste.
- **Vídeos do YouTube como base (AV1 e VP9).** Um clipe ou show baixado (MKV, WebM ou MP4 com vídeo AV1 ou VP9 e som Opus, como os do yt-dlp) serve de base como um BDRemux: a imagem é copiada byte a byte, as cenas saem em AV1 sem perda (libaom) ou VP9 sem perda (libvpx), e a capa embutida no arquivo volta igual no arquivo final.
- **Sabe qual cópia tem a melhor imagem (EternalQuality).** Depois da análise, a imagem de cada fonte é comparada com a da base pelo motor do **EternalQuality** (o outro programa da família EternalTools, achado sozinho na pasta EternalTools), num trecho que as duas têm em comum. Ele pega as cópias **ampliadas** (um VHS de 480 linhas salvo em 1440x1080 tem mais pixels e menos imagem), a compressão, o ruído, as cores. A fonte **melhor** que a base fica **por cima**; a **pior** (ou empatada) **não cobre a base**: só **completa o que falta nela**. Também dá para usar um relatório que você já fez no EternalQuality.
- **Comparar as duas versões de uma cena.** Numa versão diferente, a base e a fonte aparecem lado a lado na mesma minutagem, tocando juntas (com o som de uma ou da outra) e numa tira de imagens nos mesmos pontos, cada uma como vai sair no filme. Um clique escolhe qual fica.
- **Partes a mais, inclusive no começo e no fim.** O que só a fonte tem entra no arquivo final, sincronizado e no quadro exato: no meio do filme (cena extra) e também **antes do começo** ou **depois do fim** da base (o show com mais partes, a introdução inteira do clipe). Numa fonte pior, essas partes entram sozinhas; a base continua sendo a base em tudo o que ela tem.
- **Sem as bordas pretas, em 4:3 se não prejudicar.** O vídeo final pode sair sem as bordas pretas em volta da imagem, e em 4:3 cortando a sobra dos lados (sem esticar) ou ajustando a proporção (só até 3%). O programa mede a imagem, diz o que dá para fazer e avisa quando a imagem ficaria esticada artificialmente. Veja *Imagem do vídeo final*, abaixo.
- **Acha as cenas sozinho.** Cada fonte é sincronizada com a base pelo som (o método do EternalDub: música e efeitos são iguais nas duas versões, mesmo com mixagens diferentes) e procurada no filme **inteiro**. O que só a fonte tem vira uma **cena extra** na lista; o que é diferente vira uma **versão alternativa**.
- **Sincronia pela imagem (1.6).** O mesmo videoclipe com **outra música**, uma edição diferente do mesmo material (cenas fora de ordem, repetidas, aceleradas) ou uma fonte sem som: a fonte é encaixada na base **quadro a quadro, pela imagem**. Por cima, só a imagem dela entra; o **som é sempre o da base**. Se o som da fonte não tiver nada a ver com o da base, a análise passa sozinha para a imagem. Veja *Sincronia pela imagem*, abaixo.
- **Fonte por cima (prioridade).** Como num editor de vídeo, a faixa de cima ganha: depois da análise, onde uma fonte casa com a base, é a imagem e o som **dela** que aparecem, no visor, na prévia e no arquivo final. É o que se quer quando a fonte tem a imagem **melhor** que a base num trecho do filme (ex.: a base é um VHS gravado da TV e você achou um remux em HD de uma parte). Não precisa escolher cena por cena, e a **duração não muda** (cada pedaço ocupa exatamente os quadros da base que cobre). Com mais de uma fonte, a Fonte 1 tem prioridade sobre a Fonte 2, e as fontes sobre a base (com a qualidade medida, a de imagem melhor vem primeiro). Com o EternalQuality, isso é decidido sozinho pela qualidade; sem ele, a fonte fica por cima como antes. Você sempre pode mudar no **▲ por cima** da faixa dela.
- **Vídeo final no formato da melhor imagem.** Com uma fonte por cima, o arquivo final pode sair no formato **dela** (ex.: 720p em vez dos 240p do VHS): os pedaços da fonte são **copiados sem recodificar** e os pedaços da base é que são recodificados e enquadrados nesse formato. Com a qualidade medida, o formato já vem escolhido pela cópia de **melhor imagem** (e não pela de mais pixels).
- **No quadro exato.** O começo e o fim de cada cena são conferidos na **imagem**, quadro a quadro, contra a base. Ainda dá para ajustar com **−1 / +1 quadro** vendo as quatro imagens das duas emendas.
- **Enquadramento certo (o problema do aspect ratio).** A **área útil** de cada arquivo é medida em quadros espalhados por ele: sem as barras pretas (letterbox, pillarbox) e sem as bordas sujas de VHS (o apagamento chiado das laterais, a faixa de troca de cabeças no pé do quadro), deixando de fora cenas escuras e fades. A **proporção real** (com o formato do pixel: DVD 4:3, 16:9 anamórfico, PAL, NTSC) é comparada com a da base, e o programa diz o que há de errado: barras, imagem fora do centro, borda faltando, **esticada ou achatada** (4:3 mostrado como 16:9, pixel quadrado num NTSC...), recortada. Depois ele **compara quadros iguais da base e da fonte** para achar a escala, a proporção e a posição exatas: com **Imagem igual à da base** (o padrão), a cena entra com o mesmo zoom, a mesma proporção, a mesma posição e as mesmas barras do resto do filme, e a imagem não estica nem encolhe numa emenda, mesmo quando um VHS e um remux do mesmo clipe foram capturados com proporções diferentes. Sem essa opção, cada trecho fica com a proporção dele, corrigida **sem distorcer** (pixels quadrados na tela). **Cada cena** é medida também (uma cena com outras barras usa as dela). Quando a medida é incerta (cena escura, fade), o Automático não arrisca e o inspetor oferece **Ajustar à mão**. Também há os modos Preencher, Encaixar, Esticar e Manual.
- **Velocidade PAL, telecine, entrelaçado.** Fonte PAL (25 fps, 4% mais rápida) volta para a velocidade do filme quadro a quadro, com o som no tom natural (ou mantendo o tom, se preferir). Telecine de NTSC (29,97) passa por IVTC; vídeo entrelaçado é desentrelaçado. Cores de DVD (BT.601) são convertidas para as do Blu-ray (BT.709); numa base UHD HDR, a cena SDR é levada para HDR.
- **Som das cenas.** Para cada faixa de áudio do arquivo final você escolhe qual faixa da fonte toca na cena (a do mesmo idioma é escolhida sozinha; se a fonte não tiver a dublagem, toca o idioma original), com o **volume igualado** ao da base automaticamente. Se o som da própria fonte estiver fora de sincronia com a imagem dela (rip com o áudio atrasado), isso é medido pela imagem e corrigido nas cenas.
- **Áudio da base intacto.** Cada faixa é montada amostra por amostra: as partes da base saem **idênticas** (conferido bit a bit) e o arquivo fica em **FLAC** (sem perdas). Cada emenda ganha um cruzamento de 8 ms (sem estalos), como no EternalDub.
- **Legendas, capítulos e anexos.** Legendas de texto (SRT, ASS) e de Blu-ray (PGS) são reposicionadas; uma fala que atravessa uma cena inserida é dividida em volta dela. Capítulos acompanham. Fontes anexadas (para legendas ASS) são mantidas. Dá para anexar um `.srt` com as falas de uma cena.
- **Cortes também.** Marque um trecho com **I** e **O** e corte da base (um fan edit também tira coisas).
- **Prévia.** O botão **▶ Prévia** gera um pedaço da saída (com o mesmo enquadramento, as mesmas pontes e o mesmo som do arquivo final) e toca na janela.
- **Linha do tempo de editor de vídeo.** Miniaturas dos quadros na faixa de vídeo, o desenho do som em cada faixa de áudio, uma faixa para **cada fonte** mostrando onde ela se encaixa no filme, as cenas encontradas como etiquetas e um selo em cada emenda. Numa base UHD HDR, as miniaturas e as prévias passam por tone mapping para aparecerem com as cores certas numa tela comum (o arquivo final continua HDR).
- **A análise aparece ao vivo.** Ao apertar **Analisar fontes**, a linha do tempo já começa a mostrar o trabalho: o desenho do som da base vai se enchendo enquanto ela é lida, a faixa da fonte vai se encaixando no filme pedaço por pedaço e as cenas extras aparecem como etiquetas assim que são achadas (tracejadas enquanto o quadro exato ainda está sendo conferido).
- **Conferido no fim.** O arquivo final é decodificado em volta de **cada emenda**: os quadros da base têm de sair **idênticos** aos do BDRemux original (MD5 de cada imagem), o áudio da base idêntico e as durações certas. No modo sem perda, cada cena recodificada também é comparada quadro a quadro com o que foi calculado. Se algo não bater, o arquivo fica com o nome `.parcial.mkv` e o registro diz o quê.
- **Só o FFmpeg.** Nenhum outro programa é necessário.

---

## Requisitos

| O quê | Observações |
|---|---|
| **Windows 10/11** | O alvo principal. Linux também funciona (os testes automáticos rodam nos dois). |
| **FFmpeg 6 ou mais novo** | `ffmpeg` e `ffprobe`, os mesmos do EternalDub, com o **libx264** (bases Blu-ray), o **libx265** (bases UHD), o **libaom** (bases AV1) e o **libvpx** (bases VP9); o build "essentials" do gyan.dev já tem todos. No PATH (no Windows: `winget install Gyan.FFmpeg`) **ou ao lado do `EternalFanEdit.exe`**. |
| **EternalQuality** (opcional) | Para saber qual cópia tem a melhor imagem. Basta a pasta `EternalQuality-<versão>` dentro da mesma pasta EternalTools (a versão mais nova é a usada); ou escolha a pasta em **Opções**. Sem ele, tudo funciona como antes. |
| **Python 3.10+** | Só para rodar pelo código-fonte. Em [python.org](https://www.python.org/downloads/); marque **"Add python.exe to PATH"**. |
| **numpy, PySide6, Pillow** | Só para rodar pelo código-fonte. Instalados sozinhos pelo `Iniciar_EternalFanEdit.bat` na primeira vez (o Pillow é só para a comparação com o EternalQuality). |
| **Espaço em disco** | Durante a geração, até umas **2 vezes o tamanho da base** livres na pasta do arquivo final (as partes copiadas + o arquivo final). |

---

## Instalação

**Opção A: pelo EternalTools (o mais fácil)**
1. Baixe e abra o **[EternalTools-Instalador.exe](https://github.com/EternalTools/EternalTools/releases/latest/download/EternalTools-Instalador.exe)**.
2. Clique em **Instalar** no EternalFanEdit.

**Opção B: programa independente (sem precisar de Python)**
1. Na página de **Releases**, baixe o `EternalFanEdit-Windows-pasta.zip`.
2. Extraia e dê dois cliques em **`EternalFanEdit.exe`**.

**Opção C: código-fonte (precisa de Python)**
1. **Code ▸ Download ZIP** nesta página e extraia numa pasta nova.
2. Dê dois cliques em **`Iniciar_EternalFanEdit.bat`** (na primeira vez ele instala o numpy e o PySide6).

**Gerar o programa independente você mesmo**
- Com Python instalado: dois cliques em **`Gerar_EXE.bat`** (o resultado fica em `dist\EternalFanEdit\`).
- Sem instalar nada: no GitHub, **Actions ▸ Gerar EternalFanEdit.exe ▸ Run workflow**; o zip aparece em **Artifacts** em uns 5 minutos.

> O programa não tem assinatura digital, então o Windows SmartScreen pode avisar na primeira vez: **Mais informações ▸ Executar assim mesmo**.

---

## Como usar

1. **Escolher a base** (Ctrl+B): o arquivo de melhor qualidade, de preferência um **BDRemux** (MKV com vídeo H.264 ou HEVC) ou um vídeo baixado do YouTube (vídeo AV1 ou VP9). Também dá para arrastar os arquivos para a janela: o primeiro vira a base, os seguintes viram fontes.
2. **Adicionar fontes** (Ctrl+F): um ou mais arquivos que têm as cenas extras ou a imagem melhor (MKV, MP4, AVI, VOB, TS...). O papel de cada fonte (por cima da base, ou só completando o que falta) é decidido depois da análise, pela qualidade da imagem (veja *Qualidade das fontes*, abaixo). No diálogo dá para escolher vários de uma vez. Na aba **Arquivos** a base e cada fonte ficam à mostra como cartões, com uma miniatura, o **nome do arquivo com a extensão** (dois arquivos com o mesmo nome continuam diferentes), o formato e o estado da análise. Cada fonte tem uma cor, a mesma da faixa dela na linha do tempo.
3. **Analisar fontes** (F5). A linha do tempo mostra tudo ao vivo (veja acima). Na primeira vez o som da base é lido inteiro, todas as faixas numa passada só (num BDRemux grande leva alguns minutos; depois fica guardado). No fim, as cenas aparecem como etiquetas na faixa **Cenas encontradas** e na aba **Cenas encontradas**. O cartão da fonte mostra quantas cenas ela tem e quanto dela casou com a base. Logo depois, a imagem da fonte é comparada com a da base pelo EternalQuality (meio minuto a um minuto): o registro diz a nota de cada uma e por quê, e o cartão ganha o selo **★ melhor imagem** (a fonte fica por cima) ou **completa a base** (as partes que só ela tem, inclusive antes do começo e depois do fim da base, já entram no filme e a linha do tempo mostra o filme inteiro, maior). Tudo isso se desfaz com Ctrl+Z.
4. **Escolha as cenas** que você quer (as partes a mais de uma fonte pior já estão marcadas; tire as que não quiser). Numa **versão diferente**, use **Comparar as versões (base × fonte)...** (ou dê duplo clique nela na lista) para ver as duas lado a lado antes de decidir. Para pôr uma cena no filme: **duplo clique na etiqueta** da cena (ou marque na aba Cenas encontradas, ou clique com o botão direito: *Pôr esta cena no filme*). A cena entra na faixa de vídeo com as miniaturas da fonte e um selo em cada emenda; o cartão da fonte ganha um "✓ no filme".
5. **Confira cada cena.** Clique nela: a área da imagem mostra as **quatro imagens das emendas** (último quadro antes da cena | primeiro da cena / último da cena | primeiro depois). No **inspetor** (direita):
   - **Começa / Termina na fonte** e **Entra na base antes de**, com **−1 / +1 quadro**;
   - **Enquadramento** (Automático é o medido pela análise), **Entrelaçamento**. **Imagem igual à da base (mesma proporção)**, ligada por padrão, vale para todos os pedaços da fonte: desligue se preferir que a fonte fique com a proporção dela. Embaixo aparece a **proporção** medida (da cena, ou da fonte): barras, pixel corrigido, o que for. Em amarelo, a medida é incerta (cena escura, fade): o Automático fica com o enquadramento da fonte e o botão **Ajustar à mão** abre o Manual. **Medir a proporção desta cena** mede de novo (por exemplo, depois de mudar o começo ou o fim);
   - **Som da cena**: que faixa da fonte toca em cada faixa do arquivo final, e o ganho;
   - **Legenda da cena** (opcional): um `.srt` no tempo da fonte.
   **▶ Prévia** (Espaço) toca as emendas da cena, ou 10 s a partir da agulha.
6. **Cortar** (opcional): **I** e **O** na linha do tempo marcam um trecho; **Ctrl+X** (a tesoura na barra da linha do tempo) tira do filme: da base ou de dentro de uma cena inserida (1.4.2).
7. **Gerar fan edit** (Ctrl+G): escolha o arquivo final e a qualidade das cenas e gere. Até 5 GB, o padrão é **Sem perda** (numa base H.264, **Perda mínima**); **Quase sem perda e compatível** é para tocar em TVs e sticks. Num remux de mais de 5 GB, a qualidade é o **CRF** (14 é visualmente sem perda). No fim, a conferência aparece no registro.
   Se houver uma fonte por cima, escolha também **Vídeo final no formato de**: o da base, ou o da fonte (o padrão é o da cópia de melhor imagem pelo EternalQuality; sem ele, o de maior resolução). O arquivo escolhido ali é o que é copiado sem recodificar.
8. **Salvar projeto** (Ctrl+S, arquivo `.efe`): guarda tudo (a análise também) para continuar depois.

**Qualidade das fontes:** em **Ajustes da análise da fonte escolhida** aparecem a nota da fonte e da base e o papel dela, com os botões **Comparar a imagem (EternalQuality)** (de novo) e **Usar relatório...** (um `.eternalquality.json` ou o `.html` que você fez no EternalQuality comparando as duas). O mesmo está no botão direito na faixa da fonte. Uma comparação pedida assim muda o papel da fonte; a feita sozinha depois da análise só muda na primeira vez (depois vale o que você escolher). Em **Opções**: a pasta do EternalQuality (achada sozinha na pasta EternalTools) e se a comparação é feita depois de cada análise.

**Fonte por cima**: assim que a análise termina, a faixa de vídeo já mostra as miniaturas da fonte onde ela casa com a base, o visor mostra a imagem dela (com o detalhe dela), a prévia toca ela e a barra de baixo diz quanto do filme ficou com a fonte; o registro diz onde. Se a imagem da fonte, igualada à da base, não cobrir a tela toda (o VHS mostra um pouco mais dos lados que o remux), a base aparece por baixo nessas beiradas, como numa faixa de editor de vídeo. O botão **▲ por cima**, na cabeça da faixa da fonte (à esquerda da linha do tempo; ou botão direito na faixa), desliga: a base volta e, dessa fonte, só entram as cenas que você escolher (passos 4 e 5). Dá para ligar ou desligar antes mesmo de analisar. Cortes e cenas extras de outras fontes continuam funcionando por cima (os pedaços são refeitos sozinhos), e o desfazer e o projeto `.efe` lembram quais fontes estão por cima. Se a imagem da fonte for menor que a da base, o registro avisa.

**Inserir na mão:** se a análise não achar uma cena (fonte muito diferente, sem som parecido), ponha a agulha no ponto da base e use **Inserir cena manualmente** (Ctrl+I) com o começo e o fim na fonte.

**Ajustes da análise:** se uma fonte tiver várias faixas de áudio (ou a base tiver dublagens sem idioma marcado), abra **Ajustes da análise da fonte escolhida**, embaixo dos cartões, e escolha que som da fonte e da base comparar.

**E as dublagens?** O EternalFanEdit mantém as faixas da base (inclusive dublagens que você já pôs com o EternalDub). Numa cena inserida, cada faixa toca a faixa da fonte do mesmo idioma; se a fonte não tiver a dublagem, toca o idioma original (com legenda, se você anexar uma). Para acrescentar uma dublagem ao fan edit pronto, use o EternalDub depois.

### Atalhos

| Tecla | O quê |
|---|---|
| Espaço | Prévia (tocar / parar) |
| ← / → | Quadro anterior / seguinte |
| Shift+← / Shift+→ | 1 segundo |
| Ctrl+← / Ctrl+→ | Emenda anterior / seguinte |
| + / − / 0 | Aproximar / afastar / ver tudo (a roda do mouse e a barra **Escala** também; Shift+roda anda para os lados) |
| Roda em cima dos nomes das faixas | Rola as faixas para cima e para baixo (quando são muitas) |
| Duplo clique numa etiqueta de cena | Põe/tira a cena do filme (botão direito: mais opções) |
| I / O, Ctrl+X | Marcar o trecho e cortar do filme (base ou cena) |
| Delete | Remover a cena escolhida |
| Ctrl+Z / Ctrl+Y | Desfazer / refazer |
| F5 | Analisar fontes |
| Ctrl+S / Ctrl+O | Salvar / abrir projeto |
| Ctrl+G | Gerar o fan edit |

---

## Como funciona

### Achar as cenas
O som de cada arquivo vira a "forma" do som (energia em 20 faixas de frequência, 50 vezes por segundo, sem as variações lentas), como no EternalDub. A velocidade da fonte é testada antes (PAL 25 fps, 24 × 23,976...). Cada janela de 8 s da fonte é procurada no filme **inteiro** da base por correlação cruzada (FFT); as janelas que casam formam trechos com o mesmo atraso. Entre dois trechos: se o atraso **cai**, a fonte tem material a mais ali (**cena extra**); se **sobe**, a fonte não tem um pedaço da base; se os dois lados têm material diferente, é uma **versão diferente**. O ponto da troca sai do som e depois é acertado na **imagem**: miniaturas da fonte (já enquadradas) e da base são comparadas quadro a quadro, e a cena começa no primeiro quadro que não existe na base.

**As pontas (1.4).** Antes do primeiro trecho e depois do último, a comparação é feita som a som com o atraso desse trecho. Se a base acaba onde a fonte ainda casa (até 2 s sem casar contam como o fim da base) e a fonte continua por mais de 1 s, o resto da fonte é uma **parte a mais depois do fim**: ela entra depois do último quadro do vídeo da base, e o pedaço da fonte começa exatamente no instante que corresponde a esse quadro (base = velocidade × fonte + atraso, pela imagem da fonte), indo até o último quadro de verdade dela. O mesmo vale para o começo. Se a base tem mais de 2 s na ponta que a fonte não tem, e a fonte também tem outra coisa ali, é um **começo (ou final) diferente**: aparece na lista para você escolher, e nada é trocado sozinho. Só vale quando a fonte está na mesma ordem da base (o último trecho da fonte é também o último na base).

### Sincronia pela imagem (1.6)
Para quando o som não serve: o mesmo clipe com outra música, uma edição diferente das mesmas imagens, uma fonte sem som. Em **Ajustes da análise da fonte escolhida ▸ Sincronizar pela ▸ Imagem** (ou sozinho, quando a análise pelo som não acha nada parecido). Cada quadro da base e da fonte, só na área útil (sem barras), vira uma miniatura cinza de 48×27, sem o brilho médio. Para cada quadro da base, o programa escolhe o quadro da fonte do mesmo momento seguindo o caminho mais coerente do começo ao fim (programação dinâmica): andar junto (0 a 3 quadros da fonte por quadro da base, o que aceita quadros repetidos e cenas aceleradas), pular para outra cena (um corte da edição) ou "nenhum" (a fonte não tem aquela imagem). Cada pedaço seguido vira um trecho com o atraso dele (no quadro exato da fonte); se a edição acelerou ou desacelerou a cena, o trecho ganha a velocidade dela. Depois, cada quadro tem de valer por si: parecido o bastante e com o brilho perto; um fade, um flash ou um quadro de corte que só um dos dois tem fica com a base, e telas pretas também (preto é preto nas duas). Em filmes longos, o caminho é procurado em 1 a cada k quadros e levado ao quadro exato depois.

**1.7 — quadros iguais mais bem achados.** O que não casou é procurado de novo comparando com a fonte **ampliada e deslocada** (27 jeitos: 1,00 / 1,06 / 1,12 × −3% / 0 / +3% na horizontal e na vertical), para as cenas que a edição reenquadrou. Pedaços que a base toca **de trás para frente** viram trechos com velocidade negativa (tocados com `reverse` na saída). E cada trecho é **esticado até o fim da cena** (sem corte na base nem na fonte) enquanto o quadro continua parecido, para a qualidade não trocar no meio de uma cena. O que continua com a imagem da base são imagens que a fonte não tem.

**1.8 — troca suave na mesma cena.** Onde a imagem passa da fonte para a base (ou volta) no meio de uma cena (a fonte não tem aqueles quadros), a diferença de qualidade e de cor aparecia de uma vez. Agora a imagem da fonte entra e sai aos poucos sobre a da base, no mesmo momento, em **0,5 s** (curva suave). Nos cortes de cena e junto de tela lisa (preta, branca) a troca continua seca. Em *Ajustes da análise*: **Troca na mesma cena** — Suave (0,5 s), Suave longa (1 s), Suave curta (0,25 s) ou Seca (corte). Só os quadros da mistura são recodificados; no formato da fonte, o meio da cena continua copiado sem perda. Precisa da análise da 1.8 (ela guarda onde a base corta de cena): uma fonte analisada numa versão antiga precisa ser analisada de novo.

**1.8 — base parecida com a fonte.** No vídeo final no formato da fonte, os pedaços da base (que já são recodificados nesse formato) saem com as **cores** e a **nitidez** aproximadas das da fonte: uma curva por canal e uma mistura de canais (brilho, contraste, tom, saturação) e uma máscara de nitidez (realça as bordas que já existem), tudo medido nos quadros em que base e fonte mostram o mesmo momento. **Sem IA e sem nada inventado**: só filtros comuns do FFmpeg (`curves`, `colorchannelmixer`, `convolution`, `blend`), em 16 bits. Em *Ajustes da análise*: **Base parecida com a fonte** — Cores e nitidez (padrão), Só cores ou Não. No formato da base nada muda.

**1.9 — reordenar e esticar cenas.** Em *Editar → Reordenar e esticar cenas…* (Ctrl+R): cada linha é um lugar do filme (o tempo dele não muda) com a cena da fonte que toca nele. Dá para subir/descer a cena, trocar duas, juntar dois lugares emendados (o mesmo plano repetido vira um só), mudar o trecho da fonte ou deixar a base. **Esticar para caber** deixa a cena mais lenta (ou mais rápida) para durar exatamente o lugar; **Velocidade normal** toca na velocidade do arquivo. ⚠ marca o lugar que repete a imagem de um lugar logo antes (o efeito de repetição). Desde a 1.10, em cima da lista dá para **tocar o lugar** e andar quadro a quadro em três imagens sincronizadas: a referência, o **antes** (como está) e o **depois** (a simulação das mudanças, antes de aplicar).

Por cima, cada trecho substitui exatamente os quadros da base que cobre, com a velocidade dele, e **só a imagem** muda: o som de todos os pedaços é o da base, como se nada tivesse sido trocado. No formato da fonte, o som do arquivo final é o da base original inteiro; os pedaços são postos no quadro mais perto de onde estavam no filme original, contado desde o começo (com 30 × 29,97 quadros por segundo e dezenas de pedaços curtos, nada escorrega); os pedaços acelerados são recodificados da própria fonte.

**Exemplo:** o clipe do Telepath em 1080p (29,97 q/s, com a música errada) por cima da "referência" vaporwave em 720p (30 q/s, com a música certa, as cenas reeditadas e repetidas): uns 60% da referência casam (o resto são imagens que o clipe não tem e telas pretas). Para a música em FLAC: primeiro o EternalDub junta o FLAC na referência (pelo som, que é o mesmo); depois, essa referência é a base do EternalFanEdit.

### Qualidade das fontes (EternalQuality)
Depois da análise de uma fonte, o EternalFanEdit procura a pasta `EternalQuality-<versão>` nas pastas acima dele (a mais nova), ou usa a escolhida em **Opções**, e carrega o motor de comparação do EternalQuality (sem a janela dele). O trecho comparado é o maior pedaço em que a fonte casa com a base pela análise do som, sem 1 s de cada ponta e com até 3 min, centrado; a base é a referência e a fonte entra pelo tempo da imagem. O EternalQuality dá uma nota de 0 a 100 a cada cópia (resolução de verdade, compressão, ruído, movimento, imagem, cores). Diferença de 1 ponto ou mais decide: **melhor** → por cima; **pior** → só completa a base (as partes a mais entram sozinhas, e a fonte não cobre nada da base); menos de 1 ponto é **empate técnico** → também só completa (a base que você escolheu continua). Isso é decidido uma vez, na primeira análise da fonte; depois vale o que você mudar. Um relatório do EternalQuality (`.eternalquality.json`) que já compare a base com a fonte, ao lado de um dos dois arquivos, é usado no lugar da comparação; e dá para escolher um relatório (`.json` ou o `.html`) em **Ajustes da análise da fonte escolhida ▸ Usar relatório**. A prioridade das fontes por cima segue a vantagem de cada uma, e o formato do vídeo final vem escolhido pela cópia de melhor imagem.

Exemplo real: um show do 'Til Tuesday em 640x480 (base, 10:58) e outra cópia em 1440x1080 com 3:37 a mais no fim. Pela resolução, a segunda parecia melhor; o EternalQuality viu que ela é uma ampliação (guarda só 84% do detalhe da base): nota 93,4 contra 97,7. Ela ficou só completando: o arquivo final tem a base inteira, copiada sem perda, e os 3:37 que faltavam depois do fim (14:35 no total).

### Fonte por cima
A análise já diz onde cada trecho da fonte está na base (a mesma conta que desenha a faixa da fonte na linha do tempo), com as bordas acertadas nas trocas de cena e sem passar do fim do arquivo da fonte. Por cima, cada trecho vira um pedaço da fonte que **substitui exatamente os quadros da base que cobre**: a duração do filme não muda. A imagem do pedaço entra pelo lugar em que a imagem casa e o som pelo lugar em que o som casa: se o som da fonte estiver fora da imagem dela (um rip com o áudio atrasado, que a análise mede pela imagem), os dois continuam emendando na base sem pulo e juntos. A prioridade é Fonte 1, Fonte 2..., base. Os pedaços são refeitos sozinhos depois de uma nova análise; num corte ou numa cena inserida, as fontes por cima saem, a edição é feita na base e elas voltam.

No formato da fonte, o programa monta um projeto "virado": a fonte vira a base (copiada sem perda, com as emendas de sempre: pontes, IDR, pré-teste) e a base original vira as cenas, com o enquadramento **inverso** do que a análise mediu (a imagem da base é posta no quadro da fonte de modo que as duas coincidam), velocidade 1:1 e o ganho inverso. As faixas de áudio são as mesmas: nos pedaços da fonte toca o som dela; nos da base, o som da base.

### Enquadramento
1. **Área útil** (`EternalFanEdit_aspecto.py`). 20 quadros espalhados pelo arquivo (12 numa cena) são lidos em tamanho reduzido. Quadros escuros, em fade ou lisos são descartados. Em cada quadro, uma linha (ou coluna) é "imagem" se pelo menos 5 dos 8 pedaços dela têm brilho acima do preto ou textura acima do chiado; a área útil vai até onde isso acontece em pelo menos 20% dos quadros, por 3 linhas seguidas. As bordas de VHS são reconhecidas à parte: colunas chiadas e sem continuidade com as vizinhas (o apagamento) e o pé do quadro deslocado para o lado (a troca de cabeças) não são imagem nem barra: são ignorados.
2. **Proporção real e diagnóstico.** A área útil vezes o formato do pixel dá a proporção na tela, comparada com a da base (até 3% conta como igual). Se só bate depois de um erro conhecido do pixel (4:3 mostrado como 16:9 e o contrário; um NTSC ou PAL, 4:3 ou 16:9 anamórfico, marcado com pixel quadrado), a imagem está **esticada** ou **achatada**, e o pixel certo é anotado. Barras desiguais = imagem fora do centro; barra de um lado e nada do outro = borda faltando.
3. **Ajuste pelos quadros.** Uns 16 momentos espalhados pelos trechos casados (alguns 1 s para dentro das emendas) são lidos; os escuros e lisos ficam de fora, e os 8 com menos movimento são comparados. A fonte é lida já no tamanho em que aparece na tela (sem serrilhado). A escala (até ±8%), a proporção (até ±12%) e a posição são ajustadas até a imagem da fonte coincidir com a da base (correlação de fase com precisão de fração de pixel; primeiro uma grade grossa em meia resolução, depois uma busca fina). O ajuste parte do melhor de vários pontos de partida (o pixel do arquivo, o corrigido, 4:3 ↔ 16:9; preencher e encaixar). O resultado **confirma** o diagnóstico: esticada ou recortada (zoom) dão o mesmo quadro, mas não a mesma imagem. Se falta um pouquinho de imagem numa borda (até 4%), um zoom mínimo cobre a área da base.
4. **Cenas.** No fim da análise, cada cena achada é medida do mesmo jeito (com a sujeira de VHS da fonte inteira). Se o enquadramento dela é outro (outras barras, outro pixel) e a medida é confiável, o Automático usa o dela; se é incerta, fica o da fonte.
5. **Geração.** Com **Imagem igual à da base** (o padrão), o Automático usa o ajuste pelos quadros (a mesma proporção e a mesma posição da base); a análise guarda também o enquadramento com a proporção da própria fonte, usado quando a opção é desligada. Preencher e Encaixar usam a área útil com o pixel corrigido, sem distorcer (geometria 1:1 na tela) e centradas. A imagem é escalada (lanczos), posicionada em 4:4:4 e as barras da base são restauradas em preto puro. Num pedaço "por cima" que não cobre a tela, a fonte é posta por cima dos mesmos quadros da base (filtro `overlay`), só a área útil dela opaca; numa cena inserida, se faltar até 4% numa borda, um zoom mínimo cobre. No formato da fonte, a base entra com o enquadramento inverso (igual à imagem da fonte), com o mesmo zoom mínimo se precisar.

Para quem mexe no código: `sinc.analisar` (etapa do enquadramento) chama `aspecto.analisar` para a base e a fonte, escolhe os momentos com `sinc.momentos_para_comparar`, passa as áreas úteis e `aspecto.candidatos_iniciais` para `imagem.enquadramento_automatico`, confirma com `aspecto.confirmar_com_referencia`, guarda também `enquadramento_proprio` (a proporção da própria fonte) e mede cada cena com `aspecto.analisar_cena` (gravado em `cena["aspecto"]`). Na geração, `render.enquadramento_do_segmento` escolhe o enquadramento de cada cena conforme `Fonte.igualar` (`render.enquadramento_automatico_da_fonte`, `aspecto.transformacao_corrigida`), e `PecaFonte.fundo` põe a base por baixo de um pedaço "por cima" (`imagem.filtro_enquadramento(..., transparente=True)`). Na janela, o inspetor mostra `Aspecto.descrever()`, mede de novo com `aspecto.analisar_cena` (gravado em `Segmento.aspecto`) e liga/desliga a opção (`Janela.definir_igualar`).

### Imagem do vídeo final (bordas pretas e 4:3)
Na janela de gerar, **Imagem do vídeo final** mede onde está a imagem e oferece:
- **Como a base** (o padrão): nada muda.
- **Sem as bordas pretas:** corta só as bordas, na proporção da própria imagem.
- **4:3 cortando a sobra:** corta um pouquinho dos lados (ou de cima e de baixo) até dar 4:3, sem esticar. Numa captura de TV, a sobra dos lados é a margem fora do quadro 4:3 (720 pixels de largura contra os 704 do 4:3). Até 10% da largura.
- **4:3 ajustando a proporção:** muda só o formato do pixel (o player estica na tela; nenhum pixel é refeito). Só até 3%: acima disso, a opção fica desligada e o programa avisa que a imagem ficaria esticada artificialmente.

A medida vale onde a imagem chega em pelo menos 15% dos quadros com imagem, para cenas escuras não enganarem a beirada. E é refeita no vídeo pronto: num remux de várias fontes, um trecho com a imagem mais para dentro (uma faixa de preto puro terminando numa linha reta, no mesmo lugar em vários quadros) puxa o corte, para não sobrar faixa preta. O corte é sempre por dentro e em números pares (o 4:2:0 corta de 2 em 2).

Cortar exige gravar o vídeo **inteiro** de novo, no formato da base e na qualidade escolhida: em "Sem perda", cada pixel que fica sai idêntico, conferido quadro a quadro (no H.264, sem perda de verdade no perfil High 4:4:4, que toca no computador; para TVs, "Quase sem perda"). O arquivo fica bem maior: um clipe do YouTube de 12,5 MB virou 368 MB sem perda e 142 MB quase sem perda. Para tirar as bordas de um remux já pronto, abra-o como base, sem fontes, e gere com a opção.

### Qualidade das cenas
O tamanho do arquivo copiado (a base, ou a fonte do formato escolhido) decide:
- **Até 5 GB → sem perda.** Base **HEVC**: x265 lossless; cada quadro recodificado sai idêntico ao calculado. Base **H.264**: quantizador 1 em todos os quadros, no perfil da própria base (High ou High 10), sem os ajustes "psicovisuais" e com a cor no quantizador 0: 1 ou 2 níveis em 255, acima de 60 dB (medido em VHS, DVD, 720p e ruído pesado). O lossless de verdade do H.264 só existe no perfil High 4:4:4 Predictive, e depois de um trecho nesse perfil o decodificador do FFmpeg (o de VLC, mpv, MPC e Kodi) erra por 1 nível a cor dos quadros **copiados da base** que vêm em seguida, mesmo depois de um IDR. Isso estragaria justamente a parte que tem de sair idêntica; a perda mínima nas cenas não estraga nada e toca onde a base toca. Base **AV1**: libaom lossless; cada quadro recodificado sai idêntico ao calculado (gravado no modo "realtime" do libaom, 4 vezes mais rápido e só uns 15% maior que o modo lento: sem perda, a imagem é a mesma). Base **VP9**: libvpx lossless (`-lossless 1`, modo "realtime"), idem. Base **MPEG-2** (1.5): o MPEG-2 não tem modo sem perda; quantizador 1 (`-q:v 1`, decisão por taxa-distorção, trellis, VLC de quadro I, DC de 10 bits), GOP fechado só de quadros I e P, entrelaçado como a base (`+ilme+ildct`, varredura alternada, ordem dos campos pelo `setfield`): ~50 dB, conferido quadro a quadro (limite: 40 dB).
- **Quase sem perda e compatível:** CRF 4 no perfil e no nível da base, com o limite de taxa do Blu-ray. Para TVs e sticks que não aguentam a taxa de um arquivo sem perda.
- **Mais de 5 GB → CRF** (padrão 14; numa base AV1 ou VP9, o CRF 18 do libaom ou do libvpx): sem perda, um filme inteiro de cenas ficaria enorme.

No modo sem perda, cada bloco recodificado é decodificado e comparado quadro a quadro com os quadros calculados (o mesmo grafo de filtros roda de novo). A conferência diz quantos saíram idênticos (HEVC, AV1) ou a diferença máxima e o pior quadro em dB (H.264).

### Emendas sem perda (a parte delicada)
Sem recodificar, o vídeo só pode recomeçar num **quadro-chave**. Nos Blu-ray com **GOP aberto**, os quadros-chave não são IDR: o decodificador continua com o estado de antes (números de quadro, referências, ordem de exibição), e uma cópia que recomeça ali depois de outro vídeo pode sair com quadros trocados ou perdidos. O EternalFanEdit resolve assim:
1. a cópia da base **para** logo antes de um quadro-chave (sem os quadros B que dependem dele);
2. as cenas e as **pontes** viram um **bloco** recodificado (libx264/libx265 com os mesmos parâmetros da base: resolução, perfil, nível, cores, fps), com **outro número de SPS/PPS** (H.264) e terminando num quadro **IDR**, que zera o decodificador;
3. a base só **volta** num quadro-chave que passou no **pré-teste**: um IDR + a cópia da base a partir dali são decodificados de verdade e cada quadro tem de sair idêntico ao da base. O primeiro quadro-chave que passa é o ponto de volta (os quadros até ele viram ponte);
4. os conjuntos de parâmetros da base vão junto em cada quadro-chave copiado, e as partes são juntadas pelo `concat` do FFmpeg. No **AV1** é mais simples: um quadro-chave exibido zera todas as referências, e os arquivos AV1 (do YouTube, do libaom, do SVT) já trazem o cabeçalho de sequência (o "SPS" do AV1) dentro de cada quadro-chave. O bloco (libaom) começa e termina num quadro-chave com o cabeçalho dele, e o decodificador troca de cabeçalho na entrada do bloco e volta ao da base no quadro-chave da base, como o AV1 permite. Um quadro-chave da base sem o cabeçalho dentro só serve de volta se passar no pré-teste. No **VP9** também: todo quadro-chave renova as 8 referências e traz o tamanho, o perfil e as cores; o leitor de pacotes separa os "superquadros" (o libvpx junta o quadro de referência oculto, o alt-ref, com o quadro exibido seguinte num pacote só) e reconhece o quadro-chave exibido;
5. no fim, a conferência decodifica o arquivo final em volta de cada emenda e compara com a base.

### Áudio
As faixas da base são copiadas para um MKA temporário numa passada só (uma base MP4/MOV é lida direto). Toda leitura de som segue os horários do arquivo: um buraco nos horários (alguns milissegundos sem som, comum em capturas) vira silêncio do mesmo tamanho, como no player; o arredondamento de horários do Matroska (até 0,5 ms) não mexe em nada. Cada faixa da saída é montada amostra por amostra (inteiros de 32 bits) a partir da base e das fontes (com a correção de velocidade, o ganho e a correção de sincronia da fonte), com cruzamentos de 8 ms nas emendas, e gravada em FLAC (16 ou 24 bits, como a base; 24 bits para faixas com perdas, para não perder nada da decodificação).

---

## Limitações e dicas

- **Imagem do vídeo final:** a medida não adivinha a proporção "certa" de uma captura: ela diz quanto cortar ou ajustar para chegar ao 4:3 e só deixa fazer dentro dos limites (10% de corte, 3% de ajuste). Confira o resultado num trecho antes de gerar um filme inteiro.
- **Bases H.264 e HEVC** (quase todos os Blu-ray e UHD), **AV1 e VP9** (vídeos do YouTube, WebM) e **MPEG-2** (TV, DVD, capturas `.mpeg`; 1.5). Bases VC-1 não podem ser emendadas sem recodificar tudo.
- **Qualidade pelo EternalQuality:** a comparação leva uns 30 a 60 s por fonte (num trecho de 3 min em SD). Ela compara só a imagem; o som das partes a mais é o da fonte (com o volume igualado ao da base). Se a fonte não tiver um trecho casado de pelo menos 8 s com a base, não dá para comparar, e ela fica por cima como antes.
- **Base AV1 ou VP9 sem perda** deixa as cenas bem maiores que o resto (o clipe do YouTube tem uns 0,5 Mbit/s; uma cena sem perda em 480p, uns 20 Mbit/s). Para um arquivo menor, use **Quase sem perda** (AV1 CRF 4) na janela de gerar. Numa base AV1 HDR, as cenas levam as cores HDR no cabeçalho, mas não os metadados de brilho (HDR10) que alguns arquivos têm.
- **Sem perda numa base H.264** é a perda mínima (1 ou 2 níveis em 255), não o lossless exato: o motivo está em *Qualidade das cenas*. O arquivo fica bem maior que com CRF; para tocar numa TV ou num stick, use **Quase sem perda e compatível**.
- **Imagem igual à da base** precisa de quadros iguais para comparar: se a análise não conseguir (o registro avisa), a fonte fica com a proporção dela; confira nas emendas e, se a imagem pular, ajuste à mão.
- **Proporção incerta:** numa fonte só com cenas escuras ou fades, ou quando a imagem enche o quadro e não há quadros iguais aos da base para comparar, a medida fica incerta (aviso em amarelo no inspetor). Confira a cena na imagem das emendas e, se precisar, use **Ajustar à mão**.
- **Dolby Vision**: a camada de melhoria (RPU) não existe nas cenas inseridas; a imagem HDR10 continua certa.
- **Atmos/DTS:X**: as faixas são montadas a partir do áudio decodificado (7.1); os metadados de objetos não passam para o FLAC.
- **Faixas com perdas da base** (AC3, DTS, AAC, Opus) viram FLAC com o áudio decodificado, sem nenhuma perda a mais (o arquivo fica maior). Numa faixa AAC, Opus ou Vorbis, a conferência aceita o ruído que o próprio decodificador gera (no AAC, o PNS sai um pouco diferente conforme o ponto em que a leitura começa): a correlação tem de passar de 0,99, com o mesmo nível e sem deslocamento.
- **Formato da fonte por cima:** a linha do tempo só pode ter pedaços da base e dessa fonte (com cenas de outras fontes, use o formato da base); as legendas que saem são as da fonte; o vídeo da fonte precisa ser H.264, HEVC, AV1 ou VP9 (para ser copiado). Se a fonte rodar mais de 0,5% mais rápida ou mais devagar que a base, os pedaços dela são copiados na velocidade dela e a duração final muda um pouco (o registro avisa).
- **Base entrelaçada** (1080i, comum em shows e séries antigas): as cenas e as pontes das emendas são gravadas como progressivas. O EternalFanEdit é feito para filmes em 1080p e 2160p.
- **Sincronia pela imagem:** precisa que as duas cópias tenham as **mesmas imagens** (a mesma filmagem; cor, nitidez e tamanho podem mudar). Imagens paradas por muito tempo ou cenas quase iguais podem casar no lugar errado: confira na faixa da fonte e na prévia. As cenas extras e as versões diferentes não são procuradas pela imagem (só por cima e completando a base).
- Se a análise não achar nada, confira se as **faixas de sincronia** são do mesmo idioma (aba Arquivos ▸ Ajustes da análise da fonte escolhida) e se é mesmo o mesmo filme. Fontes muito curtas (só a cena) não têm o que casar com a base: use **Inserir cena manualmente**.
- A verificação garante a decodificação idêntica no decodificador do FFmpeg (usado por VLC, mpv, Kodi, Jellyfin, Plex e MPC/LAV). Alguns aparelhos com decodificador próprio podem se comportar diferente nas emendas; se notar algo, relate.

---

## Arquivos

| Arquivo | O que é |
|---|---|
| `EternalFanEdit_gui.py` | A janela |
| `EternalFanEdit_core.py` | FFmpeg, sondagem, pacotes, projeto (linha do tempo) |
| `EternalFanEdit_sinc.py` | Análise: sincronia, velocidade, cenas extras |
| `EternalFanEdit_visual.py` | Sincronia pela imagem (1.6): miniaturas, caminho quadro a quadro, trechos |
| `EternalFanEdit_ordem.py` | Reordenar e esticar cenas (1.9): lugares, trocas, juntar, encaixe e aplicar na linha do tempo |
| `EternalFanEdit_cores.py` | Base parecida com a fonte (1.8): curvas de cor, mistura de canais e nitidez medidas nos quadros iguais |
| `EternalFanEdit_imagem.py` | Enquadramento, entrelaçamento, cores (e o tone mapping das imagens HDR na tela) |
| `EternalFanEdit_aspecto.py` | Proporção: área útil (barras, bordas de VHS), proporção real, diagnóstico e correção sem distorcer |
| `EternalFanEdit_linha.py` | A linha do tempo: miniaturas, desenho do som, faixas das fontes, análise ao vivo |
| `EternalFanEdit_render.py` | Geração: plano das emendas, pré-teste, blocos (qualidade), áudio, legendas, conferência, prévia |
| `EternalFanEdit_qualidade.py` | Ponte com o EternalQuality: acha o programa, compara a imagem, lê relatórios, decide o papel de cada fonte |
| `Iniciar_EternalFanEdit.bat` | Abre o programa (instala o que falta na primeira vez) |
| `Gerar_EXE.bat`, `EternalFanEdit.spec` | Geram o programa independente |
| `tests/` | Testes automáticos (`python -m unittest discover -s tests -t .`) |

---

## Licença e créditos

Licença **MIT** (veja `LICENSE`). Criado por **Moguel0818**; código escrito com auxílio de IA (Claude, da Anthropic). Veja `CREDITS.md`.
