#!/usr/bin/env python3
"""Verificador de texto de deck HTML (ou de palco de vídeo) com falha dura.

Lê o HTML pronto, inclusive o texto de <svg> (text e tspan) e as strings do script (de onde sai o texto das fases),
e reprova:
  1. travessão: o traço longo em qualquer posição, a meia-risca entre espaços e o " -- ". A meia-risca colada de
     intervalo (5–7, 2024–2026) passa, como em scripts/check-texto.py. Escape de JavaScript ("\\u2014") é decodificado;
  2. abertura encenada na primeira frase de cada h1, h2 e p do primeiro slide ("Imagine...", "Pense em...",
     "Você já parou para pensar...") e pergunta retórica como primeira frase do deck;
  3. número sem fonte de script: todo número do texto precisa existir no `dados.json` da medição, comparado pelo valor
     com leitura pt-BR (1.240 é mil duzentos e quarenta; 12,5 é doze e meio; "1,2 mil" é 1.200 arredondado) e com a
     equivalência entre percentual e fração dos dois lados (38% e 0,38).

Não pedem fonte: anos 19xx/20xx, inteiros de 0 a 10 (contagens de estrutura), data (31/03/2026, 2026-03-31, 01/2026),
hora (14:30, 14h30), telefone (0800 123 4567, (11) 91234-5678) e versão (2.0.1, v2.0). Número por extenso
(trinta pedidos) não é lido: sai um AVISO no erro padrão, sem reprovar. Use --ignorar para o resto, declarando o motivo.

Uso:
    python verificar_texto.py deck.html --dados dados.json
    python verificar_texto.py deck.html --dados dados.json --texto     # também imprime o texto plano
    python verificar_texto.py deck.html --so-texto                     # só imprime o texto plano
    python verificar_texto.py deck.html --dados dados.json --ignorar 1280,720

Sai com 1 quando reprova, imprimindo `arquivo:linha: motivo: trecho` por problema; 0 quando passa.
Sem dependências além da biblioteca padrão.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path

# Pelo código, e não pelo caractere, para que o fonte não carregue o que procura (mesma regra do check-texto.py).
TRAVESSAO = re.compile("%s|(?:^|\\s)%s(?:\\s|$)| -- " % (chr(0x2014), chr(0x2013)))

ENCENADA = re.compile(
    r"^\W*(?:imagine|imaginem|pense\s+(?:em|num|numa)|j[áa]\s+(?:parou|pensou)"
    r"|voc[êe]\s+j[áa]\s+(?:parou|pensou|se\s+perguntou)"
    r"|e\s+se\s+(?:eu|n[óo]s)\s+(?:dissesse|dissessemos)|era\s+uma\s+vez)\b",
    re.I,
)

ESCALA = r"mil|milh(?:ão|ões|ao|oes)|mi|bilh(?:ão|ões|ao|oes)|bi|k"
NUMERO = re.compile(
    r"(?<![\w.,])(?P<n>\d[\d.,]*\d|\d)(?P<suf>\s*(?:%|por\s+cento|(?:" + ESCALA + r")\b))?",
    re.I,
)

# Pedaços que parecem número e não são medida: data, hora, telefone, versão.
ISENTO = re.compile(
    "|".join(
        [
            r"\b\d{4}-\d{2}-\d{2}\b",
            r"\b\d{4}/\d{1,2}/\d{1,2}\b",
            r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b",
            r"\b\d{1,2}/\d{4}\b",
            r"\b(?:[0-2]?\d|3[01])/(?:0?[1-9]|1[0-2])\b",
            r"\b\d{1,2}:\d{2}(?::\d{2})?\b",
            r"\b\d{1,2}h\d{2}\b",
            r"(?:\+55\s?)?\(\d{2}\)\s?9?\d{4}[-\s]?\d{4}\b",
            r"(?:\+55\s?)?(?:\b\d{2}\s)?\b9?\d{4}-\d{4}\b",
            r"\b0[3589]00[\s.-]?\d{3}[\s.-]?\d{4}\b",
            r"\bv\d+(?:\.\d+)+\b",
            r"\b\d+(?:\.\d+){2,}\b",
        ]
    )
)
MILHAR_PTBR = re.compile(r"\d{1,3}(?:\.\d{3})+")

# Número por extenso acima de dez: o verificador não o lê, então só avisa.
EXTENSO = re.compile(
    r"(?<!\d )(?<!\d)(?<!por )\b(?:onze|doze|treze|quatorze|catorze|quinze|dezesseis|dezessete|dezoito|dezenove|vinte"
    r"|trinta|quarenta|cinquenta|sessenta|setenta|oitenta|noventa|cem|cento|duzent[oa]s|trezent[oa]s|quatrocent[oa]s"
    r"|quinhent[oa]s|seiscent[oa]s|setecent[oa]s|oitocent[oa]s|novecent[oa]s|mil|milh(?:ão|ões|ao|oes)"
    r"|bilh(?:ão|ões|ao|oes))\b",
    re.I,
)

# String de script que é estilo, e não texto: função de cor ou de transformação, cor hexadecimal, unidade colada, easing.
CSS = re.compile(
    r"\b(?:rgba?|hsla?|var|calc|url|translate[XYZ3d]*|scale[XYZ]?|rotate[XYZ]?|skew[XY]?|blur|drop-shadow"
    r"|(?:repeating-)?(?:linear|radial|conic)-gradient|cubic-bezier|steps)\s*\("
    r"|#[0-9a-fA-F]{3,8}\b"
    r"|(?<![\w.])\d*\.?\d+(?:px|r?em|vh|vw|vmin|vmax|ms|deg|fr|pt|ch)\b"
    r"|\bease(?:-in)?(?:-out)?\b",
    re.I,
)

PULAR = {"script", "style", "noscript", "template"}  # dentro de <svg>, só style, script e title ficam de fora
VAZIAS = {"br", "hr", "img", "meta", "link", "input", "source", "wbr", "col", "area", "base", "embed", "param", "track"}
BLOCOS = ("h1", "h2", "p")

_ESC_JS = re.compile(r"\\(?:u\{([0-9a-fA-F]+)\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|(.))", re.S)
_SIMPLES = {"n": " ", "t": " ", "r": " ", "b": "", "f": "", "v": "", "0": ""}


def desescapar_js(s: str) -> str:
    """Decodifica os escapes de string de JavaScript (\\u2014, \\x2d, \\n, \\")."""

    def troca(m: re.Match) -> str:
        if m.group(1):
            return chr(int(m.group(1), 16))
        if m.group(2):
            return chr(int(m.group(2), 16))
        if m.group(3):
            return chr(int(m.group(3), 16))
        c = m.group(4)
        return _SIMPLES.get(c, c)

    out = _ESC_JS.sub(troca, s)
    try:  # par substituto (\ud83d\ude00) vira o caractere
        out = out.encode("utf-16", "surrogatepass").decode("utf-16")
    except UnicodeError:
        pass
    return out


def eh_texto_de_script(s: str) -> bool:
    if not re.search(r"[A-Za-zÀ-ÿ]{2,}\s+[A-Za-zÀ-ÿ]{2,}", s):
        return False
    if re.search(r"[{};=<>]|\.\w+\(", s):
        return False
    return not CSS.search(s)


class Coleta(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.itens: list[tuple[int, str]] = []  # (linha, texto)
        self.blocos: list[tuple[int, int, str, str]] = []  # (slide, linha, tag, texto) de h1, h2 e p
        self.slide = 0
        self._pilha: list[str] = []
        self._bloco: list | None = None  # [tag, linha, slide, [pedaços]]

    def _fecha_bloco(self):
        if self._bloco:
            tag, ln, sl, partes = self._bloco
            t = " ".join(" ".join(partes).split())
            if t:
                self.blocos.append((sl, ln, tag, t))
        self._bloco = None

    def close(self):
        super().close()
        self._fecha_bloco()

    def handle_starttag(self, tag, attrs):
        d = {k: (v or "") for k, v in attrs}
        if tag == "section" or "data-slide" in d or "slide" in d.get("class", "").split():
            self._fecha_bloco()
            self.slide += 1
        if tag in BLOCOS:
            self._fecha_bloco()
            self._bloco = [tag, self.getpos()[0], self.slide, []]
        if tag not in VAZIAS:
            self._pilha.append(tag)
        for k, v in d.items():
            if k in ("title", "aria-label", "alt", "data-tip") and v and re.search(r"[A-Za-zÀ-ÿ]{2,}\s+\S", v):
                self.itens.append((self.getpos()[0], v.strip()))

    def handle_endtag(self, tag):
        if tag in self._pilha:
            while self._pilha and self._pilha.pop() != tag:
                pass
        if self._bloco and self._bloco[0] == tag:
            self._fecha_bloco()

    def handle_data(self, data):
        atual = self._pilha[-1] if self._pilha else ""
        linha = self.getpos()[0]
        if atual == "script":
            for m in re.finditer(r"""(["'`])((?:\\.|(?!\1).)*?)\1""", data, re.S):
                s = desescapar_js(m.group(2)).strip()
                if eh_texto_de_script(s):
                    self.itens.append((linha + data.count("\n", 0, m.start()), s))
            return
        if "title" in self._pilha or any(t in PULAR for t in self._pilha):
            return
        t = " ".join(data.split())
        if t:
            self.itens.append((linha, t))
            if self._bloco:
                self._bloco[3].append(t)


# ---------- número: leitura pt-BR e comparação pelo valor ----------

def ler_numero(bruto: str) -> tuple[Decimal, int] | None:
    """Valor e casas decimais mostradas. `1.240` é 1240; `12,5` e `12.5` são 12,5; `1.240,50` é 1240,5."""
    n = bruto.strip().rstrip(".,")
    if not n:
        return None
    if "." in n and "," in n:
        n = n.replace(".", "").replace(",", ".") if n.rfind(",") > n.rfind(".") else n.replace(",", "")
    elif "," in n:
        n = n.replace(",", ".") if n.count(",") == 1 else n.replace(",", "")
    elif "." in n:
        if MILHAR_PTBR.fullmatch(n):
            n = n.replace(".", "")
        elif n.count(".") > 1:
            return None
    try:
        v = Decimal(n)
    except InvalidOperation:
        return None
    return v, (len(n.split(".")[1]) if "." in n else 0)


def fator_escala(suf: str) -> int:
    s = (suf or "").strip().lower()
    if s in ("mil", "k"):
        return 10**3
    if s.startswith("milh") or s == "mi":
        return 10**6
    if s.startswith("bilh") or s == "bi":
        return 10**9
    return 1


def eh_percentual(suf: str) -> bool:
    s = (suf or "").strip().lower()
    return s == "%" or s.startswith("por")


def numeros_do_json(obj, acc: list[Decimal]):
    if isinstance(obj, dict):
        for v in obj.values():
            numeros_do_json(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            numeros_do_json(v, acc)
    elif isinstance(obj, bool) or obj is None:
        return
    elif isinstance(obj, (int, float)):
        acc.append(Decimal(repr(obj)))
    elif isinstance(obj, str):
        for m in NUMERO.finditer(obj):
            r = ler_numero(m.group("n"))
            if r:
                acc.append(r[0])


def confere(valor: Decimal, casas: int, escala: int, pct: bool, fontes: list[Decimal]) -> bool:
    """O número mostrado é a fonte arredondada às casas mostradas (na escala mostrada)?"""
    q = Decimal(1).scaleb(-casas)
    for f in fontes:
        cands = [f]
        if pct:
            cands.append(f * 100)  # fonte em fração (0,38), tela em percentual (38%)
        elif abs(valor) <= 1 and escala == 1:
            cands.append(f / 100)  # fonte em percentual (38), tela em fração (0,38)
        for c in cands:
            try:
                base = c / escala
                for modo in (ROUND_HALF_UP, ROUND_HALF_EVEN):
                    if base.quantize(q, rounding=modo) == valor:
                        return True
            except InvalidOperation:
                continue
    return False


def mascarar(t: str) -> str:
    """Troca por espaços data, hora, telefone e versão, que não pedem fonte."""

    def troca(m: re.Match) -> str:
        s = m.group(0)
        if MILHAR_PTBR.fullmatch(s):  # 1.240.500 é milhar, e não versão
            return s
        return " " * len(s)

    return ISENTO.sub(troca, t)


def primeira_frase(t: str) -> str:
    return re.split(r"(?<=[.!?])\s", t, maxsplit=1)[0]


def main() -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Verificador de texto de deck HTML com falha dura.")
    ap.add_argument("html")
    ap.add_argument("--dados", help="dados.json gerado pelo script de medição")
    ap.add_argument("--ignorar", default="", help="números aceitos sem fonte, separados por vírgula")
    ap.add_argument("--texto", action="store_true", help="imprime o texto plano além de verificar")
    ap.add_argument("--so-texto", action="store_true", help="só imprime o texto plano")
    a = ap.parse_args()

    arq = Path(a.html)
    c = Coleta()
    c.feed(arq.read_text(encoding="utf-8"))
    c.close()
    itens = c.itens

    if a.texto or a.so_texto:
        print("== TEXTO PLANO ==")
        for _, t in itens:
            print(t)
        print("== FIM ==")
        if a.so_texto:
            return 0

    erros: list[str] = []
    avisos: list[str] = []
    nome = arq.name
    for ln, t in itens:
        for m in TRAVESSAO.finditer(t):
            erros.append(f"{nome}:{ln}: travessão: {t[max(0, m.start() - 20):m.end() + 20]!r}")

    # Abertura: o primeiro slide é o do primeiro h1, h2 ou p dentro de um slide (nav e cabeçalho antes não contam).
    if c.blocos:
        dentro = [b for b in c.blocos if b[0] >= 1] or c.blocos
        primeiro_slide = dentro[0][0]
        do_slide = [b for b in dentro if b[0] == primeiro_slide]
        abertura = [(ln, primeira_frase(t)) for _, ln, _, t in do_slide]
        retoricas = [do_slide[0]] + [b for b in do_slide if b[2] in ("h1", "h2")][:1]
    else:
        abertura = [(itens[0][0], primeira_frase(itens[0][1]))] if itens else []
        retoricas = [(0, itens[0][0], "", itens[0][1])] if itens else []
    for ln, frase in abertura:
        if ENCENADA.search(frase):
            erros.append(f"{nome}:{ln}: abertura encenada: {frase[:70]!r}")
    vistos = set()
    for _, ln, _, t in retoricas:
        frase = primeira_frase(t)
        if (ln, frase) in vistos:
            continue
        vistos.add((ln, frase))
        if frase.rstrip().endswith("?") and len(itens) > 1:
            erros.append(f"{nome}:{ln}: pergunta retórica de abertura: {frase[:70]!r}")

    fontes: list[Decimal] = []
    if a.dados:
        numeros_do_json(json.loads(Path(a.dados).read_text(encoding="utf-8")), fontes)
    for x in a.ignorar.split(","):
        r = ler_numero(x) if x.strip() else None
        if r:
            fontes.append(r[0])

    for ln, t in itens:
        for m in EXTENSO.finditer(t):
            avisos.append(f"{nome}:{ln}: número por extenso não é verificado: {m.group(0)!r} em {t[:60]!r}")
        for m in NUMERO.finditer(mascarar(t)):
            bruto, suf = m.group("n"), m.group("suf")
            lido = ler_numero(bruto)
            escala = fator_escala(suf)
            if lido and confere(lido[0], lido[1], escala, eh_percentual(suf), fontes):
                continue
            if re.fullmatch(r"(19|20)\d\d", bruto):
                continue
            if bruto.isdigit() and int(bruto) <= 10 and escala == 1:
                continue
            motivo = "número sem fonte no dados.json" if a.dados else "número sem fonte (falta --dados)"
            erros.append(f"{nome}:{ln}: {motivo}: {m.group(0).strip()} em {t[:60]!r}")

    for av in dict.fromkeys(avisos):
        print(f"AVISO {av}", file=sys.stderr)
    if erros:
        print(f"REPROVADO: {len(erros)} problema(s)", file=sys.stderr)
        for e in erros:
            print(e, file=sys.stderr)
        return 1
    print(f"APROVADO: {nome} ({len(itens)} trechos de texto)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
