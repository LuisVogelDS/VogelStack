#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Hook PostToolUse (Write|Edit): regenera o MEMORY.md de pasta de memoria com a marca.

Sai sem efeito quando o caminho nao esta em .claude/projects/*/memory/ ou quando a
pasta nao tem a marca do gerador. A logica mora em ferramentas/memoria/indice_memoria.py.

Desligado em hooks/hooks.json ate a revisao dos achados. Para ligar, o bloco e um PostToolUse
com matcher "Write|Edit", command `python "${CLAUDE_PLUGIN_ROOT}/hooks/memoria-indice.py"` e
timeout 15, sem statusMessage (sem `if` por caminho, a mensagem apareceria em todo Write).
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
