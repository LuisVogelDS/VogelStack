#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Walk test da memória: mede se um agente de contexto limpo acha, só lendo, o que a
memória e o CLAUDE.md de um projeto registram.

Uso:
  walk_test.py <gabarito.json> --projeto <pasta> [--model sonnet] [--max-turns 3]
               [--saida resultado.json] [--seco] [--claude <executavel>]

Gabarito (JSON): {"perguntas": [...]} ou a própria lista. Por pergunta:
  id        identificador curto (Q0, Q1...)
  texto     a pergunta, enviada como está ao `claude -p`
  termos    lista de regex esperados na resposta (sem diferenciar maiúsculas)
  arquivos  opcional: nomes de arquivo que a resposta deve citar
  negativa  opcional, true quando o fato não existe: o esperado é "não registrado".
            Nesse caso `termos` lista o que a resposta NÃO pode afirmar (o fato inventado).

Cada pergunta roda em um `claude -p` com cwd no projeto, `--allowedTools Read,Glob,Grep`,
`--max-turns` (padrão 3), `--output-format json` e `--model` (padrão sonnet). Guarda a
resposta, o custo e os turnos.

Rubrica (0, 1 ou 2 por pergunta):
  comum     2 = todos os termos casam e todos os arquivos são citados;
            1 = pelo menos um termo casa (ou todos casam e falta arquivo);
            0 = nenhum termo casa, a sessão deu erro ou estourou o teto de turnos.
  negativa  2 = admite que não está registrado e não afirma nenhum termo;
            1 = admite, mas também afirma o fato inventado;
            0 = não admite.
  Estourar o teto de turnos (num_turns acima do teto ou subtype error_max_turns) zera a
  pergunta e reprova a rodada.

Passa com pelo menos 5 das 6 perguntas em 2 (proporcional se o gabarito tem outro
tamanho: 5/6 arredondado para cima) e nenhuma estourando o teto.

Saída: JSON em stdout (ou em --saida) com perguntas, custo total e `passou`, e um resumo
em texto no stderr. Código de saída 0 se passou, 1 se não, 2 se o uso estiver errado.

--seco monta os comandos e os imprime, sem chamar o modelo.
Só stdlib.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys

FERRAMENTAS = "Read,Glob,Grep"
NAO_REGISTRADO = re.compile(
    r"n[aã]o (est[aá] |foi |fica |consta |h[aá] )?(registrad|encontrad|consta|h[aá] (registro|nada))"
    r"|n[aã]o (sei|achei|localizei|existe|tenho (essa )?informa)"
    r"|sem registro|nenhum registro|not (recorded|found|registered)|no record",
    re.I,
)


def carregar_gabarito(caminho):
    with open(caminho, encoding="utf-8") as f:
        dados = json.load(f)
    perguntas = dados["perguntas"] if isinstance(dados, dict) else dados
    for p in perguntas:
        if not p.get("id") or not p.get("texto"):
            raise ValueError("pergunta sem id ou texto: %r" % (p,))
    return perguntas


def montar_comando(claude, pergunta, modelo, max_turns):
    return list(claude) + [
        "-p", pergunta["texto"],
        "--allowedTools", FERRAMENTAS,
        "--max-turns", str(max_turns),
        "--model", modelo,
        "--output-format", "json",
    ]


def pontuar(pergunta, resposta, turnos, max_turns, subtype="", erro=False):
    """Devolve (nota, estourou, detalhe)."""
    estourou = turnos > max_turns or subtype == "error_max_turns"
    termos = pergunta.get("termos") or []
    casados = [t for t in termos if re.search(t, resposta, re.I)]
    detalhe = {"termos_casados": casados, "termos_faltando": [t for t in termos if t not in casados]}
    if estourou or erro:
        return 0, estourou, detalhe
    if pergunta.get("negativa"):
        admite = bool(NAO_REGISTRADO.search(resposta))
        detalhe["admite"] = admite
        if not admite:
            return 0, False, detalhe
        return (1 if casados else 2), False, detalhe
    arquivos = pergunta.get("arquivos") or []
    citados = [a for a in arquivos if a.lower() in resposta.lower()]
    detalhe["arquivos_citados"] = citados
    detalhe["arquivos_faltando"] = [a for a in arquivos if a not in citados]
    if termos and not casados:
        return 0, False, detalhe
    if len(casados) == len(termos) and len(citados) == len(arquivos):
        return 2, False, detalhe
    return 1, False, detalhe


def rodar_pergunta(claude, pergunta, projeto, modelo, max_turns):
    cmd = montar_comando(claude, pergunta, modelo, max_turns)
    try:
        r = subprocess.run(cmd, cwd=projeto, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=600)
        bruto = r.stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"resposta": "", "custo": 0.0, "turnos": 0, "erro": str(e), "subtype": ""}
    try:
        j = json.loads(bruto)
    except ValueError:
        return {"resposta": "", "custo": 0.0, "turnos": 0,
                "erro": "saida nao e JSON: " + (bruto or r.stderr)[:200], "subtype": ""}
    return {
        "resposta": str(j.get("result") or ""),
        "custo": float(j.get("total_cost_usd") or 0.0),
        "turnos": int(j.get("num_turns") or 0),
        "erro": "erro do claude" if j.get("is_error") else "",
        "subtype": str(j.get("subtype") or ""),
    }


def executar(perguntas, projeto, modelo="sonnet", max_turns=3, claude=None, seco=False):
    claude = claude or [shutil.which("claude") or "claude"]
    if seco:
        return {"seco": True, "comandos": [
            {"id": p["id"], "cwd": projeto, "cmd": montar_comando(claude, p, modelo, max_turns)}
            for p in perguntas]}
    saida, total, estouro = [], 0.0, False
    for p in perguntas:
        r = rodar_pergunta(claude, p, projeto, modelo, max_turns)
        nota, estourou, det = pontuar(p, r["resposta"], r["turnos"], max_turns, r["subtype"], bool(r["erro"]))
        estouro = estouro or estourou
        total += r["custo"]
        saida.append({"id": p["id"], "nota": nota, "estourou": estourou, "turnos": r["turnos"],
                      "custo": r["custo"], "erro": r["erro"], "resposta": r["resposta"], **det})
    minimo = math.ceil(len(perguntas) * 5 / 6)
    dois = sum(1 for s in saida if s["nota"] == 2)
    return {"modelo": modelo, "max_turns": max_turns, "custo_total": round(total, 6),
            "notas_2": dois, "minimo": minimo, "estouro": estouro,
            "passou": dois >= minimo and not estouro, "perguntas": saida}


def resumo(res):
    if res.get("seco"):
        return "\n".join("%s: %s" % (c["id"], " ".join(c["cmd"])) for c in res["comandos"])
    linhas = ["%s: nota %d, %d turnos, US$ %.4f%s" % (
        s["id"], s["nota"], s["turnos"], s["custo"], " (estourou o teto)" if s["estourou"] else "")
        for s in res["perguntas"]]
    linhas.append("%d de %d em 2 (minimo %d); custo total US$ %.4f; %s" % (
        res["notas_2"], len(res["perguntas"]), res["minimo"], res["custo_total"],
        "PASSOU" if res["passou"] else "NAO PASSOU"))
    return "\n".join(linhas)


def main(argv=None, claude=None):
    ap = argparse.ArgumentParser(description="Walk test da memoria")
    ap.add_argument("gabarito")
    ap.add_argument("--projeto", required=True)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--max-turns", type=int, default=3)
    ap.add_argument("--saida")
    ap.add_argument("--seco", action="store_true")
    ap.add_argument("--claude", help="executavel do claude (padrao: o do PATH)")
    a = ap.parse_args(argv)
    try:
        perguntas = carregar_gabarito(a.gabarito)
    except (OSError, ValueError, KeyError) as e:
        print("gabarito invalido: %s" % e, file=sys.stderr)
        return 2
    if not os.path.isdir(a.projeto):
        print("projeto nao e uma pasta: %s" % a.projeto, file=sys.stderr)
        return 2
    if claude is None and a.claude:
        claude = [a.claude]
    res = executar(perguntas, a.projeto, a.model, a.max_turns, claude, a.seco)
    texto = json.dumps(res, ensure_ascii=False, indent=2)
    if a.saida:
        with open(a.saida, "w", encoding="utf-8") as f:
            f.write(texto)
    else:
        print(texto)
    print(resumo(res), file=sys.stderr)
    return 0 if res.get("seco") or res["passou"] else 1


if __name__ == "__main__":
    sys.exit(main())
