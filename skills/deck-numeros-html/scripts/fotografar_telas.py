#!/usr/bin/env python3
"""Fotografa cada tela de um deck HTML a 1280x720, com a animação no estado final.

O deck anda por setas (→ avança uma fase e, no fim das fases, passa ao slide seguinte). O script abre a página
com `?static=1&final=1` (o template pode honrar, ver o SKILL.md), emula movimento reduzido, desliga transições e
animações por CSS e aperta → até o deck parar: o laço só encerra depois de duas setas seguidas em que nem a
assinatura do slide, nem o hash do screenshot, nem o do DOM mudaram. Fase que troca só a classe ou cresce uma barra conta como
mudança. Antes de cada foto, espera o DOM e o screenshot ficarem quietos (`--quieto`, com teto em `--espera`), para
pegar o estado final de um contador em JavaScript e não um quadro do meio. Há um teto de setas (`--setas`) contra
laço infinito; chegar nele, ou no teto de telas, reprova. Animação que não para (relógio, laço de requestAnimationFrame)
esgota o `--espera` em toda tela: depois de `--esgotadas` estados seguidos assim (3), o script encerra e reprova com
"animação que não para", em vez de gastar o `--espera` em cada uma das 300 setas.

Saem erro de JavaScript não tratado, `console.error` e requisição que falha (arquivo ou rede), todos com código 1.
`--ignorar-url <regex>` (repetível) libera o ruído de terceiro: a requisição que falha com aquela URL e o
`console.error` que o navegador registra por causa dela deixam de reprovar.
Cada slide gera `tela-NN.png`, a foto da última fase; `--texto` grava também `tela-NN.txt` com o texto visível.

Com `--dados dados.json`, cada estado novo (tela ou fase) passa também pela conferência de número no DOM
(conferir_dom.py): todo número visível precisa estar dentro de data-fonte, que bate com o JSON, ou de data-livre,
salvo o inteiro de 0 a 10 sem unidade. O bloco <script id="dados"> tem de ser igual ao arquivo. Achado reprova.

Uso:
    python fotografar_telas.py deck.html --saida prints/ [--telas 60] [--setas 300] [--largura 1280 --altura 720]

Seletor do slide ativo: `--ativo ".slide.on, section.on, [data-ativo]"` (ajuste ao template). Se nenhum elemento casa
com o seletor, a assinatura vira o início do texto da página e o script avisa.
Depende de playwright com chromium instalado.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

CSS_FINAL = "*,*::before,*::after{animation-duration:0s!important;animation-delay:0s!important;transition:none!important}"

JS_DOM = """() => {
  const s = document.documentElement.outerHTML; let h = 5381;
  for (let i = 0; i < s.length; i++) h = ((h * 33) ^ s.charCodeAt(i)) >>> 0;
  return s.length + ':' + h + ':' + document.body.innerText.length;
}"""
JS_ASSINATURA = """s => {
  const e = document.querySelector(s);
  if (e) return [true, e.getAttribute('data-slide') || e.id || e.innerText.slice(0, 80)];
  return [false, document.body.innerText.slice(0, 80)];
}"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("html")
    ap.add_argument("--saida", default="prints")
    ap.add_argument("--largura", type=int, default=1280)
    ap.add_argument("--altura", type=int, default=720)
    ap.add_argument("--telas", type=int, default=60, help="teto de telas")
    ap.add_argument("--setas", type=int, default=300, help="teto de setas apertadas, contra laço infinito")
    ap.add_argument("--quieto", type=int, default=400, help="ms sem mudança no DOM para considerar a tela pronta")
    ap.add_argument("--espera", type=int, default=4000, help="teto, em ms, da espera por tela quieta")
    ap.add_argument("--esgotadas", type=int, default=3,
                    help="estados seguidos que esgotam --espera sem ficar quietos antes de reprovar por animação sem fim")
    ap.add_argument("--ignorar-url", action="append", default=[], metavar="REGEX",
                    help="não reprova a requisição que falha com essa URL, nem o console.error ligado a ela (repetível)")
    ap.add_argument("--texto", action="store_true", help="grava tela-NN.txt com o texto visível de cada tela")
    ap.add_argument("--ativo", default=".slide.on, section.on, section.ativo, [data-ativo]")
    ap.add_argument("--dados", help="dados.json: liga a conferência de número no DOM em cada estado")
    a = ap.parse_args()

    from playwright.sync_api import sync_playwright

    dados = None
    if a.dados:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import conferir_dom

        dados = json.loads(Path(a.dados).read_text(encoding="utf-8"))
    numeros: dict[tuple, str] = {}  # (motivo, número, trecho) -> "tela N: onde"
    livres: dict[tuple, int] = {}
    conferidos: set[str] = set()

    saida = Path(a.saida)
    saida.mkdir(parents=True, exist_ok=True)
    for velho in list(saida.glob("tela-*.png")) + list(saida.glob("tela-*.txt")):
        velho.unlink()  # sobras de uma rodada anterior com mais telas
    erros: list[str] = []
    url = Path(a.html).resolve().as_uri() + "?static=1&final=1"
    casou = {"ativo": False}
    motivo_fim = None
    ignorar = [re.compile(x) for x in a.ignorar_url]

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": a.largura, "height": a.altura}, reduced_motion="reduce")

        def liberada(*textos: str) -> bool:
            return any(rx.search(t or "") for rx in ignorar for t in textos)

        def ao_console(m):
            if m.type != "error":
                return
            url = (m.location or {}).get("url", "")  # o erro de rede do navegador aponta para a URL que falhou
            if not liberada(url, m.text):
                erros.append(f"console.error: {m.text}")

        def ao_falhar(r):
            if not liberada(r.url):
                erros.append(f"requisição falhou: {r.url} ({r.failure})")

        def ao_responder(r):
            if r.status >= 400 and not liberada(r.url):
                erros.append(f"requisição {r.status}: {r.url}")

        pg.on("pageerror", lambda e: erros.append(f"erro de JavaScript: {e}"))
        pg.on("console", ao_console)
        pg.on("requestfailed", ao_falhar)
        pg.on("response", ao_responder)
        pg.goto(url)
        pg.add_style_tag(content=CSS_FINAL)

        def assinatura() -> str:
            achou, sig = pg.evaluate(JS_ASSINATURA, a.ativo)
            casou["ativo"] = casou["ativo"] or achou
            return sig

        def conferir_estado(chave: str, tela: int):
            if dados is None or chave in conferidos:
                return
            conferidos.add(chave)
            r = conferir_dom.conferir(pg, dados)
            if r["erroDados"]:
                numeros.setdefault(("bloco #dados", "", r["erroDados"]), f"tela {tela}")
            elif r["embutido"] != dados:
                numeros.setdefault(("bloco #dados", "", "o <script id=\"dados\"> difere do dados.json passado"),
                                   f"tela {tela}")
            for x in r["achados"]:
                numeros.setdefault((x["motivo"], x["numero"], x["trecho"]), f"tela {tela}: {x['onde']}")
            for x in r["livres"]:
                livres[(x["motivo"], x["numero"])] = tela

        def estado():
            """Espera o DOM e o screenshot ficarem quietos (ou o teto) e devolve
            (assinatura, chave, png, texto, esgotou), em que esgotou diz que o teto acabou sem a tela quietar."""
            inicio = desde = time.monotonic()
            esgotou = True
            ultimo = pg.evaluate(JS_DOM)
            while time.monotonic() - inicio < a.espera / 1000:
                pg.wait_for_timeout(50)
                atual = pg.evaluate(JS_DOM)
                if atual != ultimo:
                    ultimo, desde = atual, time.monotonic()
                elif time.monotonic() - desde >= a.quieto / 1000:
                    png = pg.screenshot()
                    pg.wait_for_timeout(100)
                    png2 = pg.screenshot()
                    if png == png2 and pg.evaluate(JS_DOM) == ultimo:
                        esgotou = False
                        break
                    ultimo, desde = pg.evaluate(JS_DOM), time.monotonic()
            png = pg.screenshot()
            texto = pg.evaluate("() => document.body.innerText")
            chave = hashlib.sha1(png).hexdigest() + ":" + pg.evaluate(JS_DOM)  # imagem e DOM
            return assinatura(), chave, png, texto, esgotou

        sig, h, png, txt, esgotou = estado()
        conferir_estado(h, 1)
        primeiro = ultimo_estado = (sig, h)
        telas = {1: (png, txt)}
        n, parados, setas = 1, 0, 0
        esgotados = 1 if esgotou else 0
        # Cada seta refotografa a mesma tela: a última foto antes de o slide mudar é o estado final dele.
        while True:
            if setas >= a.setas:
                motivo_fim = f"teto de setas ({a.setas}) atingido antes de o deck parar"
                break
            pg.keyboard.press("ArrowRight")
            setas += 1
            sig, h, png, txt, esgotou = estado()
            conferir_estado(h, n + (1 if sig != ultimo_estado[0] else 0))
            esgotados = esgotados + 1 if esgotou else 0
            if esgotados >= a.esgotadas:
                motivo_fim = (f"animação que não para: {esgotados} estados seguidos esgotaram --espera "
                              f"({a.espera} ms) sem a tela ficar quieta")
                telas[n] = (png, txt)
                break
            if (sig, h) == ultimo_estado:
                parados += 1
                if parados >= 2:
                    break
                continue
            parados = 0
            if (sig, h) == primeiro:
                break  # o deck deu a volta ao início
            if sig != ultimo_estado[0]:
                n += 1
                if n > a.telas:
                    motivo_fim = f"teto de telas ({a.telas}) atingido antes de o deck parar"
                    break
            telas[n] = (png, txt)
            ultimo_estado = (sig, h)
        b.close()

    nomes = []
    for i in sorted(telas):
        nome = f"tela-{i:02d}.png"
        (saida / nome).write_bytes(telas[i][0])
        if a.texto:
            (saida / f"tela-{i:02d}.txt").write_text(telas[i][1], encoding="utf-8")
        nomes.append(nome)
    print(f"{len(nomes)} telas em {saida}: {', '.join(nomes)} ({setas} setas)")
    if not casou["ativo"]:
        print(f"aviso: o seletor --ativo não achou elemento; as telas foram contadas pelo texto da página ({a.ativo!r})",
              file=sys.stderr)
    for e in dict.fromkeys(erros):
        print(e, file=sys.stderr)
    if dados is not None:
        for (motivo, numero), tela in sorted(livres.items(), key=lambda x: x[1]):
            print(f"livre (tela {tela}): {numero} [{motivo}]")
        for (motivo, numero, trecho), onde in numeros.items():
            if motivo == "bloco #dados":
                print(f"bloco #dados ({onde}): {trecho}", file=sys.stderr)
                continue
            alvo = f"{numero} em {trecho!r}" if numero and trecho else (numero or (repr(trecho) if trecho else ""))
            print(f"DOM ({onde}): {motivo}" + (f": {alvo}" if alvo else ""), file=sys.stderr)
    if motivo_fim:
        print(f"reprovado: {motivo_fim}", file=sys.stderr)
    return 1 if erros or motivo_fim or numeros else 0


if __name__ == "__main__":
    sys.exit(main())
