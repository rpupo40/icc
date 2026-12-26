# -*- coding: utf-8 -*-
"""Compara os nomes de arquivo gerados para os cortes de um relatorio.

Uso: python teste/teste_nomes.py [pasta_de_saida]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from cortes import util  # noqa: E402

pasta = Path(sys.argv[1]) if len(sys.argv) > 1 else RAIZ / "saida_exemplo"
dados = json.loads((pasta / "relatorio-cortes.json").read_text(encoding="utf-8"))

print("=== nomes de arquivo a partir da fala de cada corte ===")
maior = 0
for c in dados["cortes"]:
    antigo = Path(c["arquivo"]).stem
    novo = f"{c['numero']:02d}_{util.slug_de_fala(c['texto'])}.mp4"
    maior = max(maior, len(novo))
    print(f"\n  corte {c['numero']:02d}  ({c['duracao']:.0f}s, nota {c['nota']})")
    print(f"    antes : {antigo}.mp4")
    print(f"    depois: {novo}")
    print(f"    fala  : {c['texto'][:78]}...")
print(f"\nmaior nome gerado: {maior} caracteres (limite pratico do Windows: ~200)")
