#!/usr/bin/env python3
"""Verificador de texto de deck HTML (ou de palco de vídeo) com falha dura.

Lê o HTML pronto, inclusive as strings do script (de onde sai o texto das fases), e reprova:
  1. travessão (— e –);
  2. abertura encenada: "Imagine...", "Pense em...", "Você já parou para pensar...", e pergunta retórica
     como primeira frase do deck;
  3. número sem fonte de script: todo número do texto precisa existir no `dados.json` da medição
     (anos 19xx/20xx e inteiros de 0 a 10 passam; use --ignorar para o resto, declarando o motivo).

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
from html.parser import HTMLParser
from pathlib import Path

TRAVESSAO = re.compile(r"[\u2014\u2013]")
ENCENADA = re.compile(
    r"^\W*(imagine|imaginem|pense\s+(em|num|numa)|j[áa]\s+(parou|pensou)|voc[êe]\s+j[áa]\s+(parou|pensou|se\s+perguntou)"
    r"|e\s+se\s+(eu|n[óo]s)\s+(dissesse|dissessemos)|era\s+uma\s+vez)",
    re.I,
)
NUMERO = re.compile(r"(?<![\w.,])\d[\d.,]*\d|\d(?![\w])")
PULAR = {"script", "style", "noscript", "template", "svg"}


class Coleta(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.itens: list[tuple[int, str]] = []  # (linha, texto)
        self._pilha: list[str] = []
        self._script_linha = 0

    def handle_starttag(self, tag, attrs):
        self._pilha.append(tag)
        if tag == "script":
            self._script_linha = self.getpos()[0]
        for k, v in attrs:
            if k in ("title", "aria-label", "alt", "data-tip") and v and re.search(r"[A-Za-zÀ-ÿ]{2,}\s+\S", v):
                self.itens.append((self.getpos()[0], v.strip()))

    def handle_endtag(self, tag):
        if tag in self._pilha:
            while self._pilha and self._pilha.pop() != tag:
                pass

    def handle_data(self, data):
        atual = self._pilha[-1] if self._pilha else ""
        linha = self.getpos()[0]
        if atual == "script":
            for m in re.finditer(r"""(["'`])((?:\\.|(?!\1).)*?)\1""", data, re.S):
                s = m.group(2)
                if re.search(r"[A-Za-zÀ-ÿ]{2,}\s+[A-Za-zÀ-ÿ]{2,}", s) and not re.search(r"[{};=<>]|\.\w+\(", s):
                    self.itens.append((linha + data.count("\n", 0, m.start()), s.replace("\\n", " ").strip()))
            return
        if "title" in self._pilha or any(t in PULAR for t in self._pilha):
            return
        t = " ".join(data.split())
        if t:
            self.itens.append((linha, t))


def numeros_do_json(obj, acc: set[str]):
    if isinstance(obj, dict):
        for v in obj.values():
            numeros_do_json(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            numeros_do_json(v, acc)
    elif isinstance(obj, bool) or obj is None:
        return
    elif isinstance(obj, (int, float)):
        acc.update(variantes(repr(obj) if isinstance(obj, float) else str(obj)))
        if isinstance(obj, float):
            for casas in (0, 1, 2):
                acc.update(variantes(f"{obj:.{casas}f}"))
            acc.update(variantes(f"{obj * 100:.0f}"))  # proporção mostrada como %
            acc.update(variantes(f"{obj * 100:.1f}"))
    elif isinstance(obj, str):
        for m in NUMERO.finditer(obj):
            acc.update(variantes(m.group(0)))


def variantes(s: str) -> set[str]:
    """Formas comparáveis: só dígitos, e inteiro/decimal com vírgula ou ponto."""
    s = s.strip().rstrip(".,")
    out = {re.sub(r"\D", "", s)}
    d = s.replace(".", "").replace(",", ".") if re.search(r",\d{1,2}$", s) else s.replace(",", "")
    try:
        f = float(d)
        out.add(str(int(f)) if f == int(f) else repr(f))
        out.add(re.sub(r"\D", "", repr(f)))
    except ValueError:
        pass
    return {x for x in out if x}


def main() -> int:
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
    itens = c.itens

    if a.texto or a.so_texto:
        print("== TEXTO PLANO ==")
        for _, t in itens:
            print(t)
        print("== FIM ==")
        if a.so_texto:
            return 0

    erros: list[str] = []
    nome = arq.name
    for ln, t in itens:
        for m in TRAVESSAO.finditer(t):
            erros.append(f"{nome}:{ln}: travessão: {t[max(0, m.start() - 20):m.end() + 20]!r}")
        if ENCENADA.search(t):
            erros.append(f"{nome}:{ln}: abertura encenada: {t[:70]!r}")
    if itens:
        ln, t = itens[0]
        primeira = re.split(r"(?<=[.!?])\s", t, maxsplit=1)[0]
        if primeira.rstrip().endswith("?") and len(itens) > 1:
            erros.append(f"{nome}:{ln}: pergunta retórica de abertura: {primeira[:70]!r}")

    permitidos: set[str] = set()
    if a.dados:
        numeros_do_json(json.loads(Path(a.dados).read_text(encoding="utf-8")), permitidos)
    for x in a.ignorar.split(","):
        if x.strip():
            permitidos |= variantes(x)
    for ln, t in itens:
        for m in NUMERO.finditer(t):
            bruto = m.group(0)
            v = variantes(bruto)
            if v & permitidos:
                continue
            sd = re.sub(r"\D", "", bruto)
            if re.fullmatch(r"(19|20)\d\d", sd) and "." not in bruto and "," not in bruto:
                continue
            if bruto.isdigit() and int(bruto) <= 10:
                continue
            motivo = "número sem fonte no dados.json" if a.dados else "número sem fonte (falta --dados)"
            erros.append(f"{nome}:{ln}: {motivo}: {bruto} em {t[:60]!r}")

    if erros:
        print(f"REPROVADO: {len(erros)} problema(s)", file=sys.stderr)
        for e in erros:
            print(e, file=sys.stderr)
        return 1
    print(f"APROVADO: {nome} ({len(itens)} trechos de texto)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
