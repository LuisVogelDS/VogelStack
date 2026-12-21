#!/usr/bin/env python3
"""Gera o bloco CSS de variáveis de cor a partir de `tema-papeis.json`, a única fonte dos hexadecimais.

Uso:
    python tema_css.py [tema-papeis.json]     # imprime  :root{--papel-fundo:#...;...}

O template cola essa saída no <style> (ou o montar do kit a importa) e usa `var(--papel-...)`; nunca o hexadecimal.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PADRAO = Path(__file__).resolve().parent.parent / "tema-papeis.json"


def css_de(papeis: dict[str, str]) -> str:
    return ":root{" + ";".join(f"--papel-{nome}:{cor}" for nome, cor in papeis.items()) + "}"


def main() -> int:
    arq = Path(sys.argv[1]) if len(sys.argv) > 1 else PADRAO
    print(css_de(json.loads(arq.read_text(encoding="utf-8"))["papeis"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
