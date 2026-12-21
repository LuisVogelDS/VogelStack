#!/usr/bin/env python3
"""Verificação do deck HTML num comando só: estático, literal em script e número no DOM, com um resultado e um código.

1. Estático (verificar_texto.py): travessão, abertura encenada e número por extenso, sobre todo texto do fonte.
2. Literal em script, como apoio: o DOM é o que vale, e daqui só reprova a série clara de dados, lida por tokenizador
   (string, template, comentário e regex literal não se confundem): lista ou objeto com 2 ou mais números acima de 10
   (data:[12,45,78], {"pedidos":777,"perdas":913}), salvo configuração, que é a lista ou o objeto cujo nome ou cujas
   chaves são de layout, tempo ou cor (largura, altura, delays, cor, palco, cfg...). O resto sai como aviso: chave
   value, data ou y com número, número somado a texto ("Foram "+777) ou numa lacuna (`${777}`), texto de script com
   número ("Foram 777 pedidos") e <script src> externo, que não se varre.
   `--ignorar TRECHO=MOTIVO` (repetível) libera o achado que cai dentro daquele trecho do script (por exemplo
   'serie = [12, 45]=amostra do exemplo'), e o relatório lista o motivo; o valor solto (1280=...) não vale mais, pois
   liberava o número em todo lugar.
3. DOM (fotografar_telas.py --dados): cada tela e fase no estado final, com a regra de data-fonte e data-livre
   (ver conferir_dom.py), o canvas, o contador de CSS e o bloco #dados igual ao dados.json.

Uso:
    python verificar_deck.py deck.html --dados dados.json [--saida prints/] [--texto] [--ativo SELETOR]
                             [--ignorar 'TRECHO=MOTIVO'] [--ignorar-extenso] [--ignorar-url REGEX]

Sai com 1 se qualquer parte reprovar, e com 0 só quando as três passam (aviso não reprova). Sem playwright, a parte do DOM não roda e o
deck reprova: número que ninguém conferiu não passa.
"""
from __future__ import annotations

import argparse
import html as html_mod
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from verificar_texto import (  # noqa: E402
    JS_TIPOS, desescapar_js, lexar_js, limpar_texto_de_script, ler_numero, valor_num_js,
)

import re  # noqa: E402

CHAVES_SERIE = {"value", "data", "y"}
NUM_TEXTO = re.compile(r"(?<![\d.,])\d[\d.,]*\d|(?<![\d.,])\d")


class Scripts(HTMLParser):
    """Os scripts de JavaScript do deck (sem o #dados nem o HTML guardado) e os atributos on*."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.codigos: list[tuple[int, str]] = []
        self.externos: list[tuple[int, str]] = []
        self._atual: list | None = None

    def handle_starttag(self, tag, attrs):
        d = {k: (v or "") for k, v in attrs}
        for k, v in d.items():
            if k.startswith("on") and v:
                self.codigos.append((self.getpos()[0], v))
        if tag == "script" and d.get("src"):
            self.externos.append((self.getpos()[0], d["src"]))
        if tag == "script" and d.get("type", "").strip().lower() in JS_TIPOS and d.get("id") != "dados":
            self._atual = [self.getpos()[0], []]

    def handle_data(self, data):
        if self._atual is not None:
            self._atual[1].append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._atual is not None:
            self.codigos.append((self._atual[0], "".join(self._atual[1])))
            self._atual = None


CONFIG = {
    "cfg", "config", "conf", "opcoes", "options", "largura", "altura", "width", "height", "w", "h", "x", "y", "z", "top",
    "left", "right", "bottom", "delay", "delays", "atraso", "atrasos", "dur", "duracao", "duracoes", "duration",
    "durations", "ms", "tempo", "tempos", "timeout", "intervalo", "cor", "cores", "color", "colors", "rgb", "rgba", "hsl",
    "palco", "stage", "tam", "tamanho", "size", "sizes", "margem", "margin", "padding", "pad", "raio", "radius",
    "viewbox", "escala", "scale", "zoom", "fps", "passo", "step", "offset", "pos", "posicao", "posicoes", "ponto",
    "pontos", "coord", "coords", "font", "fontsize", "ease", "easing", "bezier", "curva", "breakpoint", "breakpoints",
    "limiar", "threshold", "grade", "grid", "colunas", "cols", "linhas", "rows", "length",
}


def eh_config(nome: str | None) -> bool:
    """O nome (ou a primeira parte dele, em camelCase ou snake_case) é de layout, tempo ou cor."""
    if not nome:
        return False
    primeira = re.split(r"[_\-]|(?<=[a-z0-9])(?=[A-Z])", nome.strip("'\""))[0].lower()
    return primeira in CONFIG or nome.lower() in CONFIG


def literais(src: str) -> list[tuple[int, str, list[float], bool]]:
    """(posição, motivo, números, reprova) de cada literal que parece dado; só a série fora de configuração reprova."""
    toks = lexar_js(src)
    out: list[tuple[int, str, list[float], bool]] = []
    pilha: list[list] = []  # [abre, posição, números acima de 10 como elemento direto, nome, chaves desses números]

    def tipo(k):
        return toks[k][0] if 0 <= k < len(toks) else None

    def txt(k):
        return toks[k][1] if 0 <= k < len(toks) else None

    for k, (t, v, pos) in enumerate(toks):
        if t == "op" and v in ("[", "{"):
            nome = txt(k - 2) if txt(k - 1) in ("=", ":") and tipo(k - 2) in ("id", "str") else None
            pilha.append([v, pos, [], nome, []])
        elif t == "op" and v in ("]", "}"):
            if pilha:
                abre, p0, nums, nome, chaves = pilha.pop()
                if len(nums) >= 2:
                    config = eh_config(nome) or (chaves and all(eh_config(c) for c in chaves))
                    if config:
                        out.append((p0, f"lista de configuração ({nome or ', '.join(chaves)})", nums, False))
                    else:
                        out.append((p0, "série de números no script (lista ou objeto)", nums, True))
        elif t == "num":
            x = valor_num_js(v)
            if x is None or abs(x) <= 10:
                continue
            a, d = k - 1, k + 1
            if txt(a) == "-" and tipo(a) == "op":
                a -= 1
            elemento = txt(a) in ("[", ",", ":", "{") and txt(d) in (",", "]", "}")
            if elemento and pilha:
                pilha[-1][2].append(x)
                if txt(a) == ":" and tipo(a - 1) in ("id", "str"):
                    pilha[-1][4].append(txt(a - 1))
            if txt(a) == ":" and tipo(a - 1) in ("id", "str") and txt(a - 1) in CHAVES_SERIE:
                out.append((pos, f"chave {txt(a - 1)} com número no script", [x], False))
            elif (txt(a) == "+" and tipo(a - 1) in ("str", "tpl_fim")) or (txt(d) == "+" and tipo(d + 1) in ("str", "tpl_ini")):
                out.append((pos, "número somado a texto no script", [x], False))
            elif txt(a) == "${" and txt(d) == "}$":
                out.append((pos, "número sozinho numa lacuna de template", [x], False))
        elif t in ("str", "tpl"):
            s = limpar_texto_de_script(html_mod.unescape(desescapar_js(v)).strip())
            if s is None:
                continue
            nums = []
            for m in NUM_TEXTO.finditer(s):
                r = ler_numero(m.group(0))
                if r and abs(r[0]) > 10:
                    nums.append(float(r[0]))
            if nums:
                out.append((pos, f"texto de script com número: {s[:60]!r}", nums, False))
    return out


def ecoar(r: subprocess.CompletedProcess):
    """Repassa a saída de uma parte: o que ela pôs no erro padrão vai ao erro padrão."""
    if r.stdout.strip():
        print(r.stdout.strip(), flush=True)
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr, flush=True)


def main() -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("html")
    ap.add_argument("--dados", required=True, help="dados.json gerado pelo script de medição")
    ap.add_argument("--saida", help="pasta das fotos (padrão: uma pasta temporária)")
    ap.add_argument("--texto", action="store_true", help="grava tela-NN.txt e imprime o texto plano do fonte")
    ap.add_argument("--ativo", help="seletor do slide ativo, repassado ao fotografar_telas.py")
    ap.add_argument("--ignorar", action="append", default=[], metavar="TRECHO=MOTIVO",
                    help="trecho de script cujo achado se libera, com o motivo (repetível)")
    ap.add_argument("--ignorar-extenso", action="store_true", help="não reprova número por extenso")
    ap.add_argument("--ignorar-url", action="append", default=[], metavar="REGEX")
    a = ap.parse_args()

    arq = Path(a.html)
    falhou = False
    py = [sys.executable, "-X", "utf8"]

    print("== 1. estático: travessão, abertura, extenso ==", flush=True)
    cmd = py + [str(AQUI / "verificar_texto.py"), str(arq)]
    if a.ignorar_extenso:
        cmd.append("--ignorar-extenso")
    if a.texto:
        cmd.append("--texto")
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    ecoar(r)
    falhou |= r.returncode != 0

    print("== 2. literal em script (apoio: reprova só a série de dados) ==", flush=True)
    trechos: list[tuple[str, str]] = []
    for item in a.ignorar:
        trecho, _, motivo = item.rpartition("=")
        if not trecho.strip() or not motivo.strip():
            print(f"--ignorar precisa de TRECHO=MOTIVO: {item!r}", file=sys.stderr)
            return 2
        if ler_numero(trecho.strip()):
            print(f"--ignorar vale por trecho, e não pelo valor solto: passe o trecho em volta do número, como "
                  f"'palco = [1280, 720]=tamanho do palco' ({item!r})", file=sys.stderr)
            return 2
        trechos.append((trecho, motivo.strip()))
    p = Scripts()
    p.feed(arq.read_text(encoding="utf-8"))
    p.close()
    achou, usados = 0, set()
    for linha, src in p.externos:
        print(f"aviso: {arq.name}:{linha}: <script src=\"{src}\"> externo não é varrido (o DOM confere o que ele mostra)")
    for linha, codigo in p.codigos:
        for pos, motivo, nums, reprova in literais(codigo):
            ln = linha + codigo.count("\n", 0, pos)
            fmt = ", ".join(f"{x:g}" for x in nums)
            dono = None
            for trecho, mot in trechos:
                ini = codigo.find(trecho)
                while ini >= 0:
                    if ini <= pos < ini + len(trecho):
                        dono = (trecho, mot)
                        break
                    ini = codigo.find(trecho, ini + 1)
                if dono:
                    break
            if dono:
                usados.add(dono[0])
                print(f"{arq.name}:{ln}: liberado ({dono[1]}): {motivo}: {fmt}")
            elif reprova:
                achou += 1
                print(f"{arq.name}:{ln}: {motivo}: {fmt}", file=sys.stderr)
            else:
                print(f"aviso: {arq.name}:{ln}: {motivo}: {fmt}")
    for trecho, _ in trechos:
        if trecho not in usados:
            print(f"aviso: --ignorar {trecho!r} não cobriu nenhum achado")
    print("REPROVADO" if achou else "APROVADO", flush=True)
    falhou |= achou > 0

    print("== 3. DOM: número, canvas e bloco #dados em cada tela e fase ==", flush=True)
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("REPROVADO: playwright ausente; sem ele o número não se confere (pip install playwright e "
              "python -m playwright install chromium)", file=sys.stderr)
        return 1
    saida = a.saida or tempfile.mkdtemp(prefix="deck-prints-")
    cmd = py + [str(AQUI / "fotografar_telas.py"), str(arq), "--saida", saida, "--dados", a.dados]
    if a.texto:
        cmd.append("--texto")
    if a.ativo:
        cmd += ["--ativo", a.ativo]
    for u in a.ignorar_url:
        cmd += ["--ignorar-url", u]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    ecoar(r)
    print("REPROVADO" if r.returncode else "APROVADO")
    falhou |= r.returncode != 0

    print()
    if falhou:
        print(f"DECK REPROVADO: {arq.name}", file=sys.stderr)
        return 1
    print(f"DECK APROVADO: {arq.name} (fotos em {saida})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
