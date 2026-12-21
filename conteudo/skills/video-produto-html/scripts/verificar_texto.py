#!/usr/bin/env python3
"""Verificador de texto de deck HTML (ou de palco de vídeo) com falha dura.

Lê o HTML pronto, inclusive o texto de <svg> (text e tspan), as strings do script (de onde sai o texto das fases, com a
marcação <tag> tirada e a lacuna ${...} aberta), atributos de texto (title, aria-label, alt, placeholder, value, data-*,
<meta content>), o `content:` de CSS com letras e o <noscript>, e reprova:
  1. travessão: o traço longo em qualquer posição, a meia-risca entre espaços e o " -- ". A meia-risca colada de
     intervalo (5–7, 2024–2026) passa, como em scripts/check-texto.py. Escape de JavaScript ("\\u2014"), entidade
     (&mdash;) e escape de CSS ("\\2014") são decodificados, e toda string do script é vista, mesmo a de uma palavra só;
  2. abertura encenada na primeira frase de cada h1, h2 e p do primeiro slide ("Imagine...", "Pense em...",
     "Você já parou para pensar...") e pergunta retórica como primeira frase do deck;
  3. número sem fonte de script: todo número do texto precisa existir no `dados.json` da medição, comparado pelo valor
     com leitura pt-BR (1.240 é mil duzentos e quarenta; 12,5 é doze e meio; "1,2 mil" é 1.200 arredondado) e com a
     equivalência entre percentual e fração (38% e 0,38; a fração em percentual só vale para fonte inteira de 0 a 100).
     Só entra como fonte o valor numérico do JSON ou a string que seja só número, e "1 mil" (sem casa decimal)
     só aceita fonte que não seja exata se o texto marcar o arredondamento ("cerca de 1 mil").

Na dúvida o verificador verifica: falso positivo se resolve com --ignorar, falso negativo vai ao cliente.
Não pedem fonte: anos 19xx/20xx e inteiros de 0 a 10 sem unidade (8% e R$ 5 pedem), data válida (31/03/2026,
2026-03-31, 01/2026; dia/mês ou mês/ano só quando não vem palavra de contagem depois, como em "12/10 pedidos"),
hora (14:30, 14h30), telefone (0800 123 4567, (11) 91234-5678, 91234-5678, ou com "tel:" antes; 1500-2000 é faixa e
pede fonte) e versão (2.0.1, v2.0). Número por extenso (trinta pedidos) não é lido: sai um AVISO no erro padrão, sem
reprovar. Use --ignorar para o resto, declarando o motivo.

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
import html
import json
import re
import sys
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path

# Pelo código, e não pelo caractere, para que o fonte não carregue o que procura (mesma regra do check-texto.py).
TRAVESSAO = re.compile("%s|(?:^|\\s)%s(?:\\s|$)| -- " % (chr(0x2014), chr(0x2013)))

ENCENADA = re.compile(
    r"^\W*(?:imagine|imaginem|imagin(?:emos|amos)\b|pense\s+(?:em|num|numa)|j[áa]\s+(?:parou|pensou)"
    r"|voc[êe]\s+j[áa]\s+(?:parou|pensou|se\s+perguntou)"
    r"|e\s+se\s+(?:eu|n[óo]s)\s+(?:dissesse|dissessemos)|era\s+uma\s+vez)\b",
    re.I,
)

ESCALA = r"mil|milh(?:ão|ões|ao|oes)|mi|bilh(?:ão|ões|ao|oes)|bi|k"
NUMERO = re.compile(
    r"(?<![\w.,])(?P<n>\d[\d.,]*\d|\d)(?P<suf>\s*(?:%|por\s+cento|(?:" + ESCALA + r")\b))?",
    re.I,
)

# Pedaços que parecem número e não são medida: data, hora, telefone, versão. Data e hora curtas (12/10, 14:30) são razão
# quando vem palavra de contagem depois ("12/10 pedidos"); só valem com fim de frase, pontuação ou conector.
_MES = r"(?:0?[1-9]|1[0-2])"
_DIA = r"(?:0?[1-9]|[12]\d|3[01])"
_ANO = r"(?:19|20)\d{2}"
_HORA = r"(?:[01]?\d|2[0-3])"
_FIM = r"(?=\s*$|\s*[,;:!?)\]\"'»]|\.(?:\s|$)|\s+(?:%s)\b)"
FIM_DATA = _FIM % "e|ou|a|à|às|as|até|ate|para|foi|é|era|já|ja|quando|como|se"
FIM_HORA = _FIM % "e|ou|a|à|às|as|até|ate|para|de|do|da|em|no|na|ao|foi|é|era|já|ja|quando|como|se"
ISENTO = re.compile(
    "|".join(
        [
            rf"\b{_ANO}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])\b",
            rf"\b{_ANO}/{_MES}/{_DIA}\b",
            rf"\b{_DIA}(?P<sep>[/.-]){_MES}(?P=sep)(?:{_ANO}|\d{{2}})\b",
            rf"\b{_MES}/{_ANO}\b" + FIM_DATA,
            rf"\b{_DIA}/{_MES}\b" + FIM_DATA,
            rf"\b{_HORA}:[0-5]\d:[0-5]\d\b",
            rf"\b{_HORA}:[0-5]\d\b" + FIM_HORA,
            rf"\b{_HORA}h[0-5]\d\b",
            r"(?:\+55\s?)?\(\d{2}\)\s?9?\d{4}[-\s]?\d{4}\b",
            r"\+55\s?\d{2}\s?9?\d{4}[-\s]?\d{4}\b",
            r"\b\d{2}\s9?\d{4}-\d{4}\b",  # DDD e número; 1500-2000 sozinho é faixa
            r"\b9\d{4}-\d{4}\b",  # celular com o prefixo 9
            r"(?i:\b(?:tel|telefone|fone|cel|celular|whats(?:app)?|zap|contato|ligue|ligar)\b[\s.:]*)\d{4}-\d{4}\b",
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

# Estilo dentro de string de script. Só o trecho que casa sai; o resto da string segue sendo lido.
_FUNCOES_CSS = (
    r"rgba?|hsla?|var|calc|url|translate[XYZ3d]*|scale[XYZ]?|rotate[XYZ]?|skew[XY]?|blur|drop-shadow"
    r"|(?:repeating-)?(?:linear|radial|conic)-gradient|cubic-bezier|steps"
)
CSS_FUNCAO = re.compile(
    r"\b(?:" + _FUNCOES_CSS + r")\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)", re.I
)
CSS_UNIDADE = re.compile(r"(?<![\w.])\d*\.?\d+(?:px|r?em|vh|vw|vmin|vmax|ms|s|deg|fr|pt|ch)\b", re.I)
CSS_EASE = re.compile(r"\bease(?:-in)?(?:-out)?\b", re.I)
CSS_HEX_LETRA = re.compile(r"#(?=[0-9a-f]*[a-f])[0-9a-f]{3,8}\b", re.I)  # #fff, #1a2b3c
CSS_HEX_NUM = re.compile(r"#[0-9]{3,8}\b")  # #777 também é "número 777": só sai se o resto da string for estilo
VOCAB_CSS = {"solid", "dashed", "dotted", "double", "none", "auto", "inherit", "initial", "transparent", "inset",
             "outset", "ridge", "groove", "currentcolor"}
LACUNA = re.compile(r"\$?\{[^{}]*\}")  # ${mes} e {mes}: o valor entra em tempo de execução
MARCACAO = re.compile(r"</?[A-Za-z][^<>]*>|<!--.*?-->", re.S)
MOEDA = re.compile(r"R\$|US\$|[$€£]")
PALAVRA = re.compile(r"[A-Za-zÀ-ÿ]{2,}")

PULAR = {"script", "style"}  # dentro de <svg>, só style, script e title ficam de fora; noscript e template são lidos
ATRIBUTO_TEXTO = {"title", "aria-label", "aria-description", "alt", "placeholder", "value", "label", "data-tip"}
CONTENT_CSS = re.compile(r"""content\s*:\s*(["'])((?:\\.|(?!\1).)*)\1""", re.I | re.S)
_ESC_CSS = re.compile(r"\\(?:([0-9a-fA-F]{1,6})\s?|(.))", re.S)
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


def decodificar_css(s: str) -> str:
    """Decodifica os escapes de string de CSS (\\2014, \\22)."""
    return _ESC_CSS.sub(lambda m: chr(int(m.group(1), 16)) if m.group(1) else m.group(2), s)


def limpar_texto_de_script(s: str) -> str | None:
    """O texto que o cliente leria numa string de script, ou None quando a string não é texto.

    Tira a lacuna (${mes}), a marcação (<b>) e, só no trecho que casa, o estilo (rgba(...), 300ms, ease, #fff).
    Conta como texto a string com duas palavras, a com número e uma palavra (ou moeda) e o percentual sozinho (777%).
    """
    t = MARCACAO.sub(" ", LACUNA.sub(" ", s))
    antes = None
    while antes != t:  # função dentro de função, de fora para dentro
        antes = t
        t = CSS_FUNCAO.sub(" ", t)
    t = CSS_EASE.sub(" ", CSS_UNIDADE.sub(" ", t))
    t = CSS_HEX_LETRA.sub(" ", t)
    if all(p.lower() in VOCAB_CSS for p in PALAVRA.findall(t)):
        t = CSS_HEX_NUM.sub(" ", t)
    t = " ".join(t.split())
    if re.fullmatch(r"\d[\d.,]*\s*%", t):
        return None if t.rstrip("% ") in ("0", "100") else t  # 0% e 100% são largura de CSS
    if len(t.split()) < 2:
        return None
    palavras = PALAVRA.findall(t)
    if len(palavras) >= 2 or (re.search(r"\d", t) and (palavras or MOEDA.search(t))):
        return t
    return None


def strings_de_script(src: str):
    """Cada literal de string do script como (posição, texto bruto), sem olhar comentário."""
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c == "/" and src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif c == "/" and src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c in "\"'`":
            j = i + 1
            while j < n and src[j] != c and (c == "`" or src[j] != "\n"):
                j += 2 if src[j] == "\\" else 1
            yield i, src[i + 1 : min(j, n)]
            i = j + 1
        else:
            i += 1


class Coleta(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.itens: list[tuple[int, str, bool]] = []  # (linha, texto, veio de script ou CSS)
        self.brutos: list[tuple[int, str]] = []  # (linha, string decodificada) de script e CSS, só para o travessão
        self.blocos: list[tuple[int, int, str, str]] = []  # (slide, linha, tag, texto) de h1, h2 e p
        self.slide = 0
        self._pilha: list[str] = []
        self._bloco: list | None = None  # [tag, linha, slide, [pedaços]]
        self._codigo: list | None = None  # [tag, linha, [pedaços]] de script ou style em leitura

    def _fecha_bloco(self):
        if self._bloco:
            tag, ln, sl, partes = self._bloco
            t = " ".join(" ".join(partes).split())
            if t:
                self.blocos.append((sl, ln, tag, t))
        self._bloco = None

    def _fecha_codigo(self):
        if not self._codigo:
            return
        tag, linha, partes = self._codigo
        self._codigo = None
        src = "".join(partes)
        if tag == "style":
            self._css(src, linha)
            return
        for pos, bruto in strings_de_script(src):
            s = html.unescape(desescapar_js(bruto)).strip()
            ln = linha + src.count("\n", 0, pos)
            self.brutos.append((ln, s))
            limpo = limpar_texto_de_script(s)
            if limpo is not None:
                self.itens.append((ln, limpo, True))

    def _css(self, src: str, linha: int):
        """O `content:` de CSS: com letras entra no texto; o travessão vale mesmo sem letras."""
        src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
        for m in CONTENT_CSS.finditer(src):
            s = decodificar_css(m.group(2)).strip()
            ln = linha + src.count("\n", 0, m.start())
            self.brutos.append((ln, s))
            if PALAVRA.search(s):
                self.itens.append((ln, s, True))

    def close(self):
        super().close()
        self._fecha_codigo()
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
        linha = self.getpos()[0]
        for k, v in d.items():
            if k == "style" and v:
                self._css(v, linha)
            elif v and (k in ATRIBUTO_TEXTO or k.startswith("data-") or (tag == "meta" and k == "content")):
                if re.search(r"[A-Za-zÀ-ÿ]{2,}\s+\S", v):
                    self.itens.append((linha, v.strip(), False))

    def handle_endtag(self, tag):
        if self._codigo and self._codigo[0] == tag:
            self._fecha_codigo()
        if tag in self._pilha:
            while self._pilha and self._pilha.pop() != tag:
                pass
        if self._bloco and self._bloco[0] == tag:
            self._fecha_bloco()

    def handle_data(self, data):
        atual = self._pilha[-1] if self._pilha else ""
        if atual in ("script", "style"):  # o parser pode entregar o código em pedaços: junta até o fecha-tag
            if self._codigo is None:
                self._codigo = [atual, self.getpos()[0], []]
            self._codigo[2].append(data)
            return
        if "title" in self._pilha or any(t in PULAR for t in self._pilha):
            return
        t = " ".join(data.split())
        if t:
            self.itens.append((self.getpos()[0], t, False))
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


SO_NUMERO = re.compile(r"\s*\d[\d.,]*\s*")
# marca de arredondamento antes do número: "cerca de 1 mil", "quase 2 milhões", "~3 mil"
APROX = re.compile(
    r"(?:cerca\s+de|quase|perto\s+de|aprox\w*|em\s+torno\s+de|ao\s+redor\s+de|por\s+volta\s+de"
    r"|pouco\s+(?:mais|menos)\s+de|mais\s+de|menos\s+de|uns|umas|[~≈±])\s*(?:R\$|US\$|[$€£])?\s*$",
    re.I,
)
MOEDA_DEPOIS = re.compile(r"\s*(?:reais|real|d[óo]lares?|euros?|centavos?)\b", re.I)


def numeros_do_json(obj, acc: list[Decimal]):
    """Fontes: valor numérico e string que seja só número. Número dentro de texto (uma data) não é fonte."""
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
    elif isinstance(obj, str) and SO_NUMERO.fullmatch(obj):
        r = ler_numero(obj)
        if r:
            acc.append(r[0])


def confere(valor: Decimal, casas: int, escala: int, pct: bool, fontes: list[Decimal], aprox: bool = False) -> bool:
    """O número mostrado é a fonte arredondada às casas mostradas (na escala mostrada)?

    Percentual aceita a fonte e a fonte em fração vezes 100; a fração na tela (0,38) só vem de fonte inteira de 0 a 100.
    Escala sem casa ("1 mil") só aceita fonte inexata se o texto marcar o arredondamento ("cerca de 1 mil").
    Os dois modos de arredondamento só divergem no empate exato, e não alargam a faixa.
    """
    q = Decimal(1).scaleb(-casas)
    for f in fontes:
        cands = [f]
        if pct:
            cands.append(f * 100)  # fonte em fração (0,38), tela em percentual (38%)
        elif abs(valor) <= 1 and escala == 1 and f == f.to_integral_value() and 0 <= f <= 100:
            cands.append(f / 100)  # fonte em percentual inteiro (38), tela em fração (0,38)
        for c in cands:
            try:
                base = c / escala
                if escala > 1 and casas == 0 and not aprox and base != valor:
                    continue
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
        for _, t, _c in itens:
            print(t)
        print("== FIM ==")
        if a.so_texto:
            return 0

    erros: list[str] = []
    avisos: list[str] = []
    nome = arq.name
    # Travessão: o texto do HTML e, sem passar pelo filtro de "é texto", toda string de script e `content:` de CSS.
    for ln, t in [(ln, t) for ln, t, de_codigo in itens if not de_codigo] + c.brutos:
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

    for ln, t, _c in itens:
        for m in EXTENSO.finditer(t):
            avisos.append(f"{nome}:{ln}: número por extenso não é verificado: {m.group(0)!r} em {t[:60]!r}")
        mascarado = mascarar(t)
        for m in NUMERO.finditer(mascarado):
            bruto, suf = m.group("n"), m.group("suf")
            lido = ler_numero(bruto)
            escala = fator_escala(suf)
            antes = mascarado[: m.start()]
            if lido and confere(lido[0], lido[1], escala, eh_percentual(suf), fontes, bool(APROX.search(antes[-40:]))):
                continue
            # A isenção (ano, inteiro até 10) é só do número sem unidade: 8%, R$ 5 e 3 mil pedem fonte.
            moeda = re.search(r"(?:R\$|US\$|[$€£])\s*$", antes)
            sem_unidade = not suf and not moeda and not MOEDA_DEPOIS.match(mascarado, m.end())
            if sem_unidade and re.fullmatch(r"(19|20)\d\d", bruto):
                continue
            if sem_unidade and bruto.isdigit() and int(bruto) <= 10:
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
