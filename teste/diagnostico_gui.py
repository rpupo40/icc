# -*- coding: utf-8 -*-
"""Reproduz a inicializacao da janela em modo pythonw (sem console) e grava qualquer erro.

Uso: .venv\\Scripts\\pythonw.exe teste/diagnostico_gui.py
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOG = RAIZ / "erro-app.log"
sys.path.insert(0, str(RAIZ))

with open(LOG, "w", encoding="utf-8") as log:
    log.write(f"stdout inicial: {sys.stdout!r}\n")
    log.write(f"stderr inicial: {sys.stderr!r}\n")
    log.flush()
    try:
        from app import App

        app = App()
        app.update_idletasks()
        app.update()
        log.write("OK: janela construida e desenhada com sucesso\n")
        app.destroy()
    except BaseException:
        log.write("ERRO ao construir a janela:\n")
        traceback.print_exc(file=log)
    log.write("fim\n")
print("diagnostico concluido")
