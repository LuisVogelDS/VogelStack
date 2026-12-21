#!/usr/bin/env python3
"""Fotografa cada tela de um deck HTML a 1280x720, com a animação no estado final.

O deck anda por setas (→ avança uma fase e, no fim das fases, passa ao slide seguinte). O script abre a página
com `?static=1&final=1` (o template pode honrar), emula movimento reduzido, desliga transições e animações por CSS
e, a cada tela, aperta → até o slide mudar, fotografando antes de passar (estado final das fases).
Também sai com 1 se a página lançar erro de JavaScript.

Uso:
    python fotografar_telas.py deck.html --saida prints/ [--telas 40] [--largura 1280 --altura 720]

Seletor do slide ativo: `--ativo ".slide.on, section.on, [data-ativo]"` (ajuste ao template).
Depende de playwright com chromium instalado.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

CSS_FINAL = "*,*::before,*::after{animation-duration:0s!important;animation-delay:0s!important;transition:none!important}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("html")
    ap.add_argument("--saida", default="prints")
    ap.add_argument("--largura", type=int, default=1280)
    ap.add_argument("--altura", type=int, default=720)
    ap.add_argument("--telas", type=int, default=60, help="teto de telas, contra laço infinito")
    ap.add_argument("--ativo", default=".slide.on, section.on, section.ativo, [data-ativo]")
    a = ap.parse_args()

    from playwright.sync_api import sync_playwright

    saida = Path(a.saida)
    saida.mkdir(parents=True, exist_ok=True)
    erros: list[str] = []
    url = Path(a.html).resolve().as_uri() + "?static=1&final=1"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": a.largura, "height": a.altura}, reduced_motion="reduce")
        pg.on("pageerror", lambda e: erros.append(str(e)))
        pg.goto(url)
        pg.add_style_tag(content=CSS_FINAL)
        pg.wait_for_timeout(300)

        def assinatura():
            return pg.evaluate(
                "s => { const e = document.querySelector(s); return e ? (e.getAttribute('data-slide') || e.id || e.innerText.slice(0, 80)) : document.body.innerText.slice(0, 80) }",
                a.ativo,
            )

        vistas, ultima, parados, n = [], None, 0, 0
        # A cada aperto de seta, refotografa a mesma tela: o último print antes de o slide mudar é o estado final.
        while n <= a.telas:
            sig = assinatura()
            if sig != ultima:
                n += 1
                ultima, parados = sig, 0
                if n > a.telas:
                    break
            arq = saida / f"tela-{n:02d}.png"
            pg.screenshot(path=str(arq))
            if arq.name not in vistas:
                vistas.append(arq.name)
            antes = pg.evaluate("() => document.body.innerText")
            pg.keyboard.press("ArrowRight")
            pg.wait_for_timeout(120)
            if assinatura() == sig and pg.evaluate("() => document.body.innerText") == antes:
                parados += 1
                if parados >= 2:
                    break
        b.close()
    print(f"{len(vistas)} telas em {saida}: {', '.join(vistas)}")
    for e in erros:
        print(f"erro de JavaScript: {e}", file=sys.stderr)
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
