#!/usr/bin/env python3
"""Verificador estático de texto de deck HTML (ou de palco de vídeo) com falha dura.

Lê o fonte do HTML: o texto da página, o <title> (da aba e do svg), todo atributo (decodificado; os on* como script),
as strings de CSS (content, list-style) e as strings e templates do script, por um tokenizador que respeita string,
template com lacuna, comentário e regex literal. O conteúdo de <script type="text/template"> se lê como HTML e o de
<script type="application/json"> pelas strings do JSON. Reprova:
  1. travessão: o traço longo em qualquer posição, a meia-risca entre espaços e o " -- ". A meia-risca colada de
     intervalo passa, como em scripts/check-texto.py. Escape de JavaScript, entidade e escape de CSS são decodificados;
  2. abertura encenada em qualquer frase de qualquer bloco da primeira tela (o que vem antes do segundo slide):
     "Imagine", "Pense em", "Suponha", "Considere", "Visualize", "Faça de conta", "Já se perguntou", "E se",
     "Quem nunca", "Sabe aquele", "Será que", "Quantas vezes", "Era uma", "Tudo começou" e afins, e pergunta
     retórica (frase que termina em "?") na primeira tela;
  3. número por extenso acima de dez ("trinta pedidos"), que nenhuma conferência lê; --ignorar-extenso libera.

Número no deck não se confere aqui: o verificar_deck.py confere no DOM, pelo data-fonte. Com --dados, este script
ainda faz a checagem antiga pelo fonte (todo número tem de existir em algum lugar do JSON), que é o que o palco de
vídeo tem; ela não pega o número que casa por acaso com outra chave, e por isso o deck não a usa.

Uso:
    python verificar_texto.py deck.html                                # travessão, abertura e extenso
    python verificar_texto.py deck.html --texto                        # também imprime o texto plano
    python verificar_texto.py palco/index.html --dados dados.json      # palco de vídeo: também o número pelo fonte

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

# Abertura encenada: frase que começa por cena, suposição ou pergunta de efeito, em qualquer bloco da primeira tela.
ENCENADA = re.compile(
    r"^\W*(?:imagin(?:e|em|emos|amos)|pense\s+(?:em|num|numa|no|na|nisso)|j[áa]\s+(?:parou|pensou|imaginou)"
    r"|j[áa]\s+se\s+perguntou|voc[êe]\s+j[áa]\s+(?:parou|pensou|imaginou|se\s+perguntou)"
    r"|e\s+se|era\s+(?:uma|um)|tudo\s+come[çc]ou|certa\s+vez|suponha(?:mos)?|supondo|considere(?:mos)?"
    r"|visualiz(?:e|em|emos)|fa[çc]a(?:mos)?\s+de\s+conta|faz\s+de\s+conta|quem\s+nunca|sabe\s+(?:aquel[ea]|quando)"
    r"|ser[áa]\s+que|quantas\s+vezes)\b",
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


# ---------- tokenizador de JavaScript ----------
# Lê o script como o motor lê: string, template com lacuna (inclusive template dentro de lacuna), comentário e regex
# literal, que não se confundem entre si. Regex sobre o fonte cru se desalinha com uma aspa dentro de /"/g.

_NUM_JS = re.compile(
    r"0[xX][0-9a-fA-F_]+n?|0[bB][01_]+n?|0[oO][0-7_]+n?|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d+)?n?"
)
_ID_JS = re.compile(r"[A-Za-z_$\u00c0-\uffff][\w$\u00c0-\uffff]*")
# Depois destas palavras, a barra abre regex, e não divide.
_ANTES_DE_REGEX = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw",
                   "instanceof", "yield", "await"}


def lexar_js(src: str) -> list[tuple[str, str, int]]:
    """Tokens (tipo, texto bruto, posição). Tipos: str, tpl (pedaço de template), tpl_ini, tpl_fim, num, id, re, op.

    A lacuna de template abre com o op "${" e fecha com o op "}$"; dentro dela os tokens são código comum.
    """
    toks: list[tuple[str, str, int]] = []
    chaves: list[str] = []  # "tpl" quando a chave aberta é uma lacuna ${, "{" quando é bloco ou objeto
    i, n = 0, len(src)

    def ler_tpl(j: int) -> int:
        ini = j
        while j < n:
            ch = src[j]
            if ch == "\\":
                j += 2
                continue
            if ch == "`":
                toks.append(("tpl", src[ini:j], ini))
                toks.append(("tpl_fim", "`", j))
                return j + 1
            if src.startswith("${", j):
                toks.append(("tpl", src[ini:j], ini))
                toks.append(("op", "${", j))
                chaves.append("tpl")
                return j + 2
            j += 1
        toks.append(("tpl", src[ini:n], ini))
        return n

    while i < n:
        c = src[i]
        if c.isspace():
            i += 1
        elif src.startswith("//", i) or src.startswith("<!--", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            toks.append(("str", src[i + 1 : min(j, n)], i))
            i = j + 1
        elif c == "`":
            toks.append(("tpl_ini", "`", i))
            i = ler_tpl(i + 1)
        elif c == "{":
            chaves.append("{")
            toks.append(("op", "{", i))
            i += 1
        elif c == "}":
            if chaves and chaves[-1] == "tpl":
                chaves.pop()
                toks.append(("op", "}$", i))
                i = ler_tpl(i + 1)
            else:
                if chaves:
                    chaves.pop()
                toks.append(("op", "}", i))
                i += 1
        elif c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit()):
            m = _NUM_JS.match(src, i)
            toks.append(("num", m.group(0), i))
            i = m.end()
        elif _ID_JS.match(src, i):
            m = _ID_JS.match(src, i)
            toks.append(("id", m.group(0), i))
            i = m.end()
        elif c == "/":
            prev = toks[-1] if toks else None
            pode = (prev is None or (prev[0] == "op" and prev[1] not in (")", "]", "}"))
                    or (prev[0] == "id" and prev[1] in _ANTES_DE_REGEX))
            if pode and len(toks) >= 3 and prev[1] in "+-" and toks[-2][:2] == prev[:2] and toks[-2][2] == prev[2] - 1 \
                    and (toks[-3][0] in ("id", "num") or toks[-3][1] in (")", "]")):
                pode = False  # n++ / 2: o ++ é sufixo, e a barra divide
            j, classe = i + 1, False
            while pode and j < n:
                ch = src[j]
                if ch == "\\":
                    j += 2
                    continue
                if ch == "\n":
                    break
                if classe:
                    classe = ch != "]"
                elif ch == "[":
                    classe = True
                elif ch == "/":
                    break
                j += 1
            if pode and j < n and src[j] == "/":
                j += 1
                while j < n and src[j].isalpha():
                    j += 1
                toks.append(("re", src[i:j], i))
                i = j
            else:
                toks.append(("op", "/", i))
                i += 1
        else:
            toks.append(("op", c, i))
            i += 1
    return toks


def valor_num_js(bruto: str) -> float | None:
    """O valor decimal de um literal numérico (hexadecimal, binário e octal ficam de fora: são cor e máscara)."""
    b = bruto.replace("_", "").rstrip("n")
    if re.match(r"0[xXbBoO]", b):
        return None
    try:
        return float(b)
    except ValueError:
        return None


def strings_de_script(src: str):
    """Cada string e cada pedaço de template do script como (posição, texto bruto), pelo tokenizador."""
    for tipo, bruto, pos in lexar_js(src):
        if tipo in ("str", "tpl"):
            yield pos, bruto


# ---------- leitura do HTML ----------

JS_TIPOS = {"", "text/javascript", "application/javascript", "module", "text/ecmascript", "application/ecmascript"}
JSON_TIPOS = {"application/json", "application/ld+json", "importmap"}
SLIDE_CLASSES = {"slide", "tela"}
# Etiquetas que não quebram o bloco: o texto delas se lê junto com o vizinho ("<em>Imagine</em> um cliente").
INLINE = {"a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "dfn", "em", "i", "kbd", "mark", "q", "s", "samp",
          "small", "span", "strong", "sub", "sup", "time", "u", "var", "tspan", "label", "font", "br", "wbr", "img"}
STRING_CSS = re.compile(r"""(["'])((?:\\.|(?!\1).)*)\1""", re.S)


class Coleta(HTMLParser):
    def __init__(self, linha0: int = 0):
        super().__init__(convert_charrefs=True)
        self.linha0 = linha0  # deslocamento de linha quando o HTML vem de dentro de um <script type="text/template">
        self.itens: list[tuple[int, str, bool]] = []  # (linha, texto, veio de script ou CSS)
        self.brutos: list[tuple[int, str]] = []  # (linha, string decodificada) de script, CSS e atributo: travessão
        self.pagina: list[tuple[int, int, str]] = []  # (bloco, linha, texto) do texto que aparece na página
        self.slides: list[dict] = []  # {"inicio": índice em pagina, "contem": abriu outro slide dentro}
        self._abertos: list[tuple[int, dict]] = []  # (profundidade na pilha, slide)
        self._bloco_id = 0
        self._pilha: list[str] = []
        self._codigo: list | None = None  # [tag, linha, [pedaços], atributos] de script ou style em leitura
        self._attrs_codigo: dict = {}

    def _linha(self) -> int:
        return self.linha0 + self.getpos()[0]

    def _fecha_codigo(self):
        if not self._codigo:
            return
        tag, linha, partes, attrs = self._codigo
        self._codigo = None
        src = "".join(partes)
        if tag == "style":
            self._css(src, linha)
            return
        tipo = attrs.get("type", "").strip().lower()
        if tipo in JSON_TIPOS:
            try:
                self._strings_json(json.loads(src), linha)
                return
            except ValueError:
                pass
        elif tipo not in JS_TIPOS:  # text/template, text/html: é HTML guardado, e se lê como HTML
            sub = Coleta(linha - 1)
            sub.feed(src)
            sub.close()
            self.itens += sub.itens
            self.brutos += sub.brutos + [(ln, t) for _, ln, t in sub.pagina]
            return
        self._js(src, linha)

    def _strings_json(self, obj, linha: int):
        if isinstance(obj, dict):
            for k, v in obj.items():
                self._strings_json(k, linha)
                self._strings_json(v, linha)
        elif isinstance(obj, list):
            for v in obj:
                self._strings_json(v, linha)
        elif isinstance(obj, str):
            self.brutos.append((linha, obj))

    def _js(self, src: str, linha: int):
        for pos, bruto in strings_de_script(src):
            s = html.unescape(desescapar_js(bruto)).strip()
            ln = linha + src.count("\n", 0, pos)
            self.brutos.append((ln, s))
            limpo = limpar_texto_de_script(s)
            if limpo is not None:
                self.itens.append((ln, limpo, True))

    def _css(self, src: str, linha: int):
        """Toda string de CSS (content, list-style, quotes) vai ao travessão; o `content:` com letras vai ao texto."""
        src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
        for m in STRING_CSS.finditer(src):
            self.brutos.append((linha + src.count("\n", 0, m.start()), decodificar_css(m.group(2))))
        for m in CONTENT_CSS.finditer(src):
            s = decodificar_css(m.group(2)).strip()
            if PALAVRA.search(s):
                self.itens.append((linha + src.count("\n", 0, m.start()), s, True))

    def close(self):
        super().close()
        self._fecha_codigo()

    def handle_starttag(self, tag, attrs):
        d = {k: (v or "") for k, v in attrs}
        if tag not in INLINE:
            self._bloco_id += 1
        if tag == "section" or "data-slide" in d or SLIDE_CLASSES & set(d.get("class", "").split()):
            if self._abertos:
                self._abertos[-1][1]["contem"] = True
            reg = {"inicio": len(self.pagina), "contem": False}
            self.slides.append(reg)
            self._abertos.append((len(self._pilha), reg))
        if tag not in VAZIAS:
            self._pilha.append(tag)
        if tag in ("script", "style"):
            self._attrs_codigo = d
        linha = self._linha()
        for k, v in d.items():
            if not v:
                continue
            if k.startswith("on"):
                self._js(v, linha)
            elif k == "style":
                self._css(v, linha)
            else:
                self.brutos.append((linha, v))
                if k in ATRIBUTO_TEXTO or k.startswith("data-") or (tag == "meta" and k == "content"):
                    if re.search(r"[A-Za-zÀ-ÿ]{2,}\s+\S", v):
                        self.itens.append((linha, v.strip(), False))

    def handle_endtag(self, tag):
        if self._codigo and self._codigo[0] == tag:
            self._fecha_codigo()
        if tag not in INLINE:
            self._bloco_id += 1
        if tag in self._pilha:
            while self._pilha and self._pilha.pop() != tag:
                pass
        while self._abertos and self._abertos[-1][0] >= len(self._pilha):
            self._abertos.pop()

    def handle_data(self, data):
        atual = self._pilha[-1] if self._pilha else ""
        if atual in ("script", "style"):  # o parser pode entregar o código em pedaços: junta até o fecha-tag
            if self._codigo is None:
                self._codigo = [atual, self._linha(), [], self._attrs_codigo]
            self._codigo[2].append(data)
            return
        t = " ".join(data.split())
        if not t:
            return
        self.itens.append((self._linha(), t, False))
        if "title" not in self._pilha:  # o título da aba é lido, mas não é a primeira tela
            self.pagina.append((self._bloco_id, self._linha(), t))

    def primeira_tela(self) -> list[tuple[int, str]]:
        """(linha, texto) de cada bloco antes do segundo slide folha (o que não tem outro slide dentro)."""
        folhas = [s for s in self.slides if not s["contem"]]
        corte = folhas[1]["inicio"] if len(folhas) > 1 else len(self.pagina)
        blocos: dict[int, list] = {}
        for bid, ln, t in self.pagina[:corte]:
            blocos.setdefault(bid, [ln, []])[1].append(t)
        return [(ln, " ".join(partes)) for ln, partes in blocos.values()]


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


def frases(t: str) -> list[str]:
    return [f for f in re.split(r"(?<=[.!?])\s+", t) if f.strip()]


def main() -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Verificador de texto de deck HTML com falha dura.")
    ap.add_argument("html")
    ap.add_argument("--dados", help="liga a checagem de número pelo fonte (palco de vídeo); o deck confere no DOM")
    ap.add_argument("--ignorar", default="", help="números aceitos sem fonte, separados por vírgula")
    ap.add_argument("--ignorar-extenso", action="store_true", help="não reprova número por extenso")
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
    nome = arq.name
    # Travessão: o texto do HTML e, sem passar pelo filtro de "é texto", toda string de script, de CSS e de atributo.
    vistos_trav = set()
    for ln, t in [(ln, t) for ln, t, de_codigo in itens if not de_codigo] + c.brutos:
        for m in TRAVESSAO.finditer(t):
            e = f"{nome}:{ln}: travessão: {t[max(0, m.start() - 20):m.end() + 20]!r}"
            if e not in vistos_trav:
                vistos_trav.add(e)
                erros.append(e)

    # Abertura: toda frase de todo bloco da primeira tela (o que vem antes do segundo slide).
    for ln, bloco in c.primeira_tela():
        for frase in frases(bloco):
            if ENCENADA.search(frase):
                erros.append(f"{nome}:{ln}: abertura encenada: {frase[:70]!r}")
            elif frase.rstrip().endswith("?"):
                erros.append(f"{nome}:{ln}: pergunta retórica de abertura: {frase[:70]!r}")

    if not a.ignorar_extenso:
        for ln, t, _c in itens:
            for m in EXTENSO.finditer(t):
                if t.strip().lower() == m.group(0).lower() and m.group(0).lower()[:3] in ("mil", "bil"):
                    continue  # a escala sozinha no elemento é unidade do número vizinho (<span>1,2</span><span>mil</span>)
                erros.append(f"{nome}:{ln}: número por extenso (escreva com algarismo e fonte, ou --ignorar-extenso): "
                             f"{m.group(0)!r} em {t[:60]!r}")

    if a.dados:  # checagem pelo fonte, para o palco de vídeo; o deck usa verificar_deck.py, que confere no DOM
        fontes: list[Decimal] = []
        numeros_do_json(json.loads(Path(a.dados).read_text(encoding="utf-8")), fontes)
        for x in a.ignorar.split(","):
            r = ler_numero(x) if x.strip() else None
            if r:
                fontes.append(r[0])
        for ln, t, _c in itens:
            mascarado = mascarar(t)
            for m in NUMERO.finditer(mascarado):
                bruto, suf = m.group("n"), m.group("suf")
                lido = ler_numero(bruto)
                escala = fator_escala(suf)
                antes = mascarado[: m.start()]
                if lido and confere(lido[0], lido[1], escala, eh_percentual(suf), fontes,
                                    bool(APROX.search(antes[-40:]))):
                    continue
                # A isenção (ano, inteiro até 10) é só do número sem unidade: 8%, R$ 5 e 3 mil pedem fonte.
                moeda = re.search(r"(?:R\$|US\$|[$€£])\s*$", antes)
                sem_unidade = not suf and not moeda and not MOEDA_DEPOIS.match(mascarado, m.end())
                if sem_unidade and re.fullmatch(r"(19|20)\d\d", bruto):
                    continue
                if sem_unidade and bruto.isdigit() and int(bruto) <= 10:
                    continue
                erros.append(f"{nome}:{ln}: número sem fonte no dados.json: {m.group(0).strip()} em {t[:60]!r}")

    if erros:
        print(f"REPROVADO: {len(erros)} problema(s)", file=sys.stderr)
        for e in erros:
            print(e, file=sys.stderr)
        return 1
    print(f"APROVADO: {nome} ({len(itens)} trechos de texto)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
