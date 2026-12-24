# SPDX-License-Identifier: MIT
# -*- coding: utf-8 -*-
"""
Arquivos de teste gerados com o FFmpeg e numpy (nada de midia de verdade no repositorio).

  master ...... o "filme completo" (com a cena extra), sem perdas: 7 cenas de imagens diferentes e um som com
                notas e ruidos que nunca se repetem (para a sincronia funcionar como num filme).
  base ........ o master SEM a cena extra, como um BDRemux: H.264 com GOP aberto (como Blu-ray), barras pretas de
                1.85:1, audio 5.1 FLAC 24 bits (eng) + AC3 estereo (por), legenda SRT e capitulos.
  fonte_pal ... o master COM a cena extra, como um DVD PAL 4:3: 720x576, 25 fps (4,27% mais rapido), imagem
                letterbox dentro do 4:3, um pouco ampliada (2%), mais borrada e com ruido; som estereo AAC acelerado.
A cena extra tem um QUADRO BRANCO e um BIPE no mesmo instante (2 s depois do comeco dela): no arquivo final os dois
tem de continuar juntos (sincronia).
"""
import os
import subprocess
import wave

import numpy as np

FFMPEG = os.environ.get("ETERNALFANEDIT_FFMPEG", "ffmpeg")
FPS = 24000 / 1001
SR = 48000
EXTRA_INI = 20.0 + 1001 / 24000 * 0           # a cena extra entra aqui no master (s)
EXTRA_QUADRO = 480                            # = quadro 480 da base (20,02 s)
EXTRA_DUR_Q = 144                             # 6,006 s
FLASH_Q = 48                                  # o quadro branco: 48 quadros depois do comeco da cena extra
CENAS = ["testsrc2", "@textura1:parada", "cellauto=rule=30", "@textura2:pan", "gradients=speed=0.02:n=4",
         "@textura3:zoom", "life=mold=10:ratio=0.2:death_color=#802010:life_color=#20c040"]


def textura(caminho, semente, w=1280, h=720):
    """Imagem 'natural' (ruido 1/f colorido, como nuvens e folhagem): sem padroes que se repetem."""
    rng = np.random.default_rng(semente)
    canais = []
    for c in range(3):
        ruido = rng.normal(size=(h, w))
        F = np.fft.fft2(ruido)
        fy = np.fft.fftfreq(h)[:, None]
        fx = np.fft.fftfreq(w)[None, :]
        f = np.sqrt(fx * fx + fy * fy)
        f[0, 0] = 1
        img = np.real(np.fft.ifft2(F / f ** 1.1))
        img = (img - img.min()) / (img.max() - img.min())
        canais.append(img)
    rgb = (np.stack(canais, axis=2) * 255).astype(np.uint8)
    # grava como PPM (o FFmpeg le sem precisar de bibliotecas)
    with open(caminho, "wb") as f:
        f.write(b"P6 %d %d 255\n" % (w, h))
        f.write(rgb.tobytes())


def ffmpeg(*args):
    cmd = [FFMPEG, "-hide_banner", "-v", "error", "-nostdin", "-y"] + [str(a) for a in args]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg falhou:\n%s\n%s" % (" ".join(cmd), p.stderr.decode("utf-8", "replace")))


def _som(n_amostras, semente, sr=SR):
    """Notas com harmonicos, ruidos curtos e pausas, sem repeticao."""
    rng = np.random.default_rng(semente)
    x = np.zeros(n_amostras, np.float64)
    t = 0
    while t < n_amostras:
        dur = int(rng.uniform(0.12, 0.7) * sr)
        tipo = rng.random()
        k = np.arange(min(dur, n_amostras - t))
        env = np.minimum(1.0, np.minimum(k / (0.01 * sr), (len(k) - k) / (0.03 * sr) + 1e-9))
        if tipo < 0.6:
            f0 = rng.uniform(110, 1600)
            s = sum((0.6 / h) * np.sin(2 * np.pi * f0 * h * k / sr + rng.uniform(0, 6)) for h in (1, 2, 3, 5))
        elif tipo < 0.85:
            s = rng.normal(0, 0.4, len(k))
            s = np.convolve(s, np.ones(int(rng.integers(2, 30))) / 10.0, mode="same")
        else:
            s = np.zeros(len(k))
        x[t:t + len(k)] += s * env * rng.uniform(0.2, 0.8)
        t += dur
    return x / (np.abs(x).max() + 1e-9) * 0.7


def _grava_wav(caminho, x, sr=SR, canais=1, bits=24):
    x = np.clip(x, -1, 1)
    if x.ndim == 1:
        x = x[:, None]
    if bits == 24:
        v = (x * (2 ** 23 - 1)).astype(np.int32)
        b = v.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].reshape(-1)
        dados = b.tobytes()
    else:
        dados = (x * 32767).astype("<i2").tobytes()
    with wave.open(caminho, "wb") as w:
        w.setnchannels(x.shape[1])
        w.setsampwidth(bits // 8)
        w.setframerate(sr)
        w.writeframes(dados)


SRT = """1
00:00:05,000 --> 00:00:07,500
Primeira fala

2
00:00:19,000 --> 00:00:21,000
Fala que passa pela cena extra

3
00:00:40,000 --> 00:00:42,000
Fala depois
"""

CAPITULOS = """;FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=25000
title=Abertura
[CHAPTER]
TIMEBASE=1/1000
START=25000
END=60000
title=Final
"""


def gerar(pasta, n_cenas=7, dur_cena=8.0):
    os.makedirs(pasta, exist_ok=True)
    j = lambda n: os.path.join(pasta, n)
    if os.path.isfile(j("ok.txt")):
        return
    # ---- imagem do master: cenas sem a extra (base) + a extra (no ponto EXTRA_QUADRO)
    entradas = []
    filtros = ""
    for i, c in enumerate(CENAS[:n_cenas]):
        if c.startswith("@"):
            nome, mov = c[1:].split(":")
            ppm = j(nome + ".ppm")
            textura(ppm, 100 + i)
            n = int(round(dur_cena * FPS))
            z = {"parada": "1.0", "pan": "1.15", "zoom": "min(1.0+0.0015*on\\,1.4)"}[mov]
            x = {"parada": "0", "pan": "on*0.6", "zoom": "iw/2-(iw/zoom/2)"}[mov]
            entradas += ["-i", ppm]          # uma imagem so: o zoompan gera os n quadros
            filtros += ("[%d:v]zoompan=z='%s':x='%s':y='ih/2-(ih/zoom/2)':d=%d:s=640x346:fps=24000/1001,"
                        "format=yuv420p,setsar=1[c%d];" % (i, z, x, n, i))
        else:
            espec = c + (":" if "=" in c else "=") + "size=640x346:rate=24000/1001"
            entradas += ["-f", "lavfi", "-t", "%.3f" % dur_cena, "-i", espec]
            filtros += "[%d:v]format=yuv420p,setsar=1[c%d];" % (i, i)
    filtros += "".join("[c%d]" % i for i in range(n_cenas)) + "concat=n=%d:v=1:a=0[v]" % n_cenas
    ffmpeg(*entradas, "-filter_complex", filtros, "-map", "[v]", "-c:v", "ffv1", j("img_base.mkv"))
    # a cena extra: mandelbrot com um quadro branco
    ffmpeg("-f", "lavfi", "-i", "mandelbrot=size=640x346:rate=24000/1001", "-frames:v", str(EXTRA_DUR_Q),
           "-vf", "format=yuv420p,drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='eq(n\\,%d)'" % FLASH_Q,
           "-c:v", "ffv1", j("img_extra.mkv"))
    n_base = int(round(n_cenas * dur_cena * FPS))
    # ---- som do master
    dur_base = n_base / FPS
    som_base = _som(int(dur_base * SR) + SR, 1)
    som_extra = _som(int(EXTRA_DUR_Q / FPS * SR), 2) * 0.8
    t_flash = int(round(FLASH_Q / FPS * SR))
    som_extra[t_flash:t_flash + int(0.01 * SR)] = 0.9 * np.sin(2 * np.pi * 3000 * np.arange(int(0.01 * SR)) / SR)
    ponto = int(round(EXTRA_QUADRO / FPS * SR))
    # base: 5.1 eng (o som em todos os canais com pesos diferentes) e estereo por (outra "voz")
    voz = _som(len(som_base), 3) * 0.3
    m51 = np.stack([som_base * 0.8, som_base * 0.7, som_base * 0.9 + voz, som_base * 0.3, som_base * 0.5,
                    som_base * 0.4], axis=1)
    _grava_wav(j("som_base_51.wav"), m51, canais=6)
    st = np.stack([som_base * 0.8 + voz * 0.6, som_base * 0.7 + voz * 0.6], axis=1)
    _grava_wav(j("som_base_por.wav"), st, canais=2, bits=16)
    # ---- BASE (BDRemux): barras de 1.85 dentro de 640x360, GOP aberto
    with open(j("leg.srt"), "w", encoding="utf-8") as f:
        f.write(SRT)
    with open(j("cap.txt"), "w", encoding="utf-8") as f:
        f.write(CAPITULOS)
    ffmpeg("-i", j("img_base.mkv"), "-i", j("som_base_51.wav"), "-i", j("som_base_por.wav"), "-i", j("leg.srt"),
           "-f", "ffmetadata", "-i", j("cap.txt"),
           "-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:s", "-map_chapters", "4",
           "-vf", "pad=640:360:0:7:black",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
           "-x264-params", "keyint=24:min-keyint=1:open-gop=1:bframes=3:b-pyramid=strict:slices=4:bluray-compat=1",
           "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
           "-c:a:0", "flac", "-sample_fmt:a:0", "s32", "-bits_per_raw_sample:a:0", "24", "-ch_layout:a:0", "5.1(side)",
           "-c:a:1", "ac3", "-b:a:1", "192k", "-c:s", "srt",
           "-metadata:s:a:0", "language=eng", "-metadata:s:a:0", "title=English 5.1",
           "-metadata:s:a:1", "language=por", "-metadata:s:a:1", "title=Português",
           "-metadata:s:s:0", "language=por", "-metadata:s:s:0", "title=Português",
           "-disposition:a:0", "default", "-t", "%.6f" % (n_base / FPS), j("base.mkv"))
    # ---- master completo (base com a extra) para a fonte
    ffmpeg("-i", j("img_base.mkv"), "-i", j("img_extra.mkv"), "-filter_complex",
           "[0:v]trim=end_frame=%d,setpts=PTS-STARTPTS[a];[0:v]trim=start_frame=%d,setpts=PTS-STARTPTS[b];"
           "[1:v]setpts=PTS-STARTPTS[x];[a][x][b]concat=n=3:v=1:a=0[v]" % (EXTRA_QUADRO, EXTRA_QUADRO),
           "-map", "[v]", "-c:v", "ffv1", j("img_master.mkv"))
    som_master = np.concatenate([som_base[:ponto], som_extra, som_base[ponto:]])
    # a fonte tem outra mixagem: mono-ish, com outra equalizacao e um pouco de ruido
    rng = np.random.default_rng(9)
    mix = np.convolve(som_master, np.ones(3) / 3, mode="same") + rng.normal(0, 0.01, len(som_master))
    _grava_wav(j("som_master_mix.wav"), np.stack([mix * 0.9, mix * 0.8], axis=1), canais=2, bits=16)
    # ---- FONTE PAL 4:3 letterbox, 25 fps (acelerada), ampliada 2%, borrada
    r = 25 / FPS
    ffmpeg("-i", j("img_master.mkv"), "-i", j("som_master_mix.wav"),
           "-vf", "setpts=PTS/%.9f,fps=25,crop=iw*0.96:ih*0.96,scale=720:400,gblur=sigma=1.2,noise=alls=6:allf=t,"
                  "pad=720:576:0:88:black,setsar=16/15" % r,
           "-af", "asetrate=%d,aresample=48000" % int(round(48000 * r)),
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-metadata:s:a:0", "language=eng", "-r", "25", j("fonte_pal.mkv"))
    with open(j("ok.txt"), "w") as f:
        f.write("ok\n")


if __name__ == "__main__":
    import sys
    gerar(sys.argv[1] if len(sys.argv) > 1 else "midia_teste")
    print("ok")
