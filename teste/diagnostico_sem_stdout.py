# -*- coding: utf-8 -*-
"""Simula o ambiente do pythonw (sem stdout/stderr) e tenta abrir a janela.

No pythonw (usado pelos atalhos .bat) sys.stdout e sys.stderr sao None.
Qualquer print() no caminho de inicializacao explode com AttributeError e a
janela morre sem nenhuma mensagem — exatamente o sintoma relatado.
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOG = RAIZ / "erro-app.log"
sys.path.insert(0, str(RAIZ))

with open(LOG, "w", encoding="utf-8") as log:
    log.write("=== simulando pythonw: sys.stdout=None, sys.stderr=None ===\n")
    sys.stdout = None
    sys.stderr = None
    try:
        from app import App

        app = App()
        app.update_idletasks()
        app.update()
        log.write("OK: janela construida mesmo sem stdout/stderr\n")
        app.destroy()
    except BaseException:
        log.write("ERRO durante a inicializacao:\n")
        traceback.print_exc(file=log)
    log.write("fim\n")
print("teste concluido")
