#!/usr/bin/env python3
"""Fotografa cada tela de um deck HTML a 1280x720, com a animação no estado final.

O deck anda por teclas: o script descobre a tecla de avançar (→; se ela não muda nada, Espaço, PageDown, ↓ ou Enter,
ou a que vier em `--tecla`) e a aperta até o deck parar: o laço só encerra depois de duas teclas seguidas em que nem a
assinatura do slide nem o hash do DOM mudaram. Fase que troca só a classe ou cresce uma barra conta
como mudança. O tempo da página é simulado (page.clock): antes de cada foto o script avança o relógio até o DOM ficar
quieto por `--quieto` ms simulados, com teto de `--espera` ms simulados, e salta dez minutos para disparar o
temporizador longo (setTimeout de 3 s ou de 6 s entra na conta, sem esperar de verdade). Há teto de teclas (`--setas`)
contra laço infinito; chegar nele, ou no teto de telas, reprova. Animação que não para (relógio, laço de
requestAnimationFrame) esgota o `--espera` em toda tela: depois de `--esgotadas` estados seguidos assim (3), o script
encerra e reprova com "animação que não para".

Saem erro de JavaScript não tratado, `console.error` e requisição que falha (arquivo ou rede), todos com código 1.
`--ignorar-url <regex>` (repetível) libera o ruído de terceiro: a requisição que falha com aquela URL e o
`console.error` que o navegador registra por causa dela deixam de reprovar.
Cada slide gera `tela-NN.png`, a foto da última fase; `--texto` grava também `tela-NN.txt` com o texto visível.

Com `--dados dados.json`, a conferência de número no DOM (conferir_dom.py) roda:
  - em cada estado do caminho com `?static=1&final=1` (o das fotos), lendo todo o texto, visível ou não;
  - em cada estado do caminho sem parâmetro (o que o cliente abre), até o contador parar; aqui o valor que não bate
    com o data-fonte só reprova se estiver visível;
  - depois de cada letra e algarismo apertados, quando o deck ouve tecla no documento, e depois do hover e do clique
    em cada elemento com data-livre="interacao".
Reprova também o slide nunca visto: o grupo de slides (`--slides`) tem de aparecer inteiro na tela ao longo do caminho.

Uso:
    python fotografar_telas.py deck.html --saida prints/ [--telas 60] [--setas 300] [--largura 1280 --altura 720]

Seletor do slide ativo: `--ativo ".slide.on, section.on, [data-ativo]"` (ajuste ao template). Se nenhum elemento casa
com o seletor, a assinatura vira o início do texto da página e o script avisa.
Depende de playwright com chromium instalado.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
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


TECLAS = ["ArrowRight", " ", "PageDown", "ArrowDown", "Enter"]
EXPLORAR = list("abcdefghijklmnopqrstuvwxyz0123456789")
PASSO = 100  # ms simulados por volta do relógio


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("html")
    ap.add_argument("--saida", default="prints")
    ap.add_argument("--largura", type=int, default=1280)
    ap.add_argument("--altura", type=int, default=720)
    ap.add_argument("--telas", type=int, default=60, help="teto de telas")
    ap.add_argument("--setas", type=int, default=300, help="teto de teclas apertadas, contra laço infinito")
    ap.add_argument("--quieto", type=int, default=400, help="ms simulados sem mudança no DOM para a tela estar pronta")
    ap.add_argument("--espera", type=int, default=8000, help="teto, em ms simulados, da espera por tela quieta")
    ap.add_argument("--esgotadas", type=int, default=3,
                    help="estados seguidos que esgotam --espera sem ficar quietos antes de reprovar por animação sem fim")
    ap.add_argument("--ignorar-url", action="append", default=[], metavar="REGEX",
                    help="não reprova a requisição que falha com essa URL, nem o console.error ligado a ela (repetível)")
    ap.add_argument("--texto", action="store_true", help="grava tela-NN.txt com o texto visível de cada tela")
    ap.add_argument("--ativo", default=".slide.on, section.on, section.ativo, [data-ativo]")
    ap.add_argument("--slides", default="section, .slide, .tela, [data-slide]",
                    help="seletor dos slides; o maior grupo de irmãos é o deck, e todos têm de ser vistos")
    ap.add_argument("--tecla", help="tecla de avançar (padrão: a primeira entre → Espaço PageDown ↓ Enter que muda a tela)")
    ap.add_argument("--dados", help="dados.json: liga a conferência de número no DOM em cada estado")
    a = ap.parse_args()

    from playwright.sync_api import sync_playwright

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import conferir_dom

    dados = None
    if a.dados:
        dados = json.loads(Path(a.dados).read_text(encoding="utf-8"))
    numeros: dict[tuple, str] = {}  # (motivo, número, trecho) -> "tela N: onde"
    livres: dict[tuple, str] = {}
    conferidos: set[str] = set()
    slides = {"total": 0, "vistos": set(), "nomes": []}

    saida = Path(a.saida)
    saida.mkdir(parents=True, exist_ok=True)
    for velho in list(saida.glob("tela-*.png")) + list(saida.glob("tela-*.txt")):
        velho.unlink()  # sobras de uma rodada anterior com mais telas
    erros: list[str] = []
    base_url = Path(a.html).resolve().as_uri()
    casou = {"ativo": False}
    motivo_fim = None
    ignorar = [re.compile(x) for x in a.ignorar_url]
    esgotadas_max = a.esgotadas
    quieto_n = max(1, a.quieto // PASSO)
    passos = max(quieto_n + 1, a.espera // PASSO)

    def liberada(*textos: str) -> bool:
        return any(rx.search(t or "") for rx in ignorar for t in textos)

    with sync_playwright() as p:
        b = p.chromium.launch()

        def abrir(query: str, reduzido: bool):
            pg = b.new_page(viewport={"width": a.largura, "height": a.altura},
                            reduced_motion="reduce" if reduzido else "no-preference")

            def ao_console(m):
                if m.type != "error":
                    return
                url = (m.location or {}).get("url", "")  # o erro de rede do navegador aponta para a URL que falhou
                if not liberada(url, m.text):
                    erros.append(f"console.error: {m.text}")

            pg.on("pageerror", lambda e: erros.append(f"erro de JavaScript: {e}"))
            pg.on("console", ao_console)
            pg.on("requestfailed", lambda r: None if liberada(r.url) else erros.append(f"requisição falhou: {r.url} ({r.failure})"))
            pg.on("response", lambda r: None if r.status < 400 or liberada(r.url) else erros.append(f"requisição {r.status}: {r.url}"))
            pg.add_init_script(conferir_dom.JS_INIT)
            pg.clock.install()
            pg.goto(base_url + query)
            pg.add_style_tag(content=CSS_FINAL)
            return pg

        def dom(pg) -> str:
            return pg.evaluate(JS_DOM)

        def assentar(pg) -> bool:
            """Avança o relógio simulado até o DOM ficar quieto; devolve se esgotou o teto. Com as animações de CSS
            desligadas e o tempo simulado, o que muda a tela muda o DOM (a fase que só troca a classe também)."""
            ultimo, parado = dom(pg), 0
            for _ in range(passos):
                pg.clock.run_for(PASSO)
                atual = dom(pg)
                if atual != ultimo:
                    ultimo, parado = atual, 0
                    continue
                parado += 1
                if parado < quieto_n:
                    continue
                pg.clock.fast_forward(600_000)  # temporizador longo dispara uma vez
                atual = dom(pg)
                if atual != ultimo:
                    ultimo, parado = atual, 0
                    continue
                return False
            return True

        def conferir_estado(pg, chave: str, rotulo: str, final: bool):
            if dados is None or chave in conferidos:
                return None
            conferidos.add(chave)
            r = conferir_dom.conferir(pg, dados, oculto_fonte=final, slides=a.slides)
            if r["erroDados"]:
                numeros.setdefault(("bloco #dados", "", r["erroDados"]), rotulo)
            elif r["embutido"] != dados:
                numeros.setdefault(("bloco #dados", "", "o <script id=\"dados\"> difere do dados.json passado"), rotulo)
            for x in r["achados"]:
                numeros.setdefault((x["motivo"], x["numero"], x["trecho"]), f"{rotulo}: {x['onde']}")
            for x in r["livres"]:
                livres.setdefault((x["motivo"], x["numero"]), rotulo)
            return r

        def ver_slides(pg):
            r = pg.evaluate("""s => { const c = [...document.querySelectorAll(s)]; const por = new Map();
              for (const x of c) { if (!por.has(x.parentNode)) por.set(x.parentNode, []); por.get(x.parentNode).push(x); }
              let g = []; for (const v of por.values()) if (v.length > g.length) g = v;
              const vis = e => { if (e.checkVisibility && !e.checkVisibility({opacityProperty: true, visibilityProperty: true})) return false;
                const r = e.getBoundingClientRect(); return r.width * r.height > 0 && r.right > 0 && r.left < innerWidth && r.bottom > 0 && r.top < innerHeight; };
              return [g.length, g.map((e, i) => vis(e) ? i : -1).filter(i => i >= 0), g.map(e => e.getAttribute('data-slide') || e.id || e.className)]; }""",
                            a.slides)
            slides["total"] = max(slides["total"], r[0])
            slides["vistos"].update(r[1])
            if len(r[2]) >= len(slides["nomes"]):
                slides["nomes"] = r[2]

        def assinatura(pg) -> str:
            achou, sig = pg.evaluate(JS_ASSINATURA, a.ativo)
            casou["ativo"] = casou["ativo"] or achou
            return sig

        def estado(pg, foto: bool):
            esgotou = assentar(pg)
            png = pg.screenshot() if foto else b""
            texto = pg.evaluate("() => document.body.innerText") if foto else ""
            return assinatura(pg), dom(pg), png, texto, esgotou

        def percorrer(pg, final: bool):
            """Anda pelo deck; devolve (telas, teclas, motivo_fim, tecla usada)."""
            nonlocal_tecla = a.tecla
            prefixo = "" if final else "sem ?final, "
            sig, h, png, txt, esgotou = estado(pg, final)
            conferir_estado(pg, ("A" if final else "B") + h, f"{prefixo}tela 1", final)
            ver_slides(pg)
            primeiro = ultimo_estado = (sig, h)
            telas = {1: (png, txt)}
            n, parados, teclas = 1, 0, 0
            esgotados = 1 if esgotou else 0
            candidatas = [nonlocal_tecla] if nonlocal_tecla else list(TECLAS)
            fim = None
            while True:
                if teclas >= a.setas:
                    fim = f"teto de setas ({a.setas} teclas) atingido antes de o deck parar"
                    break
                tecla = nonlocal_tecla or candidatas[0]
                pg.keyboard.press(tecla)
                teclas += 1
                sig, h, png, txt, esgotou = estado(pg, final)
                if not nonlocal_tecla and (sig, h) == ultimo_estado and n == 1 and ultimo_estado == primeiro:
                    candidatas.pop(0)  # esta tecla não anda: tenta a próxima
                    if candidatas:
                        continue
                    break
                nonlocal_tecla = tecla
                novo = sig != ultimo_estado[0]
                conferir_estado(pg, ("A" if final else "B") + h, f"{prefixo}tela {n + (1 if novo else 0)}", final)
                ver_slides(pg)
                esgotados = esgotados + 1 if esgotou else 0
                if esgotados >= esgotadas_max:
                    fim = (f"animação que não para: {esgotados} estados seguidos esgotaram --espera "
                           f"({a.espera} ms simulados) sem a tela ficar quieta")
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
                if novo:
                    n += 1
                    if n > a.telas:
                        fim = f"teto de telas ({a.telas}) atingido antes de o deck parar"
                        break
                telas[n] = (png, txt)
                ultimo_estado = (sig, h)
            return telas, teclas, fim, nonlocal_tecla

        def explorar(pg, teclaGlobal: bool):
            """Depois do caminho: letras e algarismos (se o deck ouve tecla no documento) e cada data-livre="interacao"."""
            if teclaGlobal:
                for k in EXPLORAR:
                    antes = dom(pg)
                    pg.keyboard.press(k)
                    pg.clock.fast_forward(600_000)
                    if dom(pg) != antes:
                        assentar(pg)
                        conferir_estado(pg, "X" + dom(pg), f"depois da tecla {k!r}", True)
            i = 0
            while True:
                total = None
                for fase in ("hover", "clique", "sair"):
                    total = pg.evaluate(conferir_dom.JS_INTERAGIR, [i, fase])
                    if total < 0:
                        break
                    assentar(pg)
                    if fase != "sair":
                        conferir_estado(pg, "X" + dom(pg), f"depois do {fase} no data-livre=\"interacao\" {i + 1}", True)
                i += 1
                if total is None or total < 0 or i >= min(total, 40):
                    break

        pg = abrir("?static=1&final=1", True)
        telas, setas, motivo_fim, tecla = percorrer(pg, True)
        if dados is not None:
            r = conferir_dom.conferir(pg, dados, slides=a.slides)
            explorar(pg, r["teclaGlobal"])
            pg2 = abrir("", False)
            if tecla:
                a.tecla = tecla
            _, _, fim2, _ = percorrer(pg2, False)
            motivo_fim = motivo_fim or (fim2 and f"sem ?final: {fim2}")
            pg2.close()
            faltam = [slides["nomes"][i] if i < len(slides["nomes"]) else str(i + 1)
                      for i in range(slides["total"]) if i not in slides["vistos"]]
            if slides["total"] >= 2 and faltam:
                numeros[("slide nunca visto no caminho pela tecla de avançar (o texto dele foi conferido, mas a tela "
                         "não): ajuste --tecla, --slides ou a navegação", "", ", ".join(map(str, faltam[:8])))] = (
                    f"{len(slides['vistos'])} de {slides['total']} slides")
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
        for (motivo, numero), onde in livres.items():
            print(f"livre ({onde}): {numero} [{motivo}]")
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
