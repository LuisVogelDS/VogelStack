#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Gera o MEMORY.md de uma pasta de memória a partir dos próprios arquivos.

Uso:
  indice_memoria.py gerar  <pasta> [--checar] [--seco] [--forcar]
  indice_memoria.py migrar <pasta> [--seco]
  indice_memoria.py hook          (PostToolUse, JSON no stdin, UTF-8)

Cada memória é um .md com frontmatter. A linha do índice sai de `metadata.titulo` e
`metadata.gancho`; faltando, o título é o `name` e o gancho é a `description`. O tipo
vem de `metadata.type` ou de `type` (formato antigo). Só stdlib.

Nada se apaga: toda reescrita guarda antes o estado anterior em uma pasta irmã da
memória, `memory-arquivo/AAAA-MM-DD/` (fora da pasta de memória, para a cópia não ser
lida como memória). Se o destino do dia já existe com outro conteúdo, a cópia ganha
contador (`MEMORY.2.md`, `MEMORY.3.md`). A gravação é atômica (arquivo temporário e
`os.replace`), relê o arquivo depois e roda sob um lockfile na pasta. O MEMORY.md gerado
abre com a MARCA; o hook só mexe em pasta que a tem, e, se uma pasta que já foi gerada
perde a marca, ele bloqueia em vez de ignorar.
"""
import datetime
import json
import os
import re
import sys
import time

MARCA = "<!-- gerado por indice_memoria.py; edite os arquivos de memoria -->"
LIMITE_LINHAS = 60
LIMITE_PARA_SUBINDICE = 55
GANCHO_MAX = 200
MEMORIA_MAX_LINHAS = 60
ORDEM_TIPOS = ["user", "feedback", "project", "reference"]
# O nome do arquivo pode ter ")" (ex.: nota (1).md): o fim do link é o primeiro ".md)" depois
# do qual só falta o gancho ou o fim da linha.
RE_ENTRADA = re.compile(r"^- \[(.*?)\]\((.+?\.md)\)(?: — (.*))?$")
RE_QUASE_ENTRADA = re.compile(r"^- \[.*?\]\(.+?\.md\)")
RE_PASTA_MEMORIA = re.compile(r"/\.claude/projects/[^/]+/memory/")
FORMATO_ENTRADA = "- [Título](arquivo.md) — gancho"
NOME_TRAVA = ".indice-memoria.lock"
NOME_SENTINELA = ".marcada"
DICA_DURABILIDADE = (
    "Memória nova: confira o teste de durabilidade. Você poria isto no prompt de outra "
    "tarefa? Se não, o texto vai para o plano, a skill, os pedidos ou o backlog, e não "
    "para a memória."
)


# ---------- leitura e gravação ----------

def _tentar(fn, tentativas=20, espera=0.05):
    """Repete a operação no PermissionError passageiro do Windows (arquivo em troca)."""
    for k in range(tentativas):
        try:
            return fn()
        except PermissionError:
            if k == tentativas - 1:
                raise
            time.sleep(espera)


def _ler(caminho):
    def _f():
        with open(caminho, "rb") as f:
            return f.read().decode("utf-8")
    return _tentar(_f)


def _ler_bytes(caminho):
    def _f():
        with open(caminho, "rb") as f:
            return f.read()
    return _tentar(_f)


def _gravar(caminho, texto):
    """Grava em arquivo temporário da mesma pasta e troca por os.replace."""
    tmp = "%s.%d.tmp" % (caminho, os.getpid())
    try:
        with open(tmp, "wb") as f:
            f.write(texto.encode("utf-8"))
        _tentar(lambda: os.replace(tmp, caminho))
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


class trava:
    """Lockfile na pasta, com timeout. A trava velha é retirada por idade (mais de `velha`
    segundos, 60 por padrão), e não por checagem de processo: o gerador não sabe se o dono da
    trava morreu, só que ela passou do tempo que uma gravação leva."""

    def __init__(self, pasta, timeout=10.0, velha=60.0):
        self.caminho = os.path.join(pasta, NOME_TRAVA)
        self.timeout = timeout
        self.velha = velha

    def __enter__(self):
        limite = time.time() + self.timeout
        while True:
            try:
                fd = os.open(self.caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    os.write(fd, str(os.getpid()).encode("ascii"))
                finally:
                    os.close(fd)
                return self
            except (FileExistsError, PermissionError):
                try:
                    idade = time.time() - os.path.getmtime(self.caminho)
                except OSError:
                    time.sleep(0.01)
                    continue  # sumiu entre o open e o stat: tenta de novo
                if idade > self.velha:
                    # o rename só dá certo para um dos concorrentes
                    descarte = "%s.velha.%d" % (self.caminho, os.getpid())
                    try:
                        os.rename(self.caminho, descarte)
                        os.remove(descarte)
                    except OSError:
                        pass
                    continue
                if time.time() > limite:
                    raise TimeoutError("trava da pasta de memória ocupada: " + self.caminho)
                time.sleep(0.05)

    def __exit__(self, *a):
        try:
            os.remove(self.caminho)
        except OSError:
            pass
        return False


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
    """Lê name/description/type no topo e o bloco metadata.

    Retorna (topo, meta, fim_meta, complexo): fim_meta é o índice (em fm) logo depois da
    última linha do bloco metadata; complexo é True quando o metadata tem algo além de
    `chave: valor` plano (lista, aninhamento, forma inline), caso em que não se reescreve."""
    topo, meta = {}, {}
    em_meta = False
    fim_meta = None
    complexo = False
    recuo_meta = None
    i = 1
    n = len(fm) - 1
    while i < n:
        linha = fm[i].rstrip("\r\n")
        m_top = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", linha)
        m_fil = re.match(r"^(\s+)([A-Za-z_][\w-]*):\s*(.*)$", linha)
        if m_top:
            em_meta = False
            chave, valor = m_top.group(1), m_top.group(2)
            if chave == "metadata":
                if not valor.strip():
                    em_meta = True
                    recuo_meta = None
                    fim_meta = i + 1
                    i += 1
                    continue
                complexo = True  # forma inline: `metadata: {type: user}`
            alvo, chave_alvo = topo, chave
        elif em_meta and linha.strip() and not linha.lstrip().startswith("#"):
            if not m_fil or (recuo_meta is not None and m_fil.group(1) != recuo_meta):
                complexo = True  # item de lista ou filho aninhado
                i += 1
                continue
            if recuo_meta is None:
                recuo_meta = m_fil.group(1)
            alvo, chave_alvo, valor = meta, m_fil.group(2), m_fil.group(3)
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
    inline = topo.get("metadata")
    if inline:
        m = re.search(r"\btype\s*:\s*([\w-]+)", inline)
        if m:
            meta.setdefault("type", m.group(1))
    return topo, meta, fim_meta, complexo


def dados_memoria(texto, nome_arq):
    """Dicionário com os dados de um arquivo de memória, ou com valido=False."""
    info = {"arquivo": nome_arq, "texto": texto, "valido": False, "complexo": False,
            "linhas": len(texto.splitlines())}
    p = partir(texto)
    if p:
        fm, corpo = p
        topo, meta, fim_meta, complexo = campos(fm)
        name, desc = _um_espaco(topo.get("name")), _um_espaco(topo.get("description"))
        info.update(topo=topo, meta=meta, fm=fm, fim_meta=fim_meta, complexo=complexo)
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


def ler_memoria(caminho):
    return dados_memoria(_ler(caminho), os.path.basename(caminho))


def _eh_subindice(pasta, nome):
    """Subíndice é só o indice-*.md que leva a MARCA; `indice-de-precos.md` sem marca é memória."""
    caminho = os.path.join(pasta, nome)
    return (nome.startswith("indice-") and nome.endswith(".md") and os.path.isfile(caminho)
            and MARCA in _ler(caminho))


def _eh_memoria(nome, pasta):
    return nome.endswith(".md") and nome != "MEMORY.md" and not _eh_subindice(pasta, nome)


def ler_pasta(pasta):
    return [ler_memoria(os.path.join(pasta, n)) for n in sorted(os.listdir(pasta))
            if _eh_memoria(n, pasta) and os.path.isfile(os.path.join(pasta, n))]


def ler_indice(texto):
    """(entradas, prosa) de um MEMORY.md ou subíndice. Entrada: (arquivo, titulo, gancho)."""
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


def _nomes_indices(pasta):
    nomes = ["MEMORY.md"] if os.path.isfile(os.path.join(pasta, "MEMORY.md")) else []
    nomes += sorted(n for n in os.listdir(pasta)
                    if _eh_subindice(pasta, n))
    return nomes


def ler_indices(pasta):
    """(entradas, prosa) do MEMORY.md e dos subíndices juntos. As entradas que apontam para
    subíndice ficam de fora; a prosa vem como (arquivo_do_indice, linha)."""
    entradas, prosa = [], []
    for n in _nomes_indices(pasta):
        e, p = ler_indice(_ler(os.path.join(pasta, n)))
        entradas += [x for x in e if not _eh_subindice(pasta, x[0])]
        prosa += [(n, l) for l in p]
    return entradas, prosa


# ---------- geração ----------

def _linha(arquivo, titulo, gancho):
    return "- [%s](%s)%s" % (titulo, arquivo, (" — " + gancho) if gancho else "")


def gerar_textos(pasta):
    """Retorna (arquivos, avisos, pendentes): arquivos é {nome: texto com \\n}."""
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
    """Conjunto (arquivo, titulo, gancho) de todas as memórias válidas da pasta."""
    return {(m["arquivo"], m["titulo"], m["gancho"]) for m in ler_pasta(pasta) if m["valido"]}


def _norm(texto):
    return texto.replace("\r\n", "\n")


# ---------- arquivo (cópias do estado anterior) ----------

def raiz_arquivo(pasta):
    """Pasta irmã da memória onde ficam as cópias: `memory` -> `memory-arquivo`."""
    return os.path.normpath(pasta) + "-arquivo"


def _nome_copia(nome, k):
    if k == 1:
        return nome
    base, ext = os.path.splitext(nome)
    return "%s.%d%s" % (base, k, ext)


def _arquivar(pasta, nomes, hoje=None):
    """Copia os arquivos para memory-arquivo/AAAA-MM-DD/. Nunca sobrescreve: se a cópia do
    dia já existe, a nova ganha contador, e só se o conteúdo difere da última cópia."""
    dest = os.path.join(raiz_arquivo(pasta), hoje or datetime.date.today().isoformat())
    os.makedirs(dest, exist_ok=True)
    for n in nomes:
        src = os.path.join(pasta, n)
        if not os.path.isfile(src):
            continue
        dados = _ler_bytes(src)
        k, ultimo = 1, None
        while os.path.exists(os.path.join(dest, _nome_copia(n, k))):
            ultimo = os.path.join(dest, _nome_copia(n, k))
            k += 1
        if ultimo and _ler_bytes(ultimo) == dados:
            continue
        with open(os.path.join(dest, _nome_copia(n, k)), "xb") as f:
            f.write(dados)
    return dest


def _marcar(pasta):
    """Sentinela fora da pasta de memória: prova que a pasta já foi gerada."""
    raiz = raiz_arquivo(pasta)
    os.makedirs(raiz, exist_ok=True)
    caminho = os.path.join(raiz, NOME_SENTINELA)
    if not os.path.exists(caminho):
        with open(caminho, "wb") as f:
            f.write(b"pasta gerada por indice_memoria.py\n")


def tem_marca(pasta):
    caminho = os.path.join(pasta, "MEMORY.md")
    return os.path.isfile(caminho) and MARCA in _ler(caminho)


def foi_marcada(pasta):
    """True se a pasta já foi gerada: sentinela, subíndice com marca ou cópia com marca."""
    raiz = raiz_arquivo(pasta)
    if os.path.exists(os.path.join(raiz, NOME_SENTINELA)):
        return True
    for n in _nomes_indices(pasta):
        if n != "MEMORY.md" and MARCA in _ler(os.path.join(pasta, n)):
            return True
    if os.path.isdir(raiz):
        for dia in os.listdir(raiz):
            d = os.path.join(raiz, dia)
            if os.path.isdir(d):
                for n in os.listdir(d):
                    if n.startswith(("MEMORY", "indice-")) and n.endswith(".md") \
                            and MARCA in _ler(os.path.join(d, n)):
                        return True
    return False


class ColisaoSubindice(Exception):
    """Um subíndice a gravar tem o nome de uma memória do usuário (indice-*.md sem a marca)."""


def _colisoes(pasta, arquivos):
    """Nomes de subíndice a gravar que já existem na pasta sem a MARCA: são memórias do usuário."""
    return sorted(n for n in arquivos if n != "MEMORY.md"
                  and os.path.isfile(os.path.join(pasta, n))
                  and MARCA not in _ler(os.path.join(pasta, n)))


def gravar_indices(pasta, arquivos):
    """Grava MEMORY.md e subíndices; guarda a cópia do que muda; relê o gravado.
    Recusa, sem gravar nada, se um subíndice cairia sobre uma memória do usuário."""
    colide = _colisoes(pasta, arquivos)
    if colide:
        raise ColisaoSubindice(
            "o índice precisa partir em %s, mas já existe uma memória com esse nome. "
            "Renomeie a memória (e o link dela, se houver) e gere de novo; nada foi gravado."
            % ", ".join(colide))
    mudou = []
    for nome, texto in arquivos.items():
        caminho = os.path.join(pasta, nome)
        atual = _ler(caminho) if os.path.isfile(caminho) else None
        nl = _nl(atual) if atual else "\n"
        novo = texto.replace("\n", nl)
        if atual == novo:
            continue
        if atual is not None:
            _arquivar(pasta, [nome])
        _gravar(caminho, novo)
        if _ler(caminho) != novo:
            raise RuntimeError("releitura de %s divergiu do gravado" % nome)
        mudou.append(nome)
    _marcar(pasta)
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
    with trava(pasta):
        arquivos, _, _ = gerar_textos(pasta)
        try:
            mudou = gravar_indices(pasta, arquivos)
        except ColisaoSubindice as e:
            saida("recusado: %s" % e)
            return 3
    saida("gravado: " + (", ".join(mudou) if mudou else "nada mudou"))
    return 0


# ---------- migração ----------

def _inserir_campos(info, novas):
    """Texto novo do arquivo com os campos de `novas` ({'titulo': .., 'gancho': ..}) no bloco
    metadata. Só mexe em linhas dentro dele. Devolve None quando há o que gravar e o metadata
    é complexo (lista, aninhamento, forma inline): esse arquivo não se reescreve."""
    texto = info["texto"]
    meta = info.get("meta", {})
    novas = {k: v for k, v in novas.items() if _um_espaco(meta.get(k)) != _um_espaco(v)}
    if not novas:
        return texto
    if info.get("complexo"):
        return None
    nl = _nl(texto)
    fm = list(info["fm"])
    recuo = "  "
    if info["fim_meta"] is not None:
        m = re.match(r"^(\s+)\S", fm[info["fim_meta"] - 1])
        if m:
            recuo = m.group(1)
    codificadas = {k: _codifica(v) for k, v in novas.items()}
    saida = []
    ja = set()
    for i, l in enumerate(fm):
        m = re.match(r"^(\s+)(titulo|gancho):", l) if info["fim_meta"] and 1 <= i < info["fim_meta"] else None
        if m and m.group(2) in codificadas:
            saida.append("%s%s: %s%s" % (m.group(1), m.group(2), codificadas[m.group(2)], nl))
            ja.add(m.group(2))
        else:
            saida.append(l)
    faltam = [k for k in ("titulo", "gancho") if k in codificadas and k not in ja]
    adicionadas = ["%s%s: %s%s" % (recuo, k, codificadas[k], nl) for k in faltam]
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
    if not os.path.isfile(os.path.join(pasta, "MEMORY.md")):
        saida("sem MEMORY.md: nada a migrar")
        return 2
    if seco:
        return _migrar(pasta, True, saida)
    with trava(pasta):
        return _migrar(pasta, False, saida)


def _migrar(pasta, seco, saida):
    entradas_ant, prosa_ind = ler_indices(pasta)
    prosa = [l for _, l in prosa_ind]
    memorias = {m["arquivo"]: m for m in ler_pasta(pasta)}
    listados = {a for a, _, _ in entradas_ant}
    orfas = sorted(set(memorias) - listados)
    faltantes = sorted(listados - set(memorias))
    invalidas = sorted(a for a in listados if a in memorias and not memorias[a]["valido"])
    novos = {}
    complexas = []
    for arq, titulo, gancho in entradas_ant:
        info = memorias.get(arq)
        if not info or not info["valido"] or arq in novos:
            continue
        novo = _inserir_campos(info, _a_gravar(info, titulo, gancho))
        if novo is None:
            complexas.append(arq)
        else:
            novos[arq] = (info, novo, titulo, gancho)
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
    for c in complexas:
        saida("pendência, metadata com lista, aninhamento ou forma inline, não reescrita: " + c)
    if prosa or orfas or faltantes or invalidas or complexas:
        saida("migração parada: resolva a lista acima")
        return 3
    # simulação em memória: o conjunto gerado tem de igualar o do índice antigo
    esperado = {(a, _um_espaco(t), _um_espaco(g)) for a, t, g in entradas_ant}
    simulado = set()
    for arq, (info, novo, titulo, gancho) in novos.items():
        sim = dados_memoria(novo, arq)
        simulado.add((arq, sim["titulo"], sim["gancho"]))
        resto_orig = "".join(info["texto"].splitlines(keepends=True)[len(info["fm"]):])
        resto_novo = "".join(novo.splitlines(keepends=True)[len(sim["fm"]):])
        if resto_orig != resto_novo:
            saida("o corpo de %s mudaria; migração parada" % arq)
            return 4
    if simulado != esperado:
        for x in sorted(esperado ^ simulado):
            saida("diferença: %r" % (x,))
        saida("o conjunto gerado difere do índice antigo; migração parada")
        return 5
    mudariam = [a for a, (info, novo, _, _) in novos.items() if novo != info["texto"]]
    saida("%d entradas; %d arquivos ganhariam titulo/gancho; conjunto igual ao índice antigo" %
          (len(entradas_ant), len(mudariam)))
    if seco:
        return 0
    _arquivar(pasta, mudariam)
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
    if conjunto_gerado(pasta) != esperado:
        saida("conjunto final difere do índice antigo; MEMORY.md não foi trocado")
        return 7
    arquivos, avisos, _ = gerar_textos(pasta)
    for a in avisos:
        saida("aviso: " + a)
    try:
        mudou = gravar_indices(pasta, arquivos)
    except ColisaoSubindice as e:
        saida("recusado: %s" % e)
        return 8
    saida("migrado: %d arquivos; índice gravado (%s)" % (len(mudariam), ", ".join(mudou) or "nada mudou"))
    return 0


def _a_gravar(info, titulo, gancho):
    """Só os campos em que a linha do índice difere do que sairia dos campos atuais."""
    novas = {}
    if _um_espaco(titulo) and _um_espaco(titulo) != info["titulo"]:
        novas["titulo"] = titulo
    if _um_espaco(gancho) and _um_espaco(gancho) != info["gancho"]:
        novas["gancho"] = gancho
    return novas


# ---------- hook ----------

def _caminho_memoria(caminho):
    c = caminho.replace("\\", "/")
    return c if RE_PASTA_MEMORIA.search(c) else None


def _absorver(pasta, arquivo_indice, entradas_todas):
    """Leva titulo/gancho de linhas de um índice editado à mão para o frontmatter, só onde a
    linha difere da que sairia dos campos atuais e o campo não existe no arquivo.

    Retorna um dicionário: absorvidos [(arq, campos)], revertidos [(arq, campos)] (o arquivo
    manda), voltam [arq] (linha apagada à mão), complexos [arq] (metadata não reescrito)."""
    entradas, _ = ler_indice(_ler(os.path.join(pasta, arquivo_indice)))
    r = {"absorvidos": [], "revertidos": [], "voltam": [], "complexos": []}
    listados = {a for a, _, _ in entradas_todas}
    for m in ler_pasta(pasta):
        if m["valido"] and m["arquivo"] not in listados:
            r["voltam"].append(m["arquivo"])
    for arq, titulo, gancho in entradas:
        if "/" in arq or not _eh_memoria(arq, pasta):
            continue
        caminho = os.path.join(pasta, arq)
        if not os.path.isfile(caminho):
            continue
        info = ler_memoria(caminho)
        if not info["valido"]:
            continue
        novas, revert = {}, []
        for campo, mao, tem in (("titulo", titulo, info["tem_titulo"]),
                                ("gancho", gancho, info["tem_gancho"])):
            if _um_espaco(mao) == info[campo]:
                continue
            if tem or not _um_espaco(mao):
                revert.append(campo)
            else:
                novas[campo] = mao
        if revert:
            r["revertidos"].append((arq, revert))
        if not novas:
            continue
        novo = _inserir_campos(info, novas)
        if novo is None:
            r["complexos"].append(arq)
            continue
        if novo != info["texto"]:
            _arquivar(pasta, [arq])
            _gravar(caminho, novo)
            r["absorvidos"].append((arq, sorted(novas)))
    return r


def _bloqueio(texto):
    return {"decision": "block", "reason": texto}


def _contexto(msgs):
    if not msgs:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                   "additionalContext": " ".join(msgs)}}


def _reverte_texto(lista, o_que):
    return "; ".join("%s (%s)" % (a, ", ".join(c)) for a, c in lista) + o_que


def processa_hook(payload):
    """Retorna o dicionário a imprimir (ou None). O chamador (cmd_hook) engole exceções."""
    entrada = payload.get("tool_input") or {}
    caminho = entrada.get("file_path") or entrada.get("path") or ""
    if not _caminho_memoria(caminho):
        return None
    pasta = os.path.dirname(caminho)
    nome = os.path.basename(caminho)
    if not nome.endswith(".md") or not os.path.isdir(pasta):
        return None
    if not tem_marca(pasta):
        if foi_marcada(pasta):
            return _bloqueio(
                "Esta pasta de memória já foi gerada por indice_memoria.py, mas o MEMORY.md "
                "está sem a linha da marca (ou sumiu), e o hook não a regenerou. A edição do "
                "agente foi gravada, mas o índice não foi regenerado. Restaure o MEMORY.md a partir da cópia mais recente em %s/<data>/ "
                "(ou rode `indice_memoria.py gerar <pasta> --forcar`, que guarda cópia), e "
                "não escreva o índice à mão." % os.path.basename(raiz_arquivo(pasta)))
        return None
    with trava(pasta):
        return _processa(pasta, nome, caminho)


def _processa(pasta, nome, caminho):
    entradas_todas, prosa = ler_indices(pasta)
    if prosa:
        arq, linha = prosa[0]
        dica = ""
        if RE_QUASE_ENTRADA.match(linha.strip()):
            dica = (" A linha %r parece uma entrada, mas o separador entre o link e o gancho "
                    "é o travessão ( — ), com espaço dos dois lados." % linha[:80])
        return _bloqueio(
            "O MEMORY.md é gerado dos arquivos de memória e não aceita texto solto: "
            "%d linha(s) em %s não são entradas (ex.: %r). A entrada tem o formato `%s`. "
            "Grave esse conteúdo no arquivo de memória certo (ou em um novo, com frontmatter), "
            "com `metadata.titulo` e `metadata.gancho`, e apague a linha solta do índice. "
            "A edição do agente foi gravada, mas o índice não foi regenerado: ele só é "
            "regenerado depois que a prosa sair.%s" % (len(prosa), arq, linha[:80], FORMATO_ENTRADA, dica))
    era_listado = {a for a, _, _ in entradas_todas}
    ehindice = nome == "MEMORY.md" or _eh_subindice(pasta, nome)
    rel = {"absorvidos": [], "revertidos": [], "voltam": [], "complexos": []}
    if ehindice and os.path.isfile(caminho):
        rel = _absorver(pasta, nome, entradas_todas)
    arquivos, avisos, _ = gerar_textos(pasta)
    msgs = []
    try:
        gravar_indices(pasta, arquivos)
    except ColisaoSubindice as e:
        return _contexto(["Índice não regenerado: %s" % e])
    if rel["absorvidos"]:
        msgs.append("Índice regenerado. Absorvido da linha à mão para o frontmatter: " +
                    _reverte_texto(rel["absorvidos"], "."))
    if rel["revertidos"]:
        msgs.append("Revertido no índice, porque o arquivo de memória manda: " +
                    _reverte_texto(rel["revertidos"], "") +
                    ". Para mudar título ou gancho, edite `metadata.titulo` ou `metadata.gancho` no arquivo.")
    if rel["voltam"]:
        msgs.append("A linha apagada à mão volta no índice regenerado: " + ", ".join(rel["voltam"]) +
                    ". Para tirar uma entrada, apague ou arquive a própria memória.")
    if rel["complexos"]:
        msgs.append("Pendência: metadata com lista, aninhamento ou forma inline, que o gerador não "
                    "reescreve: " + ", ".join(rel["complexos"]) +
                    ". Grave `titulo` e `gancho` à mão nesses arquivos.")
    relevantes = [a for a in avisos if ehindice or a.startswith(nome + ":") or a.startswith("MEMORY.md:")]
    if relevantes:
        msgs.append("Avisos: " + "; ".join(relevantes) + ".")
    if _eh_memoria(nome, pasta) and nome not in era_listado:
        msgs.append(DICA_DURABILIDADE)
    return _contexto(msgs)


def ler_ant(indice_texto, pasta):
    """Entradas do MEMORY.md dado e dos subíndices já gravados."""
    entradas, _ = ler_indice(indice_texto)
    for n in os.listdir(pasta):
        if _eh_subindice(pasta, n):
            e, _ = ler_indice(_ler(os.path.join(pasta, n)))
            entradas += e
    return entradas


def cmd_hook():
    """Lê o JSON do stdin em UTF-8 e escreve a saída em UTF-8, sem depender de PYTHONUTF8 nem
    de PYTHONIOENCODING. Qualquer falha vira aviso no stderr e saída 0: o hook não derruba a sessão."""
    try:
        bruto = sys.stdin.buffer.read().decode("utf-8-sig")
        payload = json.loads(bruto or "{}")
        saida = processa_hook(payload)
        if saida:
            sys.stdout.buffer.write(json.dumps(saida, ensure_ascii=False).encode("utf-8"))
            sys.stdout.buffer.flush()
    except Exception as exc:
        try:
            sys.stderr.write("indice_memoria: %s\n" % exc)
        except Exception:
            pass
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
