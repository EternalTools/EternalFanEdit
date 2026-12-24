# Novidades / Changelog

## 1.11.1

**Português**

Som LPCM de DVD e Blu-ray na base (prevenção, achada no EternalQuality com o DVD a-ha 2010).

- **Cópia do som da base:** numa base VOB/M2TS o som era copiado para um MKA, e o MKA não aceita o LPCM do disco (`pcm_dvd`, `pcm_bluray`): parava com "No wav codec tag found". Agora esse som é lido direto da base, como já era num MP4.
- **Sem pulos no LPCM do DVD:** no LPCM de 20/24 bits os blocos de amostras ficam divididos entre pacotes, e o FFmpeg só decodifica certo a partir do começo do fluxo (um pulo no meio sai como ruído). A montagem, a conferência e as fontes com `pcm_dvd` sempre leem do começo (PCM decodifica rápido).
- **Leitura seguida do LPCM do DVD:** o horário de cada pacote marca o 1º quadro de LPCM que começa nele (1/600 s), e não a 1ª amostra do pacote; seguir cada horário punha e tirava amostras. Esse som agora é lido pela contagem das amostras (buracos de verdade, acima de 0,1 s, ainda viram silêncio). Antes, numa base de DVD com LPCM, a análise via um "som 30 ms atrasado" que não existia. O cache do som da análise é lido de novo uma vez.
- Testes: `tests/test_lpcm.py`: base VOB com LPCM de 16 bits estéreo e de 24 bits mono, um remux por cima, cada bipe junto do clarão dele (menos de 1 ms).
- Limite que já existia e continua (não é do LPCM; acontece igual com AC3): numa base VOB/M2TS crua, algumas emendas de vídeo não saem idênticas na conferência. A base recomendada continua sendo um MKV (remux).

**English**

- DVD/Blu-ray LPCM in the base: no longer copied to an MKA (which can't hold it); read directly from the base, always from the start for `pcm_dvd` (20/24-bit DVD LPCM decoded from the middle turns into noise), and by sample count (DVD LPCM packet timestamps point at the first LPCM frame, jittering up to 1.67 ms). The analysis no longer sees a false 30 ms delay on DVD bases with LPCM.

## 1.11

**Português**

- **Interface em inglês.** O programa inteiro (janelas, avisos, registro e relatórios) agora existe em português e inglês. A escolha fica em **Opções** e vale para todas as ferramentas EternalTools; na primeira vez, segue o idioma do Windows. O EternalDub e o EternalSite continuam com a opção deles.

**English**

- **English interface.** The whole program (windows, messages, log and reports) is now available in Portuguese and English. The choice is in **Options** and applies to all EternalTools; the first time, it follows the Windows language. EternalDub and EternalSite keep their own option.

## 1.10.1

**Português**

- **Interface com texto mínimo (22/12/2026):** rótulos de 1 ou 2 palavras; explicações, codecs e regras aparecem ao parar o mouse (e no leitor de tela). Nada mudou no funcionamento.
- **Juntar** em *Reordenar e esticar cenas* agora também funciona quando há **até 3 quadros da base** entre os dois lugares (a busca deixa 1 quadro da base entre dois pedaços do mesmo plano quando a referência tem ali um quadro repetido). O lugar juntado cobre esses quadros também. Com tela preta entre os dois, continua sem juntar.
  - É o que conserta o **"rebobinar"** que a referência tem e o clipe original não: no Telepath, os lugares 0:36,77, 0:39,03 e 0:39,40 (o rebobinar) viram um lugar só, com o plano do clipe tocando uma vez até o fim (0:42,34 → 0:45,46) a 0,98×, e depois a tela preta. O mesmo em 2:02,63.
- Teste: dois lugares com 2 quadros da base entre eles se juntam num lugar que cobre os dois quadros; o tempo do filme não muda.

**English**

- **Minimal-text interface (Dec 22, 2026):** one- or two-word labels; explanations, codecs and rules show on hover (and in screen readers). Behavior is unchanged.
- *Merge* in *Reorder and stretch scenes* also works across up to 3 non-flat base frames between two slots (absorbed into the merged slot). Fixes the "rewind" added by the reference edit.

## 1.10

**Português**

- **Ver e tocar o lugar escolhido em *Reordenar e esticar cenas*, com o antes e o depois.** Em cima da lista, três imagens sincronizadas do mesmo trecho do filme:
  - **Referência (a base):** o que a base tem ali (sem a fonte);
  - **Antes (como está):** a linha do tempo como está agora;
  - **Depois (com as mudanças):** a **simulação** do que vai ficar se você aplicar (juntar, trocar, esticar, outro trecho, base aqui), feita numa cópia do projeto. Quando nada mudou naquele trecho, ela diz "igual".
  - **▶ Tocar** (Espaço), **◀ quadro / quadro ▶** (Ctrl+← / Ctrl+→), **⏮ / ⏭** (começo e fim do lugar, Home/End), a **barra do trecho** (o lugar em laranja, as emendas dos outros lugares marcadas; clique ou arraste para ir) e **Repetir**. Com **um pouco antes e depois** do lugar (só o lugar, 0,5 s, 1 s ou 2 s) para ver as emendas. O tempo, o quadro e onde você está ("no lugar (51 de 105)", "0,3 s antes do lugar") aparecem ao lado. O som é o do filme.
  - Feito pelo mesmo caminho do vídeo final (enquadramento, pontes, troca suave), **sem perda** (H.264 qp 0, redimensionado em lanczos), e os quadros ficam inteiros na memória: tocar, voltar e andar quadro a quadro é instantâneo e exato. As três prévias são preparadas **ao mesmo tempo** (até 3 de uma vez, pelos núcleos do computador); mudar alguma coisa refaz só o *Depois*. Um pedido novo cancela o que ainda não terminou.
- Testes: a simulação da janela mostra o mesmo que o vídeo final gerado com as mudanças (quadro a quadro).

**English**

- **Watch the selected slot in *Reorder and stretch scenes*, before and after:** three synced views of the same stretch (reference/base, current timeline, and a simulation of the pending changes on a copy of the project), with play, frame stepping, a scrub bar with the slot highlighted, loop and 0–2 s of context. Rendered losslessly through the same path as the final video, all three in parallel, frames kept in memory.

## 1.9

**Português**

- **Reordenar e esticar cenas** (*Editar → Reordenar e esticar cenas…*, Ctrl+R, o botão na barra da linha do tempo ou o botão direito num pedaço "por cima"). Para consertar o **efeito de repetição**: em alguns lugares a sincronia pela imagem põe o mesmo plano da fonte duas vezes seguidas (a referência tem ali um plano mais longo ou outro parecido, e a busca casa os dois pedaços com o mesmo trecho). Agora dá para arrumar a ordem na mão:
  - Cada linha é um **lugar** do filme (o tempo dele no filme não muda) com a **cena da fonte** que toca nele, com a miniatura da referência (o que a base mostra ali) e a da cena. Os intervalos de tela preta (e de base) entre as cenas aparecem como separadores.
  - **Subir / descer a cena**, **trocar as duas escolhidas**, **juntar com o de baixo** (dois lugares emendados viram um; se forem o mesmo plano repetido, fica o plano inteiro, esticado para durar os dois), **mudar o trecho da fonte** (começo e fim) e **deixar a base aqui**.
  - **Encaixe** de cada lugar: **Esticar para caber** (padrão: a cena fica mais lenta, ou mais rápida, para durar exatamente o lugar; o tempo do filme e o que vem depois ficam iguais) ou **Velocidade normal** (a velocidade do arquivo da fonte; mais longa, termina no fim do lugar; mais curta, o resto do lugar fica com a base).
  - **⚠** marca o lugar que repete a imagem de um lugar logo antes (até 1 s de distância), e **Próxima repetição** vai até ele. Escolher uma linha leva a agulha até o lugar.
  - **Aplicar** põe tudo na linha do tempo (Ctrl+Z desfaz). Os lugares mudados ficam como estão: a análise não os refaz (nem ao analisar de novo). **Voltar tudo ao da análise** desfaz tudo da fonte; um pedaço mudado também volta sozinho pelo botão direito ou por "Remover o escolhido".
  - O som não muda: os lugares continuam com os mesmos quadros da base, e o som da base segue sem pulo. Uma cena esticada é recodificada (no formato da fonte também); as outras continuam copiadas sem perda.
- No Telepath a janela acha 6 lugares repetindo a imagem; por exemplo 0:21,20–0:24,70 tinha o mesmo plano (0:28,1–0:30,2 do clipe) duas vezes seguidas: juntando, o plano fica inteiro em 3,5 s (0,61×).
- Testes: troca de duas cenas (esticadas para o lugar novo), um trecho mais curto na velocidade normal (o resto fica com a base) e dois lugares juntados; quadro a quadro, nos dois formatos, a cena certa no tempo certo, a conferência passa e as mudanças continuam depois de refazer as fontes por cima.

**English**

- **Reorder and stretch scenes** (Edit menu, Ctrl+R): fixes the *repetition effect* (the picture sync placing the same source shot twice in a row). Each row is a fixed slot of the film with the source scene playing in it; move scenes up/down, swap two, merge two adjacent slots, change the source range, or leave the base. Fit: stretch to the slot length (slower/faster; the film timing does not change) or normal speed. ⚠ marks repeats. Edited slots are kept when the overlay is rebuilt; "Back to the analysis" undoes them.

## 1.8.2

**Português**

- **Mais espaço para os *Ajustes da análise da fonte escolhida*.** Com os ajustes abertos, a parte de cima encolhe e a altura que sobra vai para eles:
  - o cartão da base fica baixo (miniatura pequena, nome e formato em duas linhas);
  - as fontes viram cartões baixos, com a miniatura do lado do nome, do formato e do estado da análise; aparecem até 2, as outras rolam.
  - Fechando os ajustes, os cartões grandes voltam.
- O autoteste confere que, com os ajustes abertos, eles ficam com mais altura que a lista de fontes, e que os cartões baixos são desenhados sem erro.

**English**

- **More room for the source analysis settings:** while they are open, the base card and the source cards switch to a compact layout (small thumbnail beside the text; up to 2 sources visible), and the freed height goes to the settings.

## 1.8.1

**Português**

- **Correção: a coluna da esquerda quebrava em tela cheia** com os *Ajustes da análise da fonte escolhida* abertos. Quando não cabia tudo na altura, as linhas dos ajustes eram espremidas umas por cima das outras (só se via o pé das letras), a lista de fontes encolhia até cortar o cartão e o texto do cartão da base saía cortado. Em outras alturas os ajustes empurravam a linha do tempo para fora da janela.
  - Os ajustes agora ficam numa área com **barra de rolagem**: o que não cabe rola, nada é espremido.
  - A lista de fontes mostra sempre pelo menos um cartão inteiro.
  - O cartão da base cresce com o texto (nome do arquivo em várias linhas) e não é cortado.
- O autoteste abre os ajustes numa janela grande e numa baixa e confere que nada fica por cima de nada.

**English**

- **Fix: the left column broke in a maximized window** with the source analysis settings open (rows squeezed on top of each other, the source list and the base card clipped). The settings now scroll; the source list always shows a whole card; the base card grows with its text. The self-test checks it.

## 1.8

**Português**

- **Troca suave entre a fonte e a base no meio de uma cena.** Numa fonte sincronizada pela imagem, quando a fonte não tem uns quadros (começo de cena que no clipe é tela preta, um pedaço que ela não mostra) a imagem volta para a da base no meio da cena, e a troca de qualidade e de cor (a base mais borrada, lavada e quente; a fonte nítida e saturada) aparecia de uma vez, num corte seco. Agora, nessas trocas, a imagem da fonte entra e sai aos poucos sobre a da base, no mesmo momento, durante 0,5 s (curva suave). O enquadramento das duas já batia (medido no Telepath: escala 0,99–1,02, sem deslocamento); o que se via era a diferença de aparência.
  - Só nas trocas dentro da mesma cena. Nos cortes de cena e junto de tela lisa (preta, branca) a troca continua seca, porque ali a imagem já muda toda.
  - A mistura fica nos quadros da fonte perto da troca: o pedaço da base continua inteiro, e o meio da cena continua com a imagem da fonte pura. No formato da fonte, o meio continua copiado sem recodificar; só os quadros da mistura são recodificados.
  - Em *Ajustes da análise*: **Troca na mesma cena**: Suave (0,5 s), Suave longa (1 s), Suave curta (0,25 s) ou Seca (corte), como era até a 1.7.1. Trocar isso não refaz a análise.
  - **Precisa da análise da 1.8**: a análise agora guarda onde a base tem cortes de cena. Numa fonte analisada numa versão antiga, analise de novo (~20 s) para as trocas suaves aparecerem.
- **Base parecida com a fonte (cores e nitidez), no formato da fonte.** Quando o vídeo final sai no formato da fonte, os pedaços que vêm da base já são recodificados nesse formato; agora eles saem com as cores e a nitidez aproximadas das da fonte, para a diferença entre as duas aparecer menos. **Sem IA e sem nada inventado**: só filtros comuns do FFmpeg, medidos nos quadros em que base e fonte mostram o mesmo momento (até 16, nos trechos casados):
  - **Cores**: uma curva por canal (R, G, B), levando a distribuição dos valores da base à da fonte (brilho, contraste, o "lavado", o tom quente/frio), sempre crescente; e uma mistura de canais 3×3 (saturação), pelos mínimos quadrados, presa perto da identidade e sem os pixels que não batem (movimento). No FFmpeg: `curves` + `colorchannelmixer`.
  - **Nitidez**: o detalhe é medido em 5 faixas, do mais fino ao médio, na base e na fonte; a base ganha uma máscara de nitidez (realça as bordas que já existem) com a largura e a força que deixam cada faixa o mais perto de 95% da da fonte, com limite para não realçar ruído. No FFmpeg: borrado gaussiano com `convolution` + `blend` (grainextract/grainmerge), em 16 bits, só no brilho. (O `unsharp` do FFmpeg não serve aqui: ele trabalha com inteiros e, numa imagem macia, arredonda o realce para quase nada, seja qual for a força.)
  - Tudo em 16 bits até o fim do ajuste, para não somar ruído de arredondamento.
  - Em *Ajustes da análise*: **Base parecida com a fonte**: Cores e nitidez (padrão), Só cores, ou Não (como está). A medida leva uns 15 a 20 s, uma vez (fica guardada na análise da fonte e vai junto quando o projeto é salvo; é refeita se a fonte for analisada de novo ou o formato mudar). O registro diz o que foi ajustado e quanto aproximou.
  - No formato da base nada muda: a base continua copiada sem perda.
  - No Telepath: as cores já eram parecidas (diferença média de 2,4 níveis em 255, para 2,2); a nitidez é o que mais muda: o detalhe médio da referência sobe de 69% para ~94% do do clipe.
- O autoteste confere o filtro novo no FFmpeg instalado.
- Testes: a mesma "referência" sintética com a fonte cobrindo só o meio de uma cena; a imagem passa de uma para a outra aos poucos nas duas pontas, nos dois formatos, e a conferência passa. A base sintética (borrada) sai mais parecida com a fonte nos quadros iguais; o filtro do FFmpeg faz o que a conta prevê (`tests/test_cores.py`).

**English**

- **Soft quality switch inside a shot.** With picture-sync, where the source lacks some frames and the picture goes back to the base mid-shot, the source now cross-fades over the base (same moment) for 0.5 s instead of switching abruptly. Scene cuts and flat frames stay hard cuts. Option *Switch within a shot*: soft 0.5 s / 1 s / 0.25 s or hard. Needs a 1.8 analysis (re-analyze old sources).
- **Base matched to the source (colors and sharpness), in the source's format.** Re-encoded base pieces get per-channel curves + a 3×3 channel mix (colors) and a measured Gaussian sharpening mask (16-bit `convolution` + `blend`), fitted on matching frames. No AI, nothing invented. Option *Base parecida com a fonte*: colors and sharpness / colors only / off.

## 1.7.1

**Português**

- **Correção: erro ao terminar a análise pela imagem** ("UnboundLocalError: cannot access local variable 'cor_e'"). O cartão de uma fonte sincronizada pela imagem (na lista de fontes, à esquerda) não tinha a cor do texto do estado, e o desenho do cartão falhava assim que a análise acabava. A análise em si terminava certa; só a tela dava o erro. O problema existia desde a 1.6.
- O autoteste (`--autoteste`, também no .exe) agora desenha os cartões das fontes nos três estados (sem análise, pelo som, pela imagem) e falha se o desenho der erro.

**English**

- **Fix: error right after a picture-sync analysis** (`cor_e` unbound while painting the source card). The self-test now paints the source cards in all states.

## 1.7

**Português**

- **Sincronia pela imagem: quadros iguais mais bem achados** (para a qualidade não trocar do nada no meio de uma cena). Três situações que a 1.6 deixava com a imagem da base:
  - **Cena reenquadrada pela edição.** A base pode ter ampliado ou deslocado uma cena (no Telepath, uma cena inteira de 4 s, que aparece 2 vezes, estava 3% para o lado; semelhança 0,85, abaixo do limiar). O que não casou é procurado de novo na fonte ampliada (1,00 / 1,06 / 1,12) e deslocada (−3% / 0 / +3% na horizontal e na vertical): 27 jeitos. As assinaturas agora saem de uma captura de 96×54 (o cache da 1.6 é refeito uma vez). O enquadramento da fonte continua medido só nos trechos que a edição não mexeu.
  - **De trás para frente.** A edição pode tocar um pedaço ao contrário (o "vai e volta": no Telepath, a cena vai até o fim e volta 1,7× mais rápido). As pontas dos pedaços são seguidas também para trás na fonte, e os quadros sem par cujo melhor quadro da fonte vai voltando viram trechos ao contrário (velocidade negativa). Na saída, a cena "por cima" é tocada de trás para frente (filtro `reverse`, pelos horários de verdade).
  - **A cena inteira.** Cada trecho casado é esticado para os lados na mesma reta (mesmo deslocamento e velocidade) enquanto a cena continua (sem corte na base nem na fonte) e o quadro ainda é parecido (0,85): sem trocar de qualidade por uns quadros com desfoque de movimento ou um efeito da edição.
- No Telepath: de 3.281 para 3.547 quadros da referência com a imagem do clipe (as partes que continuam com a imagem da referência são imagens que o clipe não tem: começos de cena que no clipe são tela preta, cenas que não existem nele). Análise: ~20 s.
- **Correção: pontes da base fora do lugar quando o vídeo da base não começa no zero** (armadilha 22 do FFmpeg). Os MKV do YouTube costumam começar em 0,067 s (o clipe 1080p do Telepath começa assim). Com `-copyts`, o FFmpeg soma esse começo ao `-ss`, e os quadros da base recodificados nas emendas (as "pontes") saíam 2 quadros adiantados. No formato da fonte do Telepath, isso punha quadros PRETOS (de depois do corte da cena no clipe) onde a referência ainda tem imagem, e a imagem pulava 2 quadros nas emendas. A conferência não pegava, porque calculava as pontes do mesmo jeito. Agora o quadro é escolhido pelo horário (`trim=start`), com o `-ss` só para chegar perto. Vale para qualquer base que não comece no zero, também no formato da base.
- **Correção: um trecho achado pela imagem não passa mais do fim da cena.** A reta de um trecho com velocidade (1,05×) ia 1 quadro além do último quadro casado e punha um quadro preto da fonte na saída. As pontas de cada trecho são aparadas até o quadro da reta existir no pedaço casado e ser parecido.
- A faixa da fonte e o inspetor mostram quantos trechos são de trás para frente ou reenquadrados.
- Testes: a "referência" sintética ganhou uma cena de trás para frente e uma ampliada 1,06× e deslocada 3%; a análise acha as duas no quadro certo e o vídeo final mostra a imagem da fonte do momento certo nos dois formatos.

**English**

- **Fix: base bridges were off by the file's start time** (FFmpeg adds the start time to `-ss` with `-copyts`): frames are now picked by timestamp (`trim=start`). Visual-sync segments no longer run past the matched frames.
- **Visual sync finds more matching frames.** Re-framed shots (zoomed/shifted by the edit) are searched again against 27 zoom/shift variants of the source (from a new 96×54 capture); reversed passages (the edit plays the footage backwards) are followed and rendered with `reverse` (negative speed); matched segments are extended to the whole shot along the same line while frames stay similar (0.85) and no cut is crossed.

## 1.6.1

**Português**

- **Correção: cores das cenas recodificadas no FFmpeg 7.1 em diante** (o FFmpeg 9 do Windows). Desde a 1.5.1, cada peça entra no codificador como quadros crus, que não levam a marca de cor. Com a cor da base no codificador (`-colorspace bt709` etc.), o FFmpeg novo passou a CONVERTER esses quadros sem marca (tratados como BT.601) para BT.709: as cenas e pontes saíam com as cores um pouco trocadas (até 11 níveis em 255; só as telas pretas ficavam idênticas). A conferência pegou ("diferença máxima de 11 em 255, pior quadro com 36,1 dB") e o arquivo ficou como `.parcial.mkv`. Agora os quadros crus são marcados com as cores da base (`setparams`, sem mexer em nenhum pixel) antes do codificador, e nada é convertido. No FFmpeg 6.1 nada muda.
- Teste novo: quadros crus marcados e codificados sem perda saem idênticos.

**English**

- **Fix: colours of re-encoded scenes on FFmpeg 7.1+.** Raw frames piped into the encoder (since 1.5.1) carry no colour tags; with the base's `-colorspace`/`-color_range` on the encoder, FFmpeg 7.1+ converted them (as BT.601) to the base's matrix. The raw frames are now tagged with the base's colours (`setparams`) so nothing is converted.

## 1.6

**Português**

- **Sincronia pela imagem.** Uma fonte agora pode ser encaixada na base pela **imagem**, quadro a quadro, e não só pelo som. Serve para o **mesmo videoclipe com outra música** (ex.: o clipe em 1080p com o som errado por cima de uma "referência" com a música certa), uma **edição diferente** do mesmo material (cenas fora de ordem, repetidas, aceleradas ou mais lentas, telas pretas no meio) ou uma fonte **sem som**.
  - Em **Ajustes da análise da fonte escolhida ▸ Sincronizar pela**: **Som** (o padrão) ou **Imagem**. No Som, se o som da fonte não tiver nada a ver com o da base, a análise passa **sozinha** para a imagem (o registro avisa). Uma fonte sem som já entra pela imagem.
  - Como funciona: cada quadro (a área útil, sem barras) vira uma miniatura cinza de 48×27; o programa procura, para cada quadro da base, o quadro da fonte do mesmo momento, seguindo o caminho mais coerente (programação dinâmica: anda junto, pode pular para outra cena, ou "nenhum" quando a fonte não tem aquela imagem). Quadros repetidos (filmagem com menos quadros por segundo) não quebram o caminho. Cada pedaço seguido vira um trecho; uma cena que a edição acelerou ganha a velocidade dela. Cada quadro do trecho tem de valer por si (parecido, mesmo brilho): um fade, um flash ou um quadro de corte que só um dos dois tem fica com a base. Telas pretas ficam com a base (preto é preto). No clipe do Telepath (3 min, 5.553 × 2.772 quadros), leva uns 20 s.
  - Por cima, **só a imagem** da fonte entra: o **som continua sempre o da base**, inteiro, sem emendas. No formato da fonte também: o som do arquivo final é o da base original do começo ao fim.
  - **Formato da fonte com quadros por segundo diferentes** (base a 30, fonte a 29,97): cada pedaço começa no quadro mais perto de onde ele começava no filme original, contado desde o começo (e não somando a duração arredondada de cada pedaço): com dezenas de pedaços curtos, a imagem não escorrega do som. Pedaços acelerados são recodificados da própria fonte na velocidade certa.
  - A faixa da fonte na linha do tempo e o EternalQuality usam a velocidade de cada trecho.
- Testes novos (`tests/test_visual.py`): uma "referência" feita de 6 cenas, fora de ordem, com uma repetida, uma acelerada 25%, uma tela preta e um trecho que a fonte não tem, a 30 q/s, borrada e com outra música; a análise pelo som passa sozinha para a imagem, os trechos caem no quadro certo, e nos dois formatos a imagem é a da fonte e o som é o da base, no lugar.

**English**

- **Visual sync.** A source can now be matched to the base by picture (frame by frame), not only by sound: the same music video with a different song, a re-edit of the same footage (shots reordered, repeated, sped up, black flashes) or a source without audio. "Sync by: Sound / Picture" in the source's analysis settings; with Sound, a source whose audio has nothing to do with the base's falls back to picture automatically. 48×27 grey fingerprints of the active area, a dynamic-programming path (follow / jump / none) robust to duplicated frames, per-segment speed, per-frame validation (fades, flashes and black frames stay with the base). Overlays from a picture-synced source replace only the picture: the audio is always the base's, continuous. In the source's output format, piece boundaries are placed cumulatively (no drift with different frame rates) and the audio is the original base's, end to end.

## 1.5.1

**Português**

- **Conserto: a gravação travava no FFmpeg 7 em diante.** Um bloco recodificado (uma cena + os quadros de ponte da base, de arquivos diferentes) ia num FFmpeg só, com uma entrada por peça e o filtro concat. No FFmpeg multitarefa (7, 8, 9) esse grafo pode parar de vez na troca de uma entrada para a outra: no show do Michael Jackson (FFmpeg 9.0.2), a cena de 11 min da cópia 1080p foi gravada inteira e o FFmpeg ficou parado para sempre (0% de processador) na hora de passar para os 9 quadros de ponte da NNN. Agora cada peça é decodificada por um FFmpeg próprio, uma depois da outra, soltando quadros crus no formato da base, e um único codificador lê tudo pela entrada padrão (`gravar_bloco`). A conferência dos blocos e a prévia com várias peças usam o mesmo caminho. Se uma peça der menos quadros que o esperado, a gravação para com o erro (em vez de deslocar o resto).
- No MPEG-2, a lista "Qualidade das cenas" tinha duas opções que davam o mesmo; a segunda sumiu.

**English**

- **Fix: rendering could hang forever on FFmpeg 7+** (multi-input `concat` graph stalls when switching inputs). Each block piece is now decoded by its own FFmpeg process and piped raw, in order, into a single encoder; block verification and multi-piece previews use the same path.

## 1.5

**Português**

- **MPEG-2 sem perda (TV, DVD, capturas `.mpeg`).** Um vídeo MPEG-2 agora pode ser a base, ou o formato do vídeo final quando é a fonte "por cima" (o caso do show do Michael Jackson: a gravação NNN, 720×480 entrelaçada, por cima de uma cópia "1080p" ampliada). Os quadros do MPEG-2 são copiados sem recodificar; só as pontes nas emendas e os pedaços da outra cópia são gravados em MPEG-2, com quantizador 1 (~50 dB: o MPEG-2 não tem modo sem perda), entrelaçados campo por campo como o original, num GOP fechado só de quadros I e P. A cópia volta num quadro I com o cabeçalho de sequência (as matrizes de quantização do original), aprovado no pré-teste, mesmo em GOP aberto (o comum na TV).
  - Antes, "Como a Fonte 1" aparecia na lista mesmo para uma fonte MPEG-2 e dava erro ao gerar. Agora a lista só mostra os formatos que o programa copia sem perda.
  - Conserto no pré-teste das voltas: o quadro de teste agora tem a mesma proporção de pixel (e ordem dos campos) dos blocos de verdade. No MPEG-2, outra proporção fazia o decodificador recomeçar e perder um quadro, e todas as voltas eram recusadas.
  - A marca de ordem dos campos do MKV final é a do original (o mpeg2video do FFmpeg marcaria "tb").
- **A barra de progresso anda dentro de uma parte longa.** Ela seguia o horário de saída do FFmpeg, que fica parado enquanto o codificador segura quadros (x264 lento); agora conta os quadros já gravados.
- Testes novos (`tests/test_mpeg2.py`): cabeçalhos MPEG-2, parâmetros e o caso do usuário de ponta a ponta (base H.264 a 30 fps + TV MPEG-2 entrelaçada com GOP aberto, quadros B e AC3, vídeo final no formato da TV): os quadros da TV saem idênticos e em ordem, a conferência passa e cada bipe cai junto do clarão.

**English**

- **Lossless MPEG-2** (TV, DVD, `.mpeg` captures) as base or as the output format of an "on top" source: MPEG-2 frames are stream-copied; bridges and other-source pieces are encoded as MPEG-2 quantizer 1 (~50 dB), interlaced like the original, closed I/P GOP; copy resumes at an I-frame with sequence header (pre-tested, open GOPs fine). The output-format list now only offers stream-copyable sources. Pre-test clip now matches the blocks' SAR/field order. Progress bar counts encoded frames during long parts.

## 1.4.2

**Português**

- **Cortar dentro de uma cena inserida.** Marcar com **I** e **O** e cortar (**Ctrl+X**) agora funciona também dentro de uma cena que veio de uma fonte (uma cena extra, uma versão diferente, um pedaço antes do começo ou depois do fim): a cena é aparada ou dividida em duas, no quadro exato. Antes só dava para cortar a base. Um trecho marcado que pega base e cena ao mesmo tempo corta as duas.
- **Uma cena nunca passa do fim da fonte.** Uma análise feita num arquivo com horários quebrados podia achar uma "cena extra" de 95 minutos que ia além do fim do vídeo; o visor ficava parado no último quadro. Agora a cena é aparada no último quadro da fonte (o registro avisa), e uma cena que começaria depois do fim é ignorada.

**English**

- **Cut inside inserted scenes**: I/O + Ctrl+X now trims or splits scenes taken from a source (frame-exact), not only the base.
- **Scenes never run past the source end**: a scene found beyond the source's last frame (broken timestamps) is clamped (with a log warning) or dropped.

## 1.4.1

**Português**

- **Correção: versão diferente com a fonte por cima deixava o filme mais longo e com trechos repetidos.**
  - O que acontecia (no show do Michael Jackson, de 4 h): marcar três "Versão diferente" fez o filme passar de 4:09:54 para 4:10:47; desmarcar uma delas fez ele crescer mais 1 min, em vez de voltar.
  - A causa: dois trechos casados pela análise podiam cobrir o mesmo pedaço da base (os trechos são medidos em janelas de 8 s e passam um pouco do ponto, principalmente em volta de uma versão diferente). A fonte por cima trocava esse pedaço duas vezes, e o pedaço saía repetido. Quando a troca não achava base nenhuma no intervalo, a cena ia para o fim do filme.
  - Agora cada pedaço da base é trocado uma vez só, e marcar uma versão muda a duração só pela diferença entre as duas versões. Desmarcar volta exatamente ao que era, quantas vezes for.
  - Um projeto salvo pela 1.4 com trechos repetidos é consertado sozinho ao abrir (o registro diz quanto saiu).
  - Ao marcar ou desmarcar uma cena, o registro mostra quanto a duração do filme mudou.
- **Comparar as versões (novo).** Numa "Versão diferente" (ou começo/final diferente), o botão **Comparar as versões (base × fonte)...** embaixo da lista de cenas, ou um duplo clique na cena, abre as duas versões lado a lado, na **mesma minutagem**: 0:00 é onde a base e a fonte começam a ser diferentes.
  - **Em vídeo:** as duas tocam juntas, com 2 s antes e depois para ver as emendas; em **Ouvir** você escolhe o som de qual delas; a barra mexe nas duas ao mesmo tempo.
  - **Em imagens:** uma tira com 7 quadros de cada versão nos mesmos pontos (2 s antes, começo, 25%, 50%, 75%, fim, 2 s depois).
  - Cada versão aparece como vai sair no filme (mesmo enquadramento, mesmas emendas, mesmo som), sem mexer no projeto.
  - Os botões **Manter a base** e **Usar a versão da fonte** escolhem qual fica.
- Testes novos (6): a fonte por cima não muda a duração com trechos que se sobrepõem; cada quadro da base uma vez só; marcar e desmarcar 5 vezes sem acumular; troca sem base não vai para o fim; conserto de projeto da 1.4; as duas versões sem mexer no projeto; as duas prévias de verdade, alinhadas pelo começo da versão.

**English**

- **Fix: a different version with the source on top made the movie longer, with repeated stretches.** Two matched stretches could cover the same piece of the base, and the on-top source replaced it twice; a replacement with no base left in its range went to the end of the movie. Each base piece is now replaced once; ticking a version changes the length only by the difference between the two versions, and unticking restores it exactly. Projects saved by 1.4 are repaired on open. The log shows how much the movie length changed.
- **Compare versions (new):** for a "different version", the **Comparar as versões (base × fonte)...** button under the scene list (or a double click) shows both versions side by side at the **same timecode** (0:00 = where base and source start to differ): playing together with 2 s of context, audio of either one, a shared scrub bar, and a strip of 7 frames of each at the same points. Each version is shown as it will come out in the movie. **Manter a base** / **Usar a versão da fonte** choose which stays.
- New tests (6).

## 1.4

**Português**

- **Integração com o EternalQuality: o EternalFanEdit sabe qual cópia tem a melhor imagem.** Depois de analisar uma fonte, ele compara a imagem dela com a da base usando o motor do EternalQuality. O EternalQuality é achado sozinho na pasta EternalTools: a pasta `EternalQuality-<versão>` mais nova, ou a escolhida em **Opções**.
  - A comparação é feita num trecho que as duas têm em comum: o maior pedaço casado pelo som, até 3 min.
  - **Fonte melhor que a base:** fica **por cima**.
  - **Fonte pior, ou empatada (menos de 1 ponto de diferença):** **não cobre a base**. Ela só **completa o que falta nela**: as partes que só ela tem entram sozinhas no filme.
  - A decisão vale na primeira análise da fonte. Depois, vale o que você escolher (**▲ por cima**), e tudo se desfaz com Ctrl+Z.
  - A prioridade das fontes por cima segue a qualidade. O **Vídeo final no formato de** vem escolhido pela cópia de **melhor imagem**, e não mais pela de maior resolução: uma cópia ampliada tem mais pixels e menos imagem.
  - Também dá para usar um relatório pronto do EternalQuality (`.eternalquality.json`, ou o `.html` com os dados dentro). Um relatório ao lado da base ou da fonte que compare as duas é usado sozinho.
  - Onde ver:
    - os botões **Comparar a imagem (EternalQuality)** e **Usar relatório...** ficam em **Ajustes da análise da fonte escolhida**, e também no botão direito na faixa da fonte;
    - a nota de cada uma e o porquê aparecem no registro;
    - o cartão da fonte ganha o selo **★ melhor imagem** ou **completa a base**.
- **Partes a mais antes do começo e depois do fim da base.** Antes, só o que a fonte tinha *entre* dois trechos casados virava cena extra; o que ela tinha antes do primeiro trecho ou depois do último não aparecia. Era o caso do "show com mais partes", em que a fonte aparecia por cima da base inteira e o fim dela não aparecia em lugar nenhum.
  - Agora as pontas são comparadas som a som. A parte a mais do fim entra depois do último quadro do vídeo da base, e a do começo, antes do primeiro.
  - O pedaço da fonte começa exatamente no instante que corresponde a esse quadro (pelo atraso medido no som e pela imagem da fonte) e vai até o último quadro de verdade dela.
  - Se a base também tem outra coisa na ponta (mais de 2 s), aparece como **começo/final diferente**, para você escolher.
  - Na lista: "Parte a mais de 3 min 37 s depois do fim da base".
- **Exemplo real:** os dois shows do 'Til Tuesday.
  - A base: 640x480, 10:58. A outra cópia: 1440x1080, com 3:37 a mais no fim.
  - Pela resolução, a segunda parecia melhor. O EternalQuality viu que ela é uma ampliação: guarda só 84% do detalhe. A nota foi 93,4 contra 97,7 da base.
  - Ela ficou só completando. O arquivo final tem 14:35: a base inteira copiada sem perda (a conferência passou em todas as emendas, e o áudio da base saiu idêntico bit a bit) e os 3:37 que faltavam, depois do fim.
- **Base VP9.** Corrige o erro "O vídeo desta base é VP9" ao abrir vídeos antigos do YouTube e WebM, como o "'Til Tuesday ~ Live NYC, NY, 26/03/1986 Full Show".
  - A imagem é copiada byte a byte. As cenas e as pontes saem em **VP9 sem perda** (libvpx `-lossless 1`), conferidas quadro a quadro; **Quase sem perda** = VP9 CRF 4.
  - O leitor de pacotes entende os "superquadros" do libvpx (o quadro de referência oculto junto com o exibido) e reconhece o quadro-chave exibido. No VP9, todo quadro-chave renova as 8 referências: é um recomeço limpo.
  - Testado no show de NYC (48 min, 480x360, VP9 + Opus): todos os 86.423 pacotes foram lidos; uma cena inserida saiu com os 281 quadros recodificados idênticos aos calculados e as emendas idênticas à base.
  - Uma fonte VP9 por cima também pode ser o formato do vídeo final.
- O **Iniciar_EternalFanEdit.bat** instala o **Pillow**, que é usado pelo motor do EternalQuality. O `Gerar_EXE.bat` põe no programa o que o motor precisa.
- Testes novos (29): o leitor de pacotes VP9 e uma base VP9 de ponta a ponta (com superquadros, Opus e capa); as partes a mais nas pontas, com dados sintéticos e de ponta a ponta (fim e começo); a ponte com o EternalQuality (achar a pasta, o trecho comum, o veredito, a prioridade, o formato, os relatórios em JSON e HTML) e uma comparação de verdade, em que uma cópia ampliada perde para a base.

**English**

- **EternalQuality integration: EternalFanEdit knows which copy has the best picture.** After analyzing a source, it compares its picture with the base's using the EternalQuality engine. EternalQuality is found automatically in the EternalTools folder: the newest `EternalQuality-<version>` folder, or the one chosen in **Opções**.
  - The comparison is made on a stretch both share: the longest audio-matched piece, up to 3 min.
  - **A source better than the base:** goes **on top**.
  - **A worse or tied source (less than 1 point apart):** **does not cover the base**. It only **fills what the base is missing**: the parts only it has go into the movie automatically.
  - This is decided at the source's first analysis. After that your choice (**▲ por cima**) wins, and everything can be undone with Ctrl+Z.
  - On-top priority follows quality. **Vídeo final no formato de** defaults to the copy with the **best picture**, no longer the highest resolution: an upscaled copy has more pixels and less picture.
  - A ready EternalQuality report (`.eternalquality.json`, or the `.html` with the data inside) can be used too. A report next to the base or the source that compares both is picked up automatically.
  - Where to find it:
    - the buttons **Comparar a imagem (EternalQuality)** and **Usar relatório...** are in **Ajustes da análise da fonte escolhida**, and also in the source lane's right-click menu;
    - the log shows each score and why;
    - the source card gets a **★ melhor imagem** or **completa a base** badge.
- **Extra parts before the start and after the end of the base.** Previously, only material the source had *between* two matched stretches became an extra scene; what it had before the first stretch or after the last one never showed up. That was the case of the "show with more songs", where the source covered the whole base and its ending appeared nowhere.
  - The ends are now compared point by point. An extra ending goes after the base's last video frame, and an extra start goes before its first one.
  - The source piece starts exactly at the matching instant (by the audio offset and the source's picture) and runs to the source's last real frame.
  - If the base also has other material at that end (more than 2 s), it is listed as a **different start/ending** for you to choose.
  - In the list: "Parte a mais de 3 min 37 s depois do fim da base".
- **Real example:** the two 'Til Tuesday shows.
  - The base: 640x480, 10:58. The other copy: 1440x1080, with 3:37 more at the end.
  - By resolution, the second looked better. EternalQuality saw it is an upscale: it keeps only 84% of the detail. It scored 93.4 against the base's 97.7.
  - It only fills in. The output is 14:35 long: the whole base copied losslessly (verification passed at every splice, and the base audio came out bit-identical) plus the missing 3:37 after the end.
- **VP9 base.** Fixes the error "O vídeo desta base é VP9" when opening older YouTube videos and WebM files, such as "'Til Tuesday ~ Live NYC, NY, 26/03/1986 Full Show".
  - The picture is copied byte for byte. Scenes and bridges are encoded as **lossless VP9** (libvpx `-lossless 1`) and verified frame by frame; **Quase sem perda** = VP9 CRF 4.
  - The packet reader understands libvpx "superframes" (the hidden reference frame packed with the shown one) and recognizes the shown keyframe. In VP9 every keyframe refreshes all 8 references: a clean restart.
  - Tested on the NYC show (48 min, 480x360, VP9 + Opus): all 86,423 packets were read; an inserted scene came out with all 281 re-encoded frames identical to the computed ones, and the splices identical to the base.
  - A VP9 source on top can also be the output format.
- **Iniciar_EternalFanEdit.bat** installs **Pillow**, which the EternalQuality engine uses. `Gerar_EXE.bat` bundles what the engine needs.
- New tests (29): the VP9 packet reader and an end-to-end VP9 base (with superframes, Opus and a cover); extra parts at the ends, with synthetic data and end-to-end (end and start); the EternalQuality bridge (finding the folder, the common stretch, the verdict, priority, output format, JSON and HTML reports) and a real comparison where an upscaled copy loses to the base.

## 1.3.3

**Português**

- **Imagem do vídeo final: sem as bordas pretas, e em 4:3 se não prejudicar a imagem.** Opção nova na janela de gerar, "Imagem do vídeo final". Ao abrir a janela, o programa mede onde está a imagem (uns segundos) e diz o que dá para fazer:
  - **Sem as bordas pretas:** corta só as bordas, na proporção da própria imagem.
  - **4:3 cortando a sobra:** corta um pouquinho dos lados (ou de cima e de baixo) para dar 4:3, sem esticar nada. Numa captura de TV, a sobra dos lados é a margem que fica fora do quadro 4:3 (720 pixels de largura contra os 704 do 4:3), a que as TVs de tubo escondiam. Até 10% da largura; mais que isso, a opção aparece desligada ("cortaria X% da imagem").
  - **4:3 ajustando a proporção:** muda só o formato do pixel. Nenhum pixel é refeito; o player estica na tela. Só até 3% de diferença; acima disso, a opção aparece desligada com o aviso de que a imagem ficaria esticada artificialmente.
  - O programa marca a escolha recomendada: 4:3 cortando, quando dá.
  - No clipe da Alice (658x480): bordas de 32 px à esquerda, 28 à direita, 22 em cima e 22 embaixo; imagem útil 598x436 (1,37:1). Em 4:3 cortando a sobra, saem 8 px de cada lado (2,7%). Em 4:3 ajustando, a imagem fica 2,8% mais estreita. Os dois são permitidos.
- **A medida é feita para cortar, ao pixel.** Ela vale onde a imagem chega em pelo menos 15% dos quadros com imagem, para um clipe escuro (fundo de palco preto nas beiradas) não perder a beirada. E é refeita no vídeo pronto: num remux montado com várias fontes, um trecho pode ter a imagem mais para dentro. Esses trechos são reconhecidos por uma faixa de preto puro que termina numa linha reta, no mesmo lugar em pelo menos 3 quadros, e o corte vai até ali para não sobrar faixa preta neles (até 6% de cada lado). Uma cena escura qualquer não engana a medida.
- **Sem perda de verdade.** Cortar exige gravar o vídeo inteiro de novo, no formato da base (o AV1 nem tem como marcar um corte; no H.264/HEVC, marcar o corte no próprio vídeo deixaria o MKV com o tamanho antigo e alguns players esticariam a imagem). Na qualidade "Sem perda", cada pixel que fica sai idêntico e é conferido quadro a quadro. No H.264, o vídeo inteiro sai sem perda de verdade, no perfil High 4:4:4 (toca no computador; para TVs, use "Quase sem perda"). Som, legendas, capítulos, anexos e a capa são copiados.
- **O arquivo fica bem maior** com a moldura sem perda: o clipe da Alice foi de 12,5 MB para 368 MB, e o "Será", de 6 MB para 233 MB. Em "Quase sem perda", a Alice ficou com 142 MB (pior quadro acima de 50 dB).
- **AV1 "Quase sem perda" bem mais rápido:** agora usa o modo "realtime" do libaom também no CRF. É 15 vezes mais rápido que o modo lento, uns 20% maior, e o pior quadro sai até melhor (51 contra 47 dB num trecho da Alice). Num vídeo inteiro, o modo lento levaria horas.
- Para tirar as bordas de um remux já pronto: abra-o como base, sem fontes, e gere com a opção.
- Testes novos (12): as contas de cada escolha e quando ela é recusada; a medida com cenas escuras, com um trecho com a imagem mais para dentro e sem bordas; e dois ponta a ponta, AV1 em 4:3 cortando (sem perda, com a capa) e H.264 em 4:3 ajustando.

**English**

- **Output picture: without the black borders, and in 4:3 if it does not harm the picture.** New option in the generate window, "Imagem do vídeo final". When the window opens, the program measures where the picture is (a few seconds) and says what can be done:
  - **Without the black borders:** crops only the borders, at the picture's own proportion.
  - **4:3 by cropping the excess:** trims a little from the sides (or top and bottom) to reach 4:3, without stretching anything. In a TV capture, the excess at the sides is the margin outside the 4:3 frame (720 pixels wide against 4:3's 704), which CRT TVs hid. Up to 10% of the width; beyond that the option is disabled ("would crop X% of the picture").
  - **4:3 by adjusting the proportion:** changes only the pixel shape. No pixel is redone; the player stretches it on screen. Only up to a 3% difference; beyond that the option is disabled, with a warning that the picture would be artificially stretched.
  - The program marks the recommended choice: 4:3 by cropping, when possible.
  - On the Alice clip (658x480): borders of 32 px left, 28 right, 22 top and 22 bottom; active picture 598x436 (1.37:1). 4:3 by cropping removes 8 px from each side (2.7%). 4:3 by adjusting makes the picture 2.8% narrower. Both are allowed.
- **The measurement is made for cropping, to the pixel.** It holds where the picture reaches in at least 15% of the frames with picture, so a dark clip (black stage background at the edges) does not lose its edge. And it is redone on the finished video: in a remux built from several sources, one stretch may have its picture further in. Those stretches are recognized by a band of pure black ending in a straight line, in the same place in at least 3 frames, and the crop goes that far so no black band is left in them (up to 6% per side). An ordinary dark scene does not fool the measurement.
- **Truly lossless.** Cropping requires re-encoding the whole video, in the base's format (AV1 has no way to signal a crop; in H.264/HEVC, signalling the crop in the stream itself would leave the MKV with the old size, and some players would stretch the picture). In "Sem perda" quality, every pixel kept comes out identical and is verified frame by frame. In H.264 the whole video is truly lossless, in the High 4:4:4 profile (plays on computers; for TVs, use "Quase sem perda"). Audio, subtitles, chapters, attachments and the cover are copied.
- **The file gets much bigger** with the lossless frame: the Alice clip went from 12.5 MB to 368 MB, and "Será" from 6 MB to 233 MB. In "Quase sem perda", Alice came to 142 MB (worst frame above 50 dB).
- **Much faster AV1 "Quase sem perda":** it now uses libaom's "realtime" mode for CRF too. It is 15x faster than the slow mode, about 20% bigger, and the worst frame is even better (51 vs 47 dB on an Alice excerpt). On a whole video the slow mode would take hours.
- To remove the borders from a finished remux: open it as the base, with no sources, and generate with the option.
- New tests (12): the math of each choice and when it is refused; the measurement with dark scenes, with a stretch whose picture is further in, and with no borders; and two end-to-end runs, AV1 in 4:3 by cropping (lossless, with the cover) and H.264 in 4:3 by adjusting.

## 1.3.2

**Português**

- **Clipes do YouTube (AV1) como base.** Um clipe baixado (MKV, WebM ou MP4 com vídeo AV1 e som Opus, como os que o yt-dlp salva) agora abre como base; antes aparecia "O vídeo desta base é AV1" e não dava para continuar.
  - A imagem da base é copiada byte a byte, como num BDRemux. As cenas e as pontes das emendas são gravadas em **AV1 sem perda** (libaom `lossless=1`): cada quadro recodificado sai idêntico ao calculado e é conferido quadro a quadro. O libaom grava no modo "realtime", 4 vezes mais rápido que o modo lento e só uns 15% maior (sem perda, a imagem é a mesma em qualquer velocidade). **Quase sem perda** = AV1 CRF 4; base de mais de 5 GB = CRF 18 do libaom.
  - Como funciona a emenda: no AV1, um quadro-chave exibido zera todas as referências, e os arquivos AV1 (YouTube, libaom, SVT) trazem o cabeçalho de sequência (o "SPS" do AV1) dentro de cada quadro-chave. Esses quadros-chave servem de volta direto; um sem o cabeçalho só serve se passar no pré-teste. O bloco começa e termina num quadro-chave com o cabeçalho dele, e o decodificador troca de cabeçalho ali, como o AV1 permite.
  - Testado com "Kid Abelha - Alice (Áudio HQ)" de base e um remux por cima: os 4603 quadros fora da cena saíram idênticos aos do clipe original, tanto no decodificador libaom (o do FFmpeg "essentials" do gyan.dev) quanto no dav1d (VLC, mpv). Os 1147 recodificados saíram idênticos aos calculados, e o som da base saiu idêntico bit a bit. Também com "Legião Urbana - Será".
  - Uma fonte AV1 por cima também pode ser o formato do vídeo final (copiada sem recodificar).
  - Se o FFmpeg não tiver o codificador do formato da base (libaom-av1, libx264, libx265), o aviso aparece ao escolher a base, e não só no fim.
- **A capa embutida não se perde mais.** Os clipes baixados trazem a miniatura do vídeo como anexo. Uma capa WebP já passava; uma capa JPEG ou PNG (que o FFmpeg mostra como uma faixa de "vídeo" de um quadro só) ficava de fora do arquivo final. Agora ela é copiada byte a byte e volta como anexo, com o mesmo nome e tipo.
- **Conferência com o FFmpeg mais novo (corrigido).** O FFmpeg em desenvolvimento (o próximo, 9) não aceita mais a opção `-enc_time_base -1`, que a conferência quadro a quadro usava. Com ele, a conferência não lia quadro nenhum e acusava **toda** emenda de "DIFERENTES da base", mesmo com o arquivo certo. Agora o programa testa uma vez o que o FFmpeg aceita (`demux`, do 6.1 em diante, ou o antigo `-1`). E, se o FFmpeg falhar ao decodificar para conferir, a mensagem é a do erro dele, e não mais "quadros diferentes".
- Testes novos (16): leitura dos pacotes AV1, parâmetros dos blocos, a opção que o FFmpeg aceita e um ponta a ponta com uma base AV1 com quadros ocultos (como os do YouTube) + Opus + capa JPEG e um remux por cima. Todos os testes passam no FFmpeg 6.1 e no master.

**English**

- **YouTube music videos (AV1) as the base.** A downloaded clip (MKV, WebM or MP4 with AV1 video and Opus audio, as yt-dlp saves them) now opens as a base; before, "O vídeo desta base é AV1" appeared and you could not go on.
  - The base picture is copied byte for byte, as with a BDRemux. Scenes and splice bridges are encoded as **lossless AV1** (libaom `lossless=1`): every re-encoded frame is identical to the computed one and is verified frame by frame. libaom runs in "realtime" mode, 4x faster than the slow mode and only ~15% bigger (lossless, the picture is the same at any speed). **Quase sem perda** = AV1 CRF 4; a base over 5 GB = libaom CRF 18.
  - How the splice works: in AV1 a shown keyframe resets all references, and AV1 files (YouTube, libaom, SVT) carry the sequence header (AV1's "SPS") inside every keyframe. Those keyframes are used to resume directly; one without the header is only used if it passes the pre-test. The block starts and ends on a keyframe with its own header, and the decoder switches headers there, as AV1 allows.
  - Tested with "Kid Abelha - Alice (Áudio HQ)" as the base and a remux on top: the 4603 frames outside the scene came out identical to the original clip, with both the libaom decoder (the one in gyan.dev's "essentials" FFmpeg) and dav1d (VLC, mpv). The 1147 re-encoded frames were identical to the computed ones, and the base audio was bit-identical. Also with "Legião Urbana - Será".
  - An AV1 source on top can also be the output video format (copied without re-encoding).
  - If FFmpeg lacks the encoder for the base's format (libaom-av1, libx264, libx265), the warning appears when choosing the base, not only at the end.
- **The embedded cover is no longer lost.** Downloaded clips carry the video thumbnail as an attachment. A WebP cover already went through; a JPEG or PNG cover (which FFmpeg shows as a one-frame "video" track) was left out of the output. It is now copied byte for byte and comes back as an attachment, with the same name and type.
- **Verification with the newest FFmpeg (fixed).** The development FFmpeg (the next one, 9) no longer accepts `-enc_time_base -1`, which the frame-by-frame verification used. With it, verification read no frames and reported **every** splice as "DIFERENTES da base", even with a correct file. The program now tests once what FFmpeg accepts (`demux`, from 6.1 on, or the old `-1`). And if FFmpeg fails to decode for verification, the message is FFmpeg's own error, no longer "different frames".
- New tests (16): AV1 packet reading, block parameters, the option FFmpeg accepts, and an end-to-end run with an AV1 base with hidden frames (like YouTube's) + Opus + a JPEG cover and a remux on top. All tests pass on FFmpeg 6.1 and master.

## 1.3.1

**Português**

- **Imagem igual à da base (mesma proporção nos dois trechos).** Num clipe com um VHS de base e um remux por cima, a imagem parecia esticar quando um trecho dava lugar ao outro. Os dois foram capturados com proporções diferentes (no clipe do Gonzaguinha, a imagem do VHS é uns 8% mais estreita que a do remux), e a comparação de quadros que iguala uma à outra olhava só 2 momentos do clipe: um deles escuro, ou com um corte de cena no meio, e ela desistia, ficando com a proporção da própria fonte. Agora:
  - a comparação usa até 8 de uns 16 momentos espalhados pelos trechos casados (os com menos movimento; os escuros ficam de fora), inclusive perto das emendas; lê a fonte já no tamanho em que ela aparece na tela (sem serrilhado) e procura até 12% de diferença de proporção. Num VHS sintético feito do remux real do clipe, com a mesma diferença medida na sua captura de tela (também numa versão bem mais escura e chiada), o enquadramento achado ficou a menos de meio pixel do certo;
  - opção nova, por fonte, ligada por padrão: **Imagem igual à da base (mesma proporção)**, no inspetor (grupo Imagem) e nos ajustes da fonte (aba Arquivos). Ligada: a fonte entra com a proporção e a posição da imagem da base, e a imagem não pula nas emendas. Desligada: cada trecho fica com a proporção dele (a fonte com pixels quadrados). Muda na hora, sem analisar de novo, e o desfazer lembra;
  - num pedaço "por cima" em que a imagem da fonte, igualada, não cobre a tela toda (o VHS mostra um pouco mais dos lados), a base aparece por baixo nessas beiradas, no arquivo final, na prévia e no visor, como numa faixa de editor de vídeo. Nada de barras pretas aparecendo, nem de zoom mudando o tamanho da imagem na emenda;
  - no formato da fonte, é a imagem da base que fica igual à da fonte; se faltar um pouquinho numa borda (até 4%), um zoom mínimo cobre;
  - o registro da análise diz quanto a imagem da fonte é mais larga ou mais estreita que a da base, ou avisa quando não deu para comparar (e sugere o ajuste à mão).
- **Som da base depois de um buraco nos horários (corrigido).** Se o som da base tem um buraco nos horários (alguns milissegundos sem som, comum em capturas e em MP4 emendados), a leitura em sequência ignorava buracos de menos de 0,1 s: todo o som depois dele saía adiantado (7 ms no teste) e a conferência acusava "som DIFERENTE da base". Agora o buraco vira silêncio do mesmo tamanho, como no player, na análise, no desenho do som e na montagem. O arredondamento de horários do Matroska (até 0,5 ms) continua sem mexer em nada: a base em MKV continua idêntica bit a bit. Na primeira análise depois de atualizar, o som da base é lido de novo (uma vez).
- A prévia de uma cena com proporção própria (medida nela) agora sai igual ao arquivo final (antes usava a da fonte inteira).
- Testes novos: os momentos comparados, cobertura e zoom, o filtro transparente, a escolha do enquadramento com e sem igualar, a base por baixo de um pedaço "por cima" (no visor, de ponta a ponta), uma fonte 8% mais larga que a base igualada a ela pela análise, e a leitura do som com um buraco de 7 ms nos horários.

**English**

- **Picture equal to the base's (same proportion on both sides).** In a music video with a VHS base and a remux on top, the picture seemed to stretch when one stretch gave way to the other. The two were captured with different proportions (in the Gonzaguinha clip, the VHS picture is about 8% narrower than the remux's), and the frame comparison that matches one to the other looked at only 2 moments of the clip: if one was dark, or had a scene cut in the middle, it gave up and kept the source's own proportion. Now:
  - the comparison uses up to 8 of about 16 moments spread over the matched stretches (the ones with the least motion; dark ones are left out), including near the splices; it reads the source at the size it has on screen (no aliasing) and searches up to a 12% difference in proportion. On a synthetic VHS made from the clip's real remux, with the same difference measured in your screenshot (also in a much darker and noisier version), the framing found was within half a pixel of the true one;
  - new per-source option, on by default: **Imagem igual à da base (mesma proporção)**, in the inspector (Imagem group) and in the source settings (Arquivos tab). On: the source takes the proportion and position of the base's picture, and the picture does not jump at the splices. Off: each stretch keeps its own proportion (the source with square pixels). It applies at once, with no new analysis, and undo remembers it;
  - in an overlay piece where the equalized source picture does not cover the whole screen (the VHS shows a little more at the sides), the base shows underneath at those edges, in the final file, the preview and the viewer, like a track in a video editor. No black bars popping up, and no zoom changing the picture size at the splice;
  - in the source's format, it is the base's picture that is equalized to the source's; if a little is missing at an edge (up to 4%), a minimal zoom covers it;
  - the analysis log says how much wider or narrower the source picture is than the base's, or warns when the comparison was not possible (and suggests manual adjustment).
- **Base audio after a timestamp gap (fixed).** If the base audio has a gap in its timestamps (a few milliseconds without sound, common in captures and in spliced MP4s), sequential reading ignored gaps under 0.1 s: all audio after it came out early (7 ms in the test) and verification reported "som DIFERENTE da base". The gap now becomes silence of the same length, as in a player, in the analysis, the waveform and the assembly. Matroska timestamp rounding (up to 0.5 ms) still changes nothing: an MKV base stays bit-identical. The first analysis after updating reads the base audio again (once).
- The preview of a scene with its own proportion (measured on it) now matches the final file (it used the whole source's before).
- New tests: compared moments, coverage and zoom, the transparent filter, framing choice with and without equalizing, the base underneath an overlay piece (viewer, end to end), a source 8% wider than the base equalized to it by the analysis, and audio reading with a 7 ms timestamp gap.

## 1.3

**Português**

- **Proporção (aspect ratio) medida e corrigida, na fonte e em cada cena.** Módulo novo, `EternalFanEdit_aspecto.py`, pensado para VHS, gravações de TV, DVDs e remuxes:
  - **Área útil de verdade.** Quadros espalhados pela mídia (ou pela cena) mostram onde está a imagem, sem as barras pretas (letterbox, pillarbox) e sem as bordas sujas de VHS (o apagamento escuro e chiado das laterais, a faixa de troca de cabeças no pé do quadro). Uma linha só conta como imagem se tiver brilho ou textura na maior parte da largura em pelo menos 20% dos quadros: uma legenda dentro da barra não conta. Quadros escuros, em fade ou lisos ficam de fora (enganariam as barras).
  - **Proporção real**, com o formato do pixel (SAR), comparada com a da base (ou 4:3 numa fonte SD) e com as proporções de verdade (4:3, 1,37:1, 1,66:1, 16:9, 1,85:1, 2,39:1...).
  - **Diagnóstico:** barras; imagem fora do centro; borda faltando (imagem cortada de um lado); **esticada ou achatada** (os erros conhecidos do pixel: 4:3 mostrado como 16:9, 16:9 anamórfico mostrado como 4:3, NTSC ou PAL marcado com pixel quadrado); recortada (zoom); mais larga que o esperado.
  - **Correção sem distorcer** (pixels quadrados na tela): preencher (corta a sobra por igual) ou encaixar (barras iguais dos dois lados). A imagem deslocada volta para o centro. Se falta um pouquinho de imagem numa borda (até 4%), um zoom mínimo cobre.
  - **A base decide o que o quadro sozinho não decide.** Uma imagem 4:3 que enche um quadro 16:9 pode ter sido esticada ou cortada em cima e embaixo; a análise compara quadros da fonte com os da base e decide pela imagem. O ajuste pelos quadros agora parte do melhor de vários pontos de partida (o pixel do arquivo, o corrigido, 4:3 ↔ 16:9, preencher e encaixar), então acha também erros grandes, como 33% de esticamento.
  - **Cada cena é medida** no fim da análise: uma cena com outro enquadramento que o resto da fonte (outras barras, outro pixel) usa o dela no modo Automático.
  - **Incerto, então manual.** Quando a medida não é confiável (cena escura, fade, poucos quadros, esticada sem referência), o Automático continua com o enquadramento que já tinha, o inspetor mostra o aviso em amarelo e oferece **Ajustar à mão**. **Medir a proporção desta cena** mede de novo (útil depois de mudar o começo ou o fim).
  - O registro da análise e o cartão de cada arquivo (aba Arquivos) mostram a proporção medida.
- **Cenas sem perda (até 5 GB).** Quando o arquivo copiado tem até 5 GB (videoclipe, gravação de TV, VHS), as cenas e as pontes das emendas saem **sem perda**:
  - base **HEVC**: lossless de verdade (x265); cada quadro é conferido idêntico ao calculado;
  - base **H.264**: perda mínima, com o quantizador 1 no perfil da própria base (High ou High 10): 1 ou 2 níveis em 255, acima de 60 dB, invisível. O H.264 só tem modo sem perda no perfil High 4:4:4 Predictive, e isso foi testado: depois de um trecho nesse perfil, o decodificador do FFmpeg (o de VLC, mpv, MPC e Kodi) passa a errar a cor dos quadros **copiados da base** que vêm em seguida, mesmo depois de um IDR. Perder 1 ou 2 níveis nas cenas é melhor que estragar a base copiada, e o arquivo continua tocando onde a base toca;
  - cada bloco recodificado é comparado quadro a quadro com os quadros calculados (idênticos no HEVC; no H.264, a diferença máxima e o pior quadro em dB), e o resultado entra na conferência;
  - **Quase sem perda e compatível** (CRF 4, com o limite de taxa do Blu-ray) continua como opção, para TVs e sticks que não aguentam a taxa de um arquivo sem perda;
  - **CRF só para remux de mais de 5 GB** (um filme inteiro sem perda ficaria enorme), como antes (padrão 14).
- **Junção de partes com reordenação diferente.** Um bloco com outra estrutura de quadros B que a base fazia o FFmpeg "consertar" os horários na junção e bagunçar a ordem de exibição. Agora os horários de decodificação são refeitos sempre crescentes, e os de exibição ficam como estão.
- Projetos de versões anteriores abrem normalmente; analise a fonte de novo (F5) para medir a proporção dela e das cenas.
- Testes novos: área útil (VHS, legenda dentro da barra, pillarbox, imagem deslocada, cena escura, esticada, pixel quadrado em NTSC), correção, análise de ponta a ponta com uma fonte esticada 33% e uma pan & scan; qualidade (parâmetros e conferência quadro a quadro).

**English**

- **Aspect ratio measured and fixed, for the source and for each scene.** New module, `EternalFanEdit_aspecto.py`, built for VHS, TV recordings, DVDs and remuxes:
  - **Real active area.** Frames spread over the media (or the scene) show where the picture is, without black bars (letterbox, pillarbox) and without VHS dirty edges (the dark, noisy side blanking, the head-switching band at the bottom). A line only counts as picture if it has brightness or texture across most of the width in at least 20% of the frames, so a subtitle inside a bar does not count. Dark, fading and flat frames are left out (they would fool the bars).
  - **Real aspect ratio**, with the pixel aspect (SAR), compared with the base's (or 4:3 for an SD source) and with real ratios (4:3, 1.37:1, 1.66:1, 16:9, 1.85:1, 2.39:1...).
  - **Diagnosis:** bars; off-center picture; missing edge (picture cut on one side); **stretched or squeezed** (the known pixel mistakes: 4:3 shown as 16:9, anamorphic 16:9 shown as 4:3, NTSC or PAL flagged with square pixels); cropped (zoom); wider than expected.
  - **Correction without distortion** (square pixels on screen): fill (crops the excess evenly) or fit (equal bars on both sides). An off-center picture goes back to the center. If a little picture is missing at an edge (up to 4%), a minimal zoom covers it.
  - **The base decides what the frame alone cannot.** A 4:3 picture filling a 16:9 frame may have been stretched or cropped top and bottom; the analysis compares source frames with base frames and decides from the picture. Frame matching now starts from the best of several starting points (file pixel, corrected pixel, 4:3 ↔ 16:9, fill and fit), so it also finds big errors such as a 33% stretch.
  - **Every scene is measured** at the end of the analysis: a scene framed differently from the rest of the source (other bars, other pixel) uses its own framing in Automatic mode.
  - **Uncertain means manual.** When the measurement is unreliable (dark scene, fade, few frames, stretched without a reference), Automatic keeps the framing it had, the inspector shows the warning in amber and offers **Ajustar à mão**. **Medir a proporção desta cena** measures again (useful after changing the in or out point).
  - The analysis log and each file card (Arquivos tab) show the measured ratio.
- **Lossless scenes (up to 5 GB).** When the copied file is up to 5 GB (music video, TV recording, VHS), inserted scenes and splice bridges are saved **without loss**:
  - **HEVC** base: true lossless (x265); every frame is verified identical to the computed one;
  - **H.264** base: minimal loss, quantizer 1 in the base's own profile (High or High 10): 1 or 2 levels out of 255, above 60 dB, invisible. H.264 only has a lossless mode in the High 4:4:4 Predictive profile, and testing showed that after a stretch in that profile FFmpeg's decoder (used by VLC, mpv, MPC and Kodi) gets the color of the following **copied base frames** slightly wrong, even after an IDR. Losing 1 or 2 levels in the scenes beats spoiling the copied base, and the file still plays wherever the base plays;
  - every re-encoded block is compared frame by frame with the computed frames (identical for HEVC; maximum difference and worst frame in dB for H.264), and the result goes into the verification report;
  - **Quase sem perda e compatível** (CRF 4 with the Blu-ray rate limit) stays as an option for TVs and sticks that cannot handle a lossless bitrate;
  - **CRF only for remuxes over 5 GB** (a whole movie of lossless scenes would be huge), as before (default 14).
- **Joining parts with different frame reordering.** A block with a different B-frame structure than the base made FFmpeg "fix" timestamps at the join and scramble the display order. Decode timestamps are now rebuilt strictly increasing, and display timestamps stay as they are.
- Projects from earlier versions open normally; analyze the source again (F5) to measure its aspect ratio and its scenes'.
- New tests: active area (VHS, subtitle inside a bar, pillarbox, off-center picture, dark scene, stretched, square pixels on NTSC), correction, end-to-end analysis with a 33% stretched source and a pan & scan one; quality (parameters and frame-by-frame verification).

## 1.2.1

**Português**

- **A fonte já entra por cima, sem precisar clicar.** Toda fonte nova fica "por cima" da base: quando a análise termina, onde ela casa com a base, a imagem e o som dela substituem os da base, no visor, na prévia e no arquivo final. O botão **▲ por cima** na faixa dela continua lá para desligar (aí, dessa fonte, só entram as cenas que você escolher), e dá para ligar ou desligar antes mesmo de analisar. O registro diz onde cada fonte ficou por cima e avisa quando a imagem dela é menor que a da base (ex.: um fan edit em 720p sobre um BDRemux 4K: aí o normal é desligar).
- Projetos salvos em versões anteriores: a fonte que já tinha cenas escolhidas continua como estava; as outras passam a ficar por cima.
- **Base em MP4: som atrasado no formato da base (corrigido).** Num MP4, o começo do AAC (o "priming" do codificador) é pulado por uma lista de edição. Na geração, o som da base era copiado antes para um MKA temporário, que perde essa informação: o som da base saía uns 16 ms atrasado (até 46 ms, conforme o codificador) e a conferência acusava "som DIFERENTE da base". Agora o som de uma base MP4/MOV é lido direto dela, na geração e na prévia. Bases MKV e TS continuam como antes.
- **Fonte por cima com o som fora da imagem dela.** Quando a análise mede, pela imagem, que o som da fonte está fora do lugar (um rip com o áudio atrasado), o pedaço por cima entra com a imagem pelo lugar em que a imagem casa e o som pelo lugar em que o som casa: os dois emendam na base sem pulo e ficam juntos. No vídeo final no formato da fonte, o som dela é posto junto da imagem.
- **Medida da dessincronia som × imagem mais exata.** Ela pegava o meio do intervalo de quadros possíveis e errava meio quadro (17 ms a 29,97 fps); agora pega o começo, que é o valor certo (num teste com o som 40 ms atrasado: 42 ms medidos; antes, 57). E um remux reamostrado para outro fps (30 fps sobre uma base de 29,97) não é mais confundido com som atrasado: antes ele recebia 16 a 18 ms de "correção" sem motivo.
- O som da base é lido sem pulos no meio: para a frente, o montador continua lendo em vez de pular (um pulo cai no horário do pacote, que no MKV é arredondado ao milissegundo).
- Se a análise de uma fonte disse "Som da fonte corrigido em … ms", analise essa fonte de novo (F5) para usar a medida nova.
- Testes: sincronia de ponta a ponta (clarão × bipe) com base MP4 e fonte por cima, com o som da fonte 40 ms atrasado e com um remux de 30 fps sobre base de 29,97, nos dois formatos: todos os bipes a menos de 3 ms do clarão (no formato de 30 fps, o que vem da base de 29,97 cai na grade de 30 fps: até meio quadro).

**English**

- **Sources go on top without a click.** Every new source is "on top" of the base: when the analysis finishes, wherever it matches the base, its picture and sound replace the base's, in the viewer, the preview and the final file. The **▲ por cima** button on its lane still switches it off (then only the scenes you pick come from that source), and it can be toggled even before analyzing. The log says where each source went on top and warns when its picture is smaller than the base's (e.g., a 720p fan edit over a 4K BDRemux, which you normally switch off).
- Projects saved by earlier versions: a source that already had scenes picked stays as it was; the others go on top.
- **MP4 base: delayed audio in the base format (fixed).** In an MP4, the start of AAC (the encoder priming) is skipped through an edit list. Generation used to copy the base audio into a temporary MKA, which loses that: the base audio came out about 16 ms late (up to 46 ms depending on the encoder) and verification reported "som DIFERENTE da base". MP4/MOV base audio is now read directly, both when generating and in the preview. MKV and TS bases work as before.
- **Overlay source whose sound is off its picture.** When the analysis measures, from the picture, that a source's sound is off (a rip with delayed audio), the overlay piece now takes its picture from where the picture matches and its sound from where the sound matches: both join the base seamlessly and stay together. In the source-format output, its sound is put back with its picture.
- **More accurate A/V offset measurement.** It used the middle of the range of possible frames and was off by half a frame (17 ms at 29.97 fps); it now uses the start, which is the right value (40 ms delayed test: 42 ms measured, was 57). A remux resampled to another frame rate (30 fps over a 29.97 base) is no longer mistaken for delayed sound (it used to get a 16–18 ms "correction" for nothing).
- Base audio is read without mid-way seeks: going forward, the assembler keeps reading instead of seeking (a seek lands on the packet time, rounded to the millisecond in MKV).
- If a source's analysis said "Som da fonte corrigido em … ms", analyze that source again (F5) to use the new measurement.
- Tests: end-to-end sync (flash × beep) with an MP4 base and an overlay source, with the source sound 40 ms late and with a 30 fps remux over a 29.97 base, in both formats: every beep within 3 ms of its flash (in the 30 fps format, material from the 29.97 base lands on the 30 fps grid: up to half a frame).

## 1.2

**Português**

- **Fonte por cima (prioridade):** o botão **por cima** na cabeça da faixa de cada fonte (ou o botão direito na faixa) faz a imagem e o som da fonte aparecerem no filme onde ela casa com a base, sem escolher cena por cena e sem mudar a duração (cada pedaço ocupa exatamente os quadros da base que cobre). A Fonte 1 tem prioridade sobre a Fonte 2, e as fontes sobre a base. Os pedaços são refeitos sozinhos depois de analisar de novo, cortar ou inserir uma cena; o desfazer/refazer e o projeto `.efe` lembram quais fontes estão por cima.
- **Vídeo final no formato de:** no *Gerar fan edit*, o arquivo pode sair no formato da fonte por cima (ex.: base VHS 240p + fonte remux 720p → vídeo final em 720p). Os pedaços da fonte são copiados sem recodificar; os da base são recodificados e enquadrados no quadro dela (o inverso do enquadramento medido pela análise). É o padrão quando a fonte por cima tem mais resolução que a base.
- **Visor e prévia com o detalhe da fonte:** uma fonte melhor que a base aparece no visor e na prévia com o detalhe dela. Antes ela era montada no tamanho da base e ficava tão borrada quanto o VHS (só na tela: o arquivo final não muda).
- **Sincronia mais exata:** arquivos com o começo marcado antes do zero (comum no AC3 de Blu-ray e no AAC de MP4: −5 a −21 ms) tinham o som lido esses milissegundos fora do lugar na análise, no desenho do som e na montagem do áudio. Agora os horários são sempre os do próprio arquivo. Por isso, na primeira análise depois de atualizar, o som da base é lido de novo (o que estava guardado é refeito uma vez).
- **Conferência de faixas AAC, Opus e Vorbis:** o decodificador do AAC gera um pouco de ruído (PNS) que sai diferente conforme o ponto em que a leitura começa; a conferência agora aceita isso (correlação acima de 0,99, mesmo nível, sem deslocamento) em vez de acusar erro.
- Inspetor, faixas das fontes, etiquetas das cenas, legendas, capítulos e barra de baixo entendem os pedaços por cima.

**English**

- **Source on top (priority):** the **por cima** button on each source lane header (or right-click on the lane) makes the source's picture and sound play wherever it matches the base, with no scene-by-scene picking and no change in duration (each piece takes exactly the base frames it covers). Source 1 wins over Source 2, and sources win over the base. Overlay pieces are rebuilt automatically after re-analysis, cuts and inserted scenes; undo/redo and `.efe` projects remember them.
- **Output format:** in *Gerar fan edit*, the file can be generated in the overlay source's format (e.g., VHS 240p base + 720p remux source → 720p output). Source pieces are copied without re-encoding; base pieces are re-encoded and framed into the source's picture (the inverse of the measured framing). Default when the overlay source has a higher resolution than the base.
- **Viewer and preview keep the source's detail:** a source better than the base is shown at its own detail (it used to be framed at the base size and looked as soft as the VHS; display only, the output is unchanged).
- **More accurate sync:** files with a negative start time (common with Blu-ray AC3 and MP4 AAC: −5 to −21 ms) had their audio read that many milliseconds off in the analysis, the waveforms and the audio assembly. Timestamps are now always the file's own. The first analysis after updating re-reads the base audio (the cache is rebuilt once).
- **Verification of AAC, Opus and Vorbis tracks:** the AAC decoder generates some noise (PNS) that differs depending on where decoding starts; verification now accepts it (correlation above 0.99, same level, no offset) instead of flagging an error.
- Inspector, source lanes, scene tags, subtitles, chapters and status bar understand overlay pieces.

## 1.1

**Português**

- **Arquivos à mostra:** a aba *Arquivos* mostra a base e cada fonte como cartões, com miniatura, o nome do arquivo com a extensão, o formato, a duração, o tamanho e o estado da análise (com a barra de progresso enquanto analisa e um "✓ no filme" quando alguma cena dela entra).
- **Adicionar fontes** (no plural): escolha vários arquivos de uma vez; o mesmo arquivo não entra duas vezes e a base não entra como fonte. Arrastar vários arquivos com a janela vazia: o primeiro vira a base, os outros, fontes.
- **Linha do tempo nova, no estilo de um editor de vídeo:** miniaturas dos quadros (base e cenas), desenho do som de cada faixa de áudio, uma faixa para cada fonte mostrando onde ela se encaixa no filme, as cenas encontradas como etiquetas (duplo clique põe/tira a cena; botão direito: menu), selos nas emendas, barra com desfazer, cortar, inserir e a escala (zoom), rolagem das faixas para cima e para baixo, e o nome certo de cada faixa de áudio.
- **Análise ao vivo:** ao apertar *Analisar fontes*, a linha do tempo mostra o som da base sendo lido, a fonte se encaixando no filme e as cenas aparecendo assim que são achadas.
- O som da base é lido **todo numa passada só** (todas as faixas de uma vez): o desenho do som de todas as faixas sai da mesma leitura que a análise já fazia.
- **Bases HDR (UHD):** as miniaturas, as quatro imagens das emendas e a prévia passam por tone mapping para aparecerem com as cores certas numa tela comum (o arquivo final continua HDR).
- Os ajustes da análise (que som comparar) ficam escondidos embaixo dos cartões, em *Ajustes da análise da fonte escolhida*.

**English**

- **Files on display:** the *Arquivos* tab shows the base and each source as cards (thumbnail, full file name, format, duration, size and analysis status with progress and an "in the movie" badge).
- **Add sources** (plural): pick several files at once; duplicates and the base are skipped. Dropping several files on an empty window: the first becomes the base, the rest become sources.
- **New video-editor-style timeline:** frame thumbnails, waveforms on every audio track, one lane per source showing where it fits the movie, scene tags (double-click to put a scene in/out; right-click menu), splice badges, a toolbar with undo, cut, insert and zoom slider, vertical scrolling and proper audio track names.
- **Live analysis:** the timeline shows the base audio being read, the source snapping into place and scenes appearing as soon as they are found.
- The base audio is read **in a single pass** (all tracks at once), so every track's waveform comes from the read the analysis already did.
- **HDR (UHD) bases:** thumbnails, splice frames and previews are tone-mapped for SDR screens (the output stays HDR).
- Analysis settings (which audio to compare) are tucked under *Ajustes da análise da fonte escolhida*.

## 1.0

**Português**

- Primeira versão. Monta a versão definitiva de um filme: um BDRemux (H.264 ou HEVC) recebe cenas de outras fontes, com o vídeo da base copiado sem recodificar e só as cenas e as pontes das emendas recodificadas (mesmos parâmetros da base, outro SPS/PPS, fim em IDR, volta da base só em quadro-chave aprovado no pré-teste).
- Análise: sincronia pelo som (método do EternalDub) com busca no filme inteiro, velocidade PAL/24/23,976, cenas extras, trechos que faltam e versões diferentes, bordas acertadas na imagem quadro a quadro.
- Enquadramento automático: barras pretas, proporção real (SAR) e ajuste de escala e posição comparando quadros da base e da fonte (corrige fontes com o aspect ratio errado). Modos Preencher, Encaixar, Esticar e Manual.
- IVTC, desentrelaçamento, cores BT.601 → BT.709, SDR → HDR10 em bases UHD.
- Áudio montado amostra por amostra em FLAC (partes da base idênticas), cruzamentos de 8 ms, ganho automático, escolha da faixa da fonte por faixa da saída, correção da dessincronia som × imagem da fonte.
- Legendas SRT, ASS e PGS reposicionadas (fala que atravessa uma cena é dividida; PGS redesenhada/apagada nas emendas), capítulos, anexos, `.srt` opcional por cena.
- Cortes da base (I, O, Ctrl+X), desfazer/refazer, projeto `.efe`, prévia tocável das emendas.
- Conferência do arquivo final: quadros da base idênticos em volta de cada emenda (MD5), áudio da base idêntico, durações.
- Interface no estilo de um editor de vídeo (linha do tempo com vídeo e áudio, quatro imagens das emendas, inspetor), testes automáticos e programa independente para Windows.

**English**

- First release. Builds the definitive version of a movie: a BDRemux (H.264 or HEVC) receives scenes from other sources; base video is copied without re-encoding and only scenes and splice bridges are re-encoded (base parameters, different SPS/PPS, ending in IDR, base resumes only at a keyframe that passed the pre-test).
- Analysis: audio sync (EternalDub's method) searched across the whole movie, PAL/24/23.976 speed, extra/missing/alternate scenes, boundaries refined on the picture frame by frame.
- Automatic framing: black bars, real aspect ratio (SAR), scale/position fitted by comparing base and source frames (fixes sources with a wrong aspect ratio). Fill, Fit, Stretch and Manual modes.
- IVTC, deinterlacing, BT.601 → BT.709, SDR → HDR10 for UHD bases.
- Audio rebuilt sample by sample to FLAC (bit-identical base parts), 8 ms crossfades, automatic gain, per-track source selection, source A/V desync correction.
- SRT, ASS and PGS subtitles re-timed, chapters, attachments, optional per-scene `.srt`.
- Base cuts, undo/redo, `.efe` projects, splice preview playback.
- Final verification: base frames identical around every splice (MD5), identical base audio, durations.
- Video-editor-style interface, automatic tests and a standalone Windows build.
