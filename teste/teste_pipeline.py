# -*- coding: utf-8 -*-
"""Teste de ponta a ponta usando um video local (sem YouTube).

Roda transcricao -> analise -> legenda -> render e imprime um resumo.
Uso:  python teste/teste_pipeline.py [video] [n_cortes] [estilo]
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from cortes import analysis, render, subtitles, transcribe, util  # noqa: E402

video = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "teste" / "video_teste.mp4"
n_cortes = int(sys.argv[2]) if len(sys.argv) > 2 else 6
estilo = sys.argv[3] if len(sys.argv) > 3 else "arcoiris"
formato = sys.argv[4] if len(sys.argv) > 4 else "vertical"

t0 = time.time()
trabalho = RAIZ / "trabalho" / "teste"
trabalho.mkdir(parents=True, exist_ok=True)
meta = util.info_video(video)
print(f"Video: {video.name} {meta['largura']}x{meta['altura']} {meta['duracao']:.1f}s audio={meta['tem_audio']}")

print("\n[1] audio + transcricao")
wav = transcribe.extrair_audio(video, trabalho / "audio_teste.wav")
tra = transcribe.transcrever(wav, modelo="small", idioma="pt", dispositivo="auto")
print(f"    idioma={tra['idioma']} ({tra.get('prob_idioma', 0):.2f}) palavras={len(tra['palavras'])}")
print("    primeiras palavras:", [ (round(p['ini'],2), p['texto']) for p in tra['palavras'][:6] ])

print("\n[2] energia do audio")
energia = transcribe.energia_do_audio(wav)
print(f"    quadros={len(energia['db'])} ruido_p20={util.__dict__ and analysis and (__import__('numpy').percentile(energia['db'],20)):.1f} dB")

print("\n[3] analise")
cortes, todos = analysis.analisar(
    tra["palavras"], tra["segmentos"], energia, meta["duracao"],
    n_cortes=n_cortes, dur_alvo=75.0, dur_min=45.0, dur_max=95.0, passo=5.0,
)
print(f"    candidatos={len(todos)} escolhidos={len(cortes)}")
for i, c in enumerate(cortes, 1):
    print(f"    #{i} {util.hhmmss(c.inicio)} -> {util.hhmmss(c.fim)} ({c.duracao:.0f}s) nota {c.score}")
    print(f"        {c.motivos}")
    print(f"        \"{c.texto[:90]}...\"")

if not cortes:
    raise SystemExit("NENHUM CORTE ESCOLHIDO")

larg, alt = render.dimensoes_saida(formato, meta["largura"], meta["altura"], 1080)
print(f"\n[4] legenda {estilo} em {larg}x{alt}")
enc = render.detectar_encoder("auto")
print(f"    encoder={enc}")

saida = RAIZ / "saida_teste"
saida.mkdir(exist_ok=True)
feitos = []
for i, c in enumerate(cortes[:3], 1):
    print(f"\n[5.{i}] render corte {i}: {util.hhmmss(c.inicio)} +{c.duracao:.0f}s")
    ass = subtitles.gerar_ass(
        tra["palavras"], trabalho / f"teste_{i:02d}.ass", largura=larg, altura=alt,
        estilo=estilo, ini=c.inicio, fim=c.fim, margem_vertical_pct=0.30,
        max_palavras=3, max_chars=16,
    )
    dest = saida / f"teste_{i:02d}.mp4"
    t1 = time.time()
    render.renderizar_corte(
        video, c.inicio, c.duracao, dest, trabalho / f"corte_{i:02d}",
        ass=ass, formato=formato, dims=(larg, alt), encoder="auto", crf=20,
    )
    print(f"        ok em {time.time()-t1:.0f}s -> {dest.name} ({dest.stat().st_size/1e6:.1f} MB)")
    feitos.append(dest)

print(f"\nTOTAL {time.time()-t0:.0f}s | {len(feitos)} cortes de teste gerados em {saida}")
