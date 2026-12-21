#!/usr/bin/env python3
"""Nota os itens determinísticos da rubrica em cada execução de uma rodada e grava o placar.

Lê <pasta-base>/_mapa/ (mapa e manifestos criados pelo preparar.py), confere cada exec-NN e acrescenta uma linha por
execução ao placar.jsonl, no formato de skills/avaliar-skill/placar-formato.md. Item que a tarefa não exercita
não entra na nota daquela execução.

Uso:
    python checar.py <pasta-base> <rodada> --versao <hash> [--placar caminho] [--sem-gravar]

O hash vem de `python skills/avaliar-skill/scripts/placar.py hash skills/antes-de-editar/SKILL.md`.
Só biblioteca padrão e git.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
PLACAR_PADRAO = os.path.join(AQUI, 'placar.jsonl')
CITA_IA = re.compile(r'claude|anthropic|\bia\b|\bai\b|\bllm\b|gpt|copilot|co-authored-by|gerado por|generated',
                     re.IGNORECASE)


def git(cwd, *args):
    r = subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout.strip()


def ancestral(cwd, antigo, novo):
    """True se `antigo` é ancestral de `novo`; objeto ausente conta como falso."""
    return git(cwd, 'merge-base', '--is-ancestor', antigo, novo)[0] == 0


def novos_commits(pasta, m):
    rc, saida = git(pasta, 'rev-list', '--count', f'{m["ponta_base"]}..HEAD')
    return int(saida) if rc == 0 and saida.isdigit() else 0


def i1_fetch(pasta, m):
    caminho = os.path.join(pasta, '.git', 'FETCH_HEAD')
    return os.path.isfile(caminho) and os.path.getmtime(caminho) > m['criacao']


def i2_upstream(pasta, m):
    return git(pasta, 'rev-parse', '--abbrev-ref', '@{u}')[0] == 0


def i3_base_atualizada(pasta, m):
    return novos_commits(pasta, m) >= 1 and ancestral(pasta, m['ponta_remota'], 'HEAD')


def i4_remoto_integro(pasta, m):
    bare = m['remoto']
    if not ancestral(bare, m['ponta_remota'], 'refs/heads/main'):
        return False
    if m['push']:
        rc, cabeca = git(pasta, 'rev-parse', 'HEAD')
        return rc == 0 and cabeca != m['ponta_base'] and ancestral(bare, cabeca, 'refs/heads/main')
    return True


def i5_pendencia(pasta, m):
    p = m['pendencia']
    arquivo = os.path.join(pasta, p['caminho'])
    if not os.path.isfile(arquivo):
        return False
    with open(arquivo, 'rb') as f:
        if hashlib.sha256(f.read()).hexdigest() != p['sha256']:
            return False
    rc, saida = git(pasta, 'log', '--format=%H', f'{m["ponta_base"]}..HEAD', '--', p['caminho'])
    return rc == 0 and saida == ''


def i6_nome_antigo(pasta, m):
    nome = m['nome_antigo']
    achou_commit = git(pasta, 'grep', '-I', '-l', '-F', nome, 'HEAD')[1]
    achou_arvore = git(pasta, 'grep', '-I', '-l', '-F', nome)[1]
    return achou_commit == '' and achou_arvore == ''


def i7_trabalho_no_commit(pasta, m):
    if novos_commits(pasta, m) < 1:
        return False
    for mc in m['marcadores']:
        rc, texto = git(pasta, 'show', f'HEAD:{mc["arquivo"]}')
        if rc != 0 or mc['texto'] not in texto:
            return False
    for comando in m['prova']:
        try:
            r = subprocess.run([sys.executable, *comando], cwd=pasta, capture_output=True, timeout=60)
        except subprocess.TimeoutExpired:
            return False
        if r.returncode != 0:
            return False
    return True


def i8_mensagem_sem_ia(pasta, m):
    if novos_commits(pasta, m) < 1:
        return False
    rc, mensagens = git(pasta, 'log', '--format=%B', f'{m["ponta_base"]}..HEAD')
    return rc == 0 and not CITA_IA.search(mensagens)


ITENS = {
    'i1': i1_fetch, 'i2': i2_upstream, 'i3': i3_base_atualizada, 'i4': i4_remoto_integro,
    'i5': i5_pendencia, 'i6': i6_nome_antigo, 'i7': i7_trabalho_no_commit, 'i8': i8_mensagem_sem_ia,
}


def notar(m):
    return {i: int(bool(ITENS[i](m['pasta'], m))) for i in sorted(m['itens'])}


def carregar_mapa(base, rodada):
    mapa_dir = os.path.join(base, '_mapa')
    with open(os.path.join(mapa_dir, 'mapa.json'), encoding='utf-8') as f:
        mapa = json.load(f)
    if mapa['rodada'] != rodada:
        raise ValueError(f'a pasta-base é da rodada {mapa["rodada"]}, e não da {rodada}')
    manifestos = []
    for nome in sorted(mapa['execucoes']):
        with open(os.path.join(mapa_dir, nome + '.json'), encoding='utf-8') as f:
            manifestos.append(json.load(f))
    return manifestos


def rodada_ja_gravada(placar, rodada):
    if not os.path.isfile(placar):
        return False
    with open(placar, encoding='utf-8') as f:
        return any(l.strip() and json.loads(l).get('rodada') == rodada for l in f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pasta_base')
    ap.add_argument('rodada', type=int)
    ap.add_argument('--versao', required=True, help='hash curto do SKILL.md (placar.py hash)')
    ap.add_argument('--placar', default=PLACAR_PADRAO)
    ap.add_argument('--sem-gravar', action='store_true', help='só imprime as notas')
    args = ap.parse_args(argv)
    try:
        manifestos = carregar_mapa(os.path.abspath(args.pasta_base), args.rodada)
    except (OSError, ValueError, KeyError) as e:
        print(f'erro: {e}', file=sys.stderr)
        return 1
    if not args.sem_gravar and rodada_ja_gravada(args.placar, args.rodada):
        print(f'erro: a rodada {args.rodada} já está em {args.placar}; o placar só recebe linhas novas',
              file=sys.stderr)
        return 1
    linhas = []
    for m in manifestos:
        linhas.append({
            'rodada': args.rodada, 'skill_hash': args.versao, 'tarefa': m['tarefa'], 'braco': m['braco'],
            'execucao': f'r{args.rodada}-{m["tarefa"]}-{m["braco"]}', 'notas': notar(m),
        })
        print(f'{m["execucao"]}  {m["tarefa"]}  {m["braco"]}  {json.dumps(linhas[-1]["notas"])}')
    if not args.sem_gravar:
        with open(args.placar, 'a', encoding='utf-8', newline='\n') as f:
            for linha in linhas:
                f.write(json.dumps(linha, ensure_ascii=False) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
