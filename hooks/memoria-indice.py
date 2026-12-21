#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Hook PostToolUse (Write|Edit): regenera o MEMORY.md de pasta de memoria com a marca.

Sai sem efeito quando o caminho nao esta em .claude/projects/*/memory/ ou quando a
pasta nao tem a marca do gerador. A logica mora em ferramentas/memoria/indice_memoria.py.
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "ferramentas", "memoria"))

try:
    import indice_memoria
except Exception:
    sys.exit(0)

sys.exit(indice_memoria.cmd_hook())
