#!/usr/bin/env python3
"""Lê o placar de uma avaliação de skill (JSON Lines) e imprime a tabela por rodada e por item.

Marca o item que nunca falha (não mede nada), mostra a diferença contra a linha de base e diz se a avaliação
já pode parar (nota-alvo ou duas rodadas sem melhora).

Uso:
    python placar.py placar.jsonl [--alvo 1.0]
    python placar.py hash caminho/SKILL.md      # hash curto da versão da skill
"""
import argparse
import hashlib
import json
import sys
from collections import defaultdict


def carregar(caminho):
    linhas = []
    with open(caminho, encoding='utf-8') as f:
        for n, texto in enumerate(f, 1):
            texto = texto.strip()
            if not texto:
                continue
            try:
                linha = json.loads(texto)
            except json.JSONDecodeError as e:
                raise ValueError(f'linha {n}: JSON inválido ({e})')
            for campo in ('rodada', 'braco', 'notas'):
                if campo not in linha:
                    raise ValueError(f'linha {n}: falta o campo "{campo}"')
            if linha['braco'] not in ('com', 'sem'):
                raise ValueError(f'linha {n}: braco deve ser "com" ou "sem"')
            linhas.append(linha)
    return linhas


def media(valores):
    return sum(valores) / len(valores) if valores else None


def nota_execucao(linha):
    return media(list(linha['notas'].values()))


def por_rodada(linhas):
    """Devolve {rodada: {'hash', 'com', 'sem', 'custo'}}, com a nota média de cada braço."""
    grupos = defaultdict(lambda: {'com': [], 'sem': [], 'hash': set(), 'custo': 0.0, 'tem_custo': False})
    for l in linhas:
        g = grupos[l['rodada']]
        nota = nota_execucao(l)
        if nota is not None:
            g[l['braco']].append(nota)
        if l.get('skill_hash'):
            g['hash'].add(l['skill_hash'])
        if l.get('custo_usd') is not None:
            g['custo'] += l['custo_usd']
            g['tem_custo'] = True
    saida = {}
    for r in sorted(grupos):
        g = grupos[r]
        saida[r] = {
            'hash': ','.join(sorted(g['hash'])) or '-',
            'com': media(g['com']),
            'sem': media(g['sem']),
            'custo': g['custo'] if g['tem_custo'] else None,
        }
    return saida


def por_item(linhas):
    """Devolve {item: {'com': taxa, 'sem': taxa, 'nunca_falha': bool}}, somando todas as rodadas."""
    contas = defaultdict(lambda: {'com': [], 'sem': []})
    for l in linhas:
        for item, nota in l['notas'].items():
            contas[item][l['braco']].append(nota)
    saida = {}
    for item in sorted(contas):
        c = contas[item]
        todas = c['com'] + c['sem']
        saida[item] = {
            'com': media(c['com']),
            'sem': media(c['sem']),
            'nunca_falha': bool(todas) and all(n >= 1 for n in todas),
        }
    return saida


def diferenca(com, sem):
    if com is None or sem is None:
        return None
    return com - sem


def formatar(valor, casas=2):
    return '-' if valor is None else f'{valor:.{casas}f}'


def formatar_dif(valor):
    return '-' if valor is None else f'{valor:+.2f}'


def veredito(rodadas, alvo):
    """Aplica o critério de parada à série de rodadas do braço com."""
    notas = [(r, d['com']) for r, d in rodadas.items() if d['com'] is not None]
    if not notas:
        return 'sem rodada com a skill'
    if notas[-1][1] >= alvo:
        return f'PARAR: nota-alvo {alvo:.2f} atingida na rodada {notas[-1][0]}'
    melhor = None
    sem_melhora = 0
    for _, nota in notas:
        if melhor is None or nota > melhor:
            melhor = nota
            sem_melhora = 0
        else:
            sem_melhora += 1
    if sem_melhora >= 2:
        return 'PARAR: duas rodadas seguidas sem melhora; revise a rubrica, as tarefas ou a ideia da skill'
    ultimo = rodadas[notas[-1][0]]
    dif = diferenca(ultimo['com'], ultimo['sem'])
    if dif is not None and dif <= 0:
        return 'ATENCAO: sem diferença contra a linha de base na última rodada; a skill pode não valer o custo'
    return 'CONTINUAR: nem a nota-alvo nem a estagnação'


def imprimir(linhas, alvo, saida=sys.stdout):
    rodadas = por_rodada(linhas)
    itens = por_item(linhas)
    p = lambda s='': print(s, file=saida)

    p('Por rodada')
    p(f'{"rodada":>6}  {"versao":<10} {"com":>5} {"sem":>5} {"dif":>6} {"custo":>8}')
    for r, d in rodadas.items():
        custo = '-' if d['custo'] is None else f'{d["custo"]:.2f}'
        p(f'{r:>6}  {d["hash"]:<10} {formatar(d["com"]):>5} {formatar(d["sem"]):>5} '
          f'{formatar_dif(diferenca(d["com"], d["sem"])):>6} {custo:>8}')
    p()
    p('Por item (todas as rodadas)')
    p(f'{"item":<8} {"com":>5} {"sem":>5} {"dif":>6}  nota')
    for item, d in itens.items():
        marca = 'nunca falha: nao mede nada, tirar da rubrica' if d['nunca_falha'] else ''
        p(f'{item:<8} {formatar(d["com"]):>5} {formatar(d["sem"]):>5} '
          f'{formatar_dif(diferenca(d["com"], d["sem"])):>6}  {marca}')
    p()
    p(veredito(rodadas, alvo))
    return rodadas, itens


def hash_arquivo(caminho):
    with open(caminho, 'rb') as f:
        conteudo = f.read().replace(b'\r\n', b'\n')
    return hashlib.sha256(conteudo).hexdigest()[:7]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == 'hash':
        if len(argv) != 2:
            print('uso: placar.py hash <SKILL.md>', file=sys.stderr)
            return 2
        print(hash_arquivo(argv[1]))
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('placar')
    ap.add_argument('--alvo', type=float, default=1.0, help='nota-alvo do braço com (padrão 1.0)')
    args = ap.parse_args(argv)
    try:
        linhas = carregar(args.placar)
    except (OSError, ValueError) as e:
        print(f'erro: {e}', file=sys.stderr)
        return 1
    if not linhas:
        print('erro: placar vazio', file=sys.stderr)
        return 1
    imprimir(linhas, args.alvo)
    return 0


if __name__ == '__main__':
    sys.exit(main())
