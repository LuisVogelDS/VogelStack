#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Gera o MEMORY.md de uma pasta de memoria a partir dos proprios arquivos.

Uso:
  indice_memoria.py gerar  <pasta> [--checar] [--seco] [--forcar]
  indice_memoria.py migrar <pasta> [--seco]
  indice_memoria.py hook          (PostToolUse, JSON no stdin)

Cada memoria e um .md com frontmatter. A linha do indice sai de `metadata.titulo` e
`metadata.gancho`; faltando, o titulo e o `name` e o gancho e a `description`. O tipo
vem de `metadata.type` ou de `type` (formato antigo). So stdlib.

Nada se apaga: toda reescrita guarda antes a copia em `_arquivo/AAAA-MM-DD/` e relê o
arquivo depois de gravar. O MEMORY.md gerado abre com a MARCA; o hook so mexe em pasta
que a tem, e tirar a marca desliga a pasta.
"""
import datetime
import json
import os
import re
import shutil
import sys

MARCA = "<!-- gerado por indice_memoria.py; edite os arquivos de memoria -->"
LIMITE_LINHAS = 60
LIMITE_PARA_SUBINDICE = 55
GANCHO_MAX = 200
MEMORIA_MAX_LINHAS = 60
ORDEM_TIPOS = ["user", "feedback", "project", "reference"]
RE_ENTRADA = re.compile(r"^- \[(.*?)\]\(([^)]+\.md)\)(?: — (.*))?$")
RE_PASTA_MEMORIA = re.compile(r"/\.claude/projects/[^/]+/memory/")
DICA_DURABILIDADE = (
    "Memoria nova: confira o teste de durabilidade. Voce poria isto no prompt de outra "
    "tarefa? Se nao, o texto vai para o plano, a skill, os pedidos ou o backlog, e nao "
    "para a memoria."
)


# ---------- leitura ----------

def _ler(caminho):
    with open(caminho, "rb") as f:
        return f.read().decode("utf-8")


def _gravar(caminho, texto):
    with open(caminho, "wb") as f:
        f.write(texto.encode("utf-8"))


def _nl(texto):
    return "\r\n" if "\r\n" in texto else "\n"


def _um_espaco(s):
    return re.sub(r"\s+", " ", s or "").strip()


def _decodifica(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        try:
            return json.loads(v)
        except ValueError:
            return v[1:-1]
    if len(v) >= 2 and v[0] == "'" and v[-1] == "'":
        return v[1:-1].replace("''", "'")
    return v


def _codifica(v):
    return json.dumps(_um_espaco(v), ensure_ascii=False)


def partir(texto):
    """(linhas_do_frontmatter_com_delimitadores, linhas_do_corpo) ou None."""
    linhas = texto.splitlines(keepends=True)
    if not linhas or linhas[0].lstrip("\ufeff").strip() != "---":
        return None
    for i in range(1, len(linhas)):
        if linhas[i].strip() == "---":
            return linhas[: i + 1], linhas[i + 1:]
    return None


def campos(fm):
    """Le name/description/type no topo e o bloco metadata. Retorna (topo, meta, fim_meta)
    em que fim_meta e o indice (em fm) logo depois da ultima linha do bloco metadata."""
    topo, meta = {}, {}
    em_meta = False
    fim_meta = None
    i = 1
    n = len(fm) - 1
    while i < n:
        linha = fm[i].rstrip("\r\n")
        m_top = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", linha)
        m_fil = re.match(r"^\s+([A-Za-z_][\w-]*):\s*(.*)$", linha)
        if m_top:
            em_meta = False
            chave, valor = m_top.group(1), m_top.group(2)
            if chave == "metadata" and not valor.strip():
                em_meta = True
                fim_meta = i + 1
                i += 1
                continue
            alvo, chave_alvo = topo, chave
        elif m_fil and em_meta:
            alvo, chave_alvo, valor = meta, m_fil.group(1), m_fil.group(2)
            fim_meta = i + 1
        else:
            i += 1
            continue
        if valor.strip() in (">", "|", ">-", "|-", ">+", "|+"):
            partes = []
            while i + 1 < n and (fm[i + 1].startswith(" ") or not fm[i + 1].strip()):
                partes.append(fm[i + 1].strip())
                i += 1
                if em_meta:
                    fim_meta = i + 1
            valor = " ".join(p for p in partes if p)
            alvo[chave_alvo] = valor
        else:
            alvo[chave_alvo] = _decodifica(valor)
        i += 1
    return topo, meta, fim_meta


def ler_memoria(caminho):
    """Dicionario com os dados do arquivo, ou com valido=False."""
    texto = _ler(caminho)
    nome_arq = os.path.basename(caminho)
    info = {"arquivo": nome_arq, "texto": texto, "valido": False,
            "linhas": len(texto.splitlines())}
    p = partir(texto)
    if p:
        fm, corpo = p
        topo, meta, fim_meta = campos(fm)
        name, desc = _um_espaco(topo.get("name")), _um_espaco(topo.get("description"))
        info.update(topo=topo, meta=meta, fm=fm, fim_meta=fim_meta)
        if name or desc:
            info.update(
                valido=True,
                titulo=_um_espaco(meta.get("titulo")) or name or nome_arq[:-3],
                gancho=_um_espaco(meta.get("gancho")) or desc,
                tem_titulo=bool(_um_espaco(meta.get("titulo"))),
                tem_gancho=bool(_um_espaco(meta.get("gancho"))),
                tipo=_um_espaco(meta.get("type") or topo.get("type")) or "outros",
            )
        corpo_txt = [l.strip() for l in corpo if l.strip()]
    else:
        corpo_txt = [l.strip() for l in texto.splitlines() if l.strip()]
    info["primeira_linha"] = corpo_txt[0][:120] if corpo_txt else ""
    return info


def _eh_memoria(nome):
    return nome.endswith(".md") and nome != "MEMORY.md" and not nome.startswith("indice-")


def ler_pasta(pasta):
    return [ler_memoria(os.path.join(pasta, n)) for n in sorted(os.listdir(pasta))
            if _eh_memoria(n) and os.path.isfile(os.path.join(pasta, n))]


def ler_indice(texto):
    """(entradas, prosa) de um MEMORY.md ou subindice. Entrada: (arquivo, titulo, gancho)."""
    entradas, prosa = [], []
    for bruta in texto.splitlines():
        linha = bruta.rstrip()
        if not linha.strip() or linha.strip() == MARCA or linha.lstrip().startswith("#"):
            continue
        m = RE_ENTRADA.match(linha)
        if m:
            entradas.append((m.group(2), m.group(1).strip(), (m.group(3) or "").strip()))
        elif linha.strip().startswith("<!--") and linha.strip().endswith("-->"):
            continue
        else:
            prosa.append(linha)
    return entradas, prosa


# ---------- geracao ----------

def _linha(arquivo, titulo, gancho):
    return "- [%s](%s)%s" % (titulo, arquivo, (" — " + gancho) if gancho else "")


def gerar_textos(pasta):
    """Retorna (arquivos, avisos, pendentes): arquivos e {nome: texto com \\n}."""
    memorias = ler_pasta(pasta)
    validas = [m for m in memorias if m["valido"]]
    pendentes = [m for m in memorias if not m["valido"]]
    avisos = []
    for m in validas:
        if len(m["gancho"]) > GANCHO_MAX:
            avisos.append("%s: gancho com %d caracteres (limite %d)" % (m["arquivo"], len(m["gancho"]), GANCHO_MAX))
    for m in memorias:
        if m["linhas"] > MEMORIA_MAX_LINHAS:
            avisos.append("%s: %d linhas (limite %d)" % (m["arquivo"], m["linhas"], MEMORIA_MAX_LINHAS))

    tipos = {}
    for m in validas:
        tipos.setdefault(m["tipo"], []).append(m)
    ordem = [t for t in ORDEM_TIPOS if t in tipos] + sorted(t for t in tipos if t not in ORDEM_TIPOS)
    blocos = {}
    for t in ordem:
        blocos[t] = [_linha(m["arquivo"], m["titulo"], m["gancho"])
                     for m in sorted(tipos[t], key=lambda x: x["arquivo"])]
    linhas_pend = [_linha(m["arquivo"], m["arquivo"], "PENDENTE, sem frontmatter válido: " + m["primeira_linha"])
                   for m in pendentes]

    def total(sub):
        n = 1 + (1 + len(linhas_pend) if linhas_pend else 0)
        for t in ordem:
            n += 1 + (1 if t in sub else len(blocos[t]))
        return n

    sub = set()
    while total(sub) > LIMITE_PARA_SUBINDICE:
        restantes = [t for t in ordem if t not in sub]
        if not restantes:
            break
        sub.add(max(restantes, key=lambda t: len(blocos[t])))

    principal = [MARCA]
    arquivos = {}
    for t in ordem:
        principal.append("## " + t)
        if t in sub:
            nome = "indice-%s.md" % t
            principal.append(_linha(nome, "Índice: " + t, "%d memórias" % len(blocos[t])))
            arquivos[nome] = "\n".join([MARCA, "## " + t] + blocos[t]) + "\n"
        else:
            principal.extend(blocos[t])
    if linhas_pend:
        principal.append("## pendentes")
        principal.extend(linhas_pend)
    arquivos["MEMORY.md"] = "\n".join(principal) + "\n"
    if len(principal) > LIMITE_LINHAS:
        avisos.append("MEMORY.md: %d linhas (limite %d)" % (len(principal), LIMITE_LINHAS))
    return arquivos, avisos, pendentes


def conjunto_gerado(pasta):
    """Conjunto (arquivo, titulo, gancho) de todas as memorias validas da pasta."""
    return {(m["arquivo"], m["titulo"], m["gancho"]) for m in ler_pasta(pasta) if m["valido"]}


def _norm(texto):
    return texto.replace("\r\n", "\n")


def _arquivar(pasta, nomes, hoje=None):
    """Copia os arquivos para _arquivo/AAAA-MM-DD/ sem sobrescrever copia anterior."""
    dest = os.path.join(pasta, "_arquivo", hoje or datetime.date.today().isoformat())
    os.makedirs(dest, exist_ok=True)
    for n in nomes:
        src = os.path.join(pasta, n)
        if os.path.isfile(src) and not os.path.exists(os.path.join(dest, n)):
            shutil.copy2(src, os.path.join(dest, n))
    return dest


def tem_marca(pasta):
    caminho = os.path.join(pasta, "MEMORY.md")
    return os.path.isfile(caminho) and MARCA in _ler(caminho)


def gravar_indices(pasta, arquivos):
    """Grava MEMORY.md e subindices; guarda a copia dos que ja existiam; relê."""
    existentes = [n for n in arquivos if os.path.isfile(os.path.join(pasta, n))]
    if existentes:
        _arquivar(pasta, existentes)
    mudou = []
    for nome, texto in arquivos.items():
        caminho = os.path.join(pasta, nome)
        atual = _ler(caminho) if os.path.isfile(caminho) else None
        nl = _nl(atual) if atual else "\n"
        novo = texto.replace("\n", nl)
        if atual == novo:
            continue
        _gravar(caminho, novo)
        if _ler(caminho) != novo:
            raise RuntimeError("releitura de %s divergiu do gravado" % nome)
        mudou.append(nome)
    return mudou


def cmd_gerar(pasta, checar=False, seco=False, forcar=False, saida=print):
    memoria_md = os.path.join(pasta, "MEMORY.md")
    arquivos, avisos, pendentes = gerar_textos(pasta)
    for a in avisos:
        saida("aviso: " + a)
    for p in pendentes:
        saida("pendente: %s (sem frontmatter válido)" % p["arquivo"])
    existe = os.path.isfile(memoria_md)
    marcada = existe and MARCA in _ler(memoria_md)
    if checar:
        if existe and not marcada:
            saida("sem marca: pasta ignorada")
            return 0
        diverge = [n for n, t in arquivos.items()
                   if not os.path.isfile(os.path.join(pasta, n))
                   or _norm(_ler(os.path.join(pasta, n))) != t]
        for n in diverge:
            saida("diverge: " + n)
        return 1 if diverge else 0
    if existe and not marcada and not forcar:
        saida("MEMORY.md existente sem marca; use `migrar` (ou --forcar)")
        return 2
    if seco:
        for n, t in arquivos.items():
            caminho = os.path.join(pasta, n)
            atual = _norm(_ler(caminho)) if os.path.isfile(caminho) else None
            saida("%s: %s" % (n, "igual" if atual == t else "mudaria (%d linhas)" % len(t.splitlines())))
        return 0
    mudou = gravar_indices(pasta, arquivos)
    saida("gravado: " + (", ".join(mudou) if mudou else "nada mudou"))
    return 0


# ---------- migracao ----------

def _inserir_campos(info, titulo, gancho):
    """Texto novo do arquivo com titulo/gancho no bloco metadata; so linhas dentro dele."""
    texto = info["texto"]
    nl = _nl(texto)
    fm = list(info["fm"])
    meta = info.get("meta", {})
    recuo = "  "
    if info["fim_meta"] is not None:
        m = re.match(r"^(\s+)\S", fm[info["fim_meta"] - 1])
        if m:
            recuo = m.group(1)
    novas = {"titulo": _codifica(titulo), "gancho": _codifica(gancho)}
    saida = []
    ja = set()
    for i, l in enumerate(fm):
        m = re.match(r"^(\s+)(titulo|gancho):", l) if info["fim_meta"] and 1 <= i < info["fim_meta"] else None
        if m and m.group(2) in novas:
            saida.append("%s%s: %s%s" % (m.group(1), m.group(2), novas[m.group(2)], nl))
            ja.add(m.group(2))
        else:
            saida.append(l)
    faltam = [k for k in ("titulo", "gancho") if k not in ja]
    adicionadas = ["%s%s: %s%s" % (recuo, k, novas[k], nl) for k in faltam]
    if adicionadas:
        if info["fim_meta"] is None:
            saida = saida[:-1] + ["metadata:" + nl] + adicionadas + saida[-1:]
        else:
            pos = info["fim_meta"]
            # a linha anterior ao delimitador pode estar sem quebra; garante uma
            if not saida[pos - 1].endswith("\n"):
                saida[pos - 1] += nl
            saida = saida[:pos] + adicionadas + saida[pos:]
    corpo = texto.splitlines(keepends=True)[len(fm):]
    return "".join(saida + corpo)


def cmd_migrar(pasta, seco=False, saida=print):
    memoria_md = os.path.join(pasta, "MEMORY.md")
    if not os.path.isfile(memoria_md):
        saida("sem MEMORY.md: nada a migrar")
        return 2
    antigo = _ler(memoria_md)
    entradas_ant, prosa = ler_indice(antigo)
    memorias = {m["arquivo"]: m for m in ler_pasta(pasta)}
    listados = {a for a, _, _ in entradas_ant}
    orfas = sorted(set(memorias) - listados)
    faltantes = sorted(listados - set(memorias))
    invalidas = sorted(a for a in listados if a in memorias and not memorias[a]["valido"])
    if prosa:
        saida("O índice tem texto que não é entrada; decida onde gravar:")
        for p in prosa:
            saida("  prosa: " + p)
    for o in orfas:
        saida("órfã (ganharia uma linha): " + o)
    for f in faltantes:
        saida("listado sem arquivo: " + f)
    for i in invalidas:
        saida("sem frontmatter válido: " + i)
    if prosa or orfas or faltantes or invalidas:
        saida("migração parada: resolva a lista acima")
        return 3
    novos = {}
    for arq, titulo, gancho in entradas_ant:
        info = memorias[arq]
        novos[arq] = (info, _inserir_campos(info, titulo, gancho), titulo, gancho)
    # simulacao em memoria: o conjunto gerado tem de igualar o do indice antigo
    esperado = {(a, t, g) for a, t, g in entradas_ant}
    simulado = set()
    for arq, (info, novo, titulo, gancho) in novos.items():
        p = partir(novo)
        topo, meta, _ = campos(p[0])
        simulado.add((arq, _um_espaco(meta.get("titulo")), _um_espaco(meta.get("gancho"))))
        resto_orig = "".join(info["texto"].splitlines(keepends=True)[len(info["fm"]):])
        resto_novo = "".join(novo.splitlines(keepends=True)[len(p[0]):])
        if resto_orig != resto_novo:
            saida("o corpo de %s mudaria; migração parada" % arq)
            return 4
    esperado_norm = {(a, _um_espaco(t), _um_espaco(g)) for a, t, g in esperado}
    if simulado != esperado_norm:
        for x in sorted(esperado_norm ^ simulado):
            saida("diferença: %r" % (x,))
        saida("o conjunto gerado difere do índice antigo; migração parada")
        return 5
    mudariam = [a for a, (info, novo, _, _) in novos.items() if novo != info["texto"]]
    saida("%d entradas; %d arquivos ganhariam titulo/gancho; conjunto igual ao índice antigo" %
          (len(entradas_ant), len(mudariam)))
    if seco:
        return 0
    _arquivar(pasta, ["MEMORY.md"] + mudariam)
    for arq in mudariam:
        caminho = os.path.join(pasta, arq)
        info, novo, titulo, gancho = novos[arq]
        _gravar(caminho, novo)
        rel = ler_memoria(caminho)
        if rel["texto"] != novo or not rel["valido"] or rel["titulo"] != _um_espaco(titulo) \
                or rel["gancho"] != _um_espaco(gancho):
            _gravar(caminho, info["texto"])
            saida("releitura de %s divergiu; restaurado do original e parado" % arq)
            return 6
    if conjunto_gerado(pasta) != esperado_norm:
        saida("conjunto final difere do índice antigo; MEMORY.md não foi trocado")
        return 7
    arquivos, avisos, _ = gerar_textos(pasta)
    for a in avisos:
        saida("aviso: " + a)
    mudou = gravar_indices(pasta, arquivos)
    saida("migrado: %d arquivos; índice gravado (%s)" % (len(mudariam), ", ".join(mudou)))
    return 0


# ---------- hook ----------

def _caminho_memoria(caminho):
    c = caminho.replace("\\", "/")
    return c if RE_PASTA_MEMORIA.search(c) else None


def _absorver(pasta, arquivo_indice):
    """Leva titulo/gancho de linhas de um indice editado a mao para o frontmatter.
    Retorna (prosa, absorvidos)."""
    entradas, prosa = ler_indice(_ler(os.path.join(pasta, arquivo_indice)))
    absorvidos = []
    for arq, titulo, gancho in entradas:
        if arq.startswith("indice-") or "/" in arq or not _eh_memoria(arq):
            continue
        caminho = os.path.join(pasta, arq)
        if not os.path.isfile(caminho):
            continue
        info = ler_memoria(caminho)
        if not info["valido"] or (info["tem_titulo"] and info["tem_gancho"]):
            continue
        t = titulo if not info["tem_titulo"] else info["titulo"]
        g = gancho if not info["tem_gancho"] else info["gancho"]
        novo = _inserir_campos(info, t, g)
        if novo != info["texto"]:
            _arquivar(pasta, [arq])
            _gravar(caminho, novo)
            absorvidos.append(arq)
    return prosa, absorvidos


def processa_hook(payload):
    """Retorna o dicionario a imprimir (ou None). Nunca levanta para o chamador."""
    entrada = payload.get("tool_input") or {}
    caminho = entrada.get("file_path") or entrada.get("path") or ""
    c = _caminho_memoria(caminho)
    if not c or "/_arquivo/" in c:
        return None
    pasta = os.path.dirname(caminho)
    nome = os.path.basename(caminho)
    if not nome.endswith(".md") or not tem_marca(pasta):
        return None
    era_listado = set()
    indice_ant = _ler(os.path.join(pasta, "MEMORY.md"))
    era_listado = {a for a, _, _ in ler_ant(indice_ant, pasta)}
    ehindice = nome == "MEMORY.md" or nome.startswith("indice-")
    absorvidos = []
    if ehindice and os.path.isfile(caminho):
        prosa, absorvidos = _absorver(pasta, nome)
        if prosa:
            return {"decision": "block", "reason": (
                "O MEMORY.md é gerado dos arquivos de memória e não aceita texto solto: "
                "%d linha(s) não são entradas (ex.: %r). Grave esse conteúdo no arquivo "
                "de memória certo (ou em um novo, com frontmatter), com `metadata.titulo` "
                "e `metadata.gancho`, e deixe o índice a cargo do gerador. Nada foi "
                "sobrescrito." % (len(prosa), prosa[0][:80]))}
    arquivos, _, _ = gerar_textos(pasta)
    gravar_indices(pasta, arquivos)
    msgs = []
    if absorvidos:
        msgs.append("Índice regenerado; titulo/gancho absorvidos de: " + ", ".join(absorvidos) + ".")
    if _eh_memoria(nome) and nome not in era_listado:
        msgs.append(DICA_DURABILIDADE)
    if not msgs:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                   "additionalContext": " ".join(msgs)}}


def ler_ant(indice_texto, pasta):
    """Entradas do MEMORY.md e dos subindices ja gravados (para saber o que era conhecido)."""
    entradas, _ = ler_indice(indice_texto)
    for n in os.listdir(pasta):
        if n.startswith("indice-") and n.endswith(".md"):
            e, _ = ler_indice(_ler(os.path.join(pasta, n)))
            entradas += e
    return entradas


def cmd_hook():
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        saida = processa_hook(payload)
    except Exception as exc:  # o hook nunca derruba a sessao
        sys.stderr.write("indice_memoria: %s\n" % exc)
        return 0
    if saida:
        sys.stdout.write(json.dumps(saida, ensure_ascii=False))
    return 0


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not argv:
        print(__doc__)
        return 2
    cmd, resto = argv[0], argv[1:]
    if cmd == "hook":
        return cmd_hook()
    flags = {a for a in resto if a.startswith("--")}
    pastas = [a for a in resto if not a.startswith("--")]
    if cmd not in ("gerar", "migrar") or len(pastas) != 1 or not os.path.isdir(pastas[0]):
        print(__doc__)
        return 2
    if cmd == "gerar":
        return cmd_gerar(pastas[0], "--checar" in flags, "--seco" in flags, "--forcar" in flags)
    return cmd_migrar(pastas[0], "--seco" in flags)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
