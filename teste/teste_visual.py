# -*- coding: utf-8 -*-
"""Teste visual das legendas: gera cartoes com cada estilo para conferir o visual.

Uso: python teste/teste_visual.py [estilo] [formato]
Gera saida_teste/visual_<estilo>.mp4 e imprime os frames extraidos.
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from cortes import render, subtitles, transcribe, util  # noqa: E402

estilo = sys.argv[1] if len(sys.argv) > 1 else "referencia"
formato = sys.argv[2] if len(sys.argv) > 2 else "quadrado"

video = RAIZ / "teste" / "video_teste.mp4"
meta = util.info_video(video)


def achar_audio() -> Path:
    candidatos = sorted((RAIZ / "trabalho").glob("**/audio*.wav"), key=lambda p: p.stat().st_size, reverse=True)
    if candidatos:
        return candidatos[0]
    return transcribe.extrair_audio(video, RAIZ / "trabalho" / "teste" / "audio_teste.wav")

# reaproveita a transcricao em cache quando existir
import json

cache = RAIZ / "trabalho" / "transcricao.json"
if cache.exists():
    palavras = json.loads(cache.read_text(encoding="utf-8"))["transcricao"]["palavras"]
    print(f"usando transcricao em cache ({len(palavras)} palavras)")
else:
    print("transcrevendo...")
    tra = transcribe.transcrever(achar_audio(), modelo="small", idioma="pt")
    palavras = tra["palavras"]

larg, alt = render.dimensoes_saida(formato, meta["largura"], meta["altura"], 1080)
ini, dur = 60.0, 14.0
trab = RAIZ / "trabalho" / f"visual_{estilo}"
ass = subtitles.gerar_ass(palavras, trab / "legenda.ass", largura=larg, altura=alt,
                          estilo=estilo, ini=ini, fim=ini + dur, margem_vertical_pct=None)
dest = RAIZ / "saida_teste" / f"visual_{estilo}_{formato}.mp4"
render.renderizar_corte(video, ini, dur, dest, trab, ass=ass, formato=formato,
                        dims=(larg, alt), encoder="auto", crf=20)

frames = []
for ts in (2.0, 5.0, 8.0, 11.0):
    f = RAIZ / "saida_teste" / f"visual_{estilo}_{int(ts)}s.png"
    util.executar([util.ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error",
                   "-ss", str(ts), "-i", str(dest), "-frames:v", "1", str(f)])
    frames.append(f)
print("VIDEO:", dest)
for f in frames:
    print("FRAME:", f)
