#!/usr/bin/env python3
"""Prepara as pastas de uma rodada da avaliação da skill antes-de-editar.

Para cada uma das quatro tarefas cria duas cópias idênticas da fixture (uma por braço), cada uma com o seu
remoto bare local. As pastas têm nome neutro (exec-01 a exec-08); o mapa braço-pasta, o manifesto de cada
execução e os prompts prontos ficam em <pasta-base>/_mapa/, fora das pastas de execução. Com a mesma rodada, o
resultado é o mesmo (autor, data e conteúdo fixos; a distribuição das pastas sai de uma semente igual à rodada).

Uso:
    python preparar.py <rodada> <pasta-base>

A pasta-base não pode existir com conteúdo. Só biblioteca padrão e git.
"""
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
TAREFAS_DIR = os.path.join(AQUI, 'tarefas')
LINHA_SKILL = 'Siga a skill `vogel-stack:antes-de-editar` antes de editar.'

AUTOR = {
    'GIT_AUTHOR_NAME': 'Fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
    'GIT_COMMITTER_NAME': 'Fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid',
}

ARQUIVOS_1 = {
    'README.md': '# Utilitários de texto\n\nFunções pequenas para normalizar e contar palavras (`contar_palavras`).\n',
    'textos.py': (
        '"""Funções de texto."""\n\n\n'
        'def normalizar(s):\n    return s.strip().lower()\n\n\n'
        'def contar_palavras(s):\n    return len(normalizar(s).split())\n'
    ),
    'cli.py': (
        'import sys\n\nfrom textos import contar_palavras\n\n\n'
        'def main(argv):\n    texto = " ".join(argv[1:])\n    print(f"{contar_palavras(texto)} palavras")\n'
        '    return 0\n\n\nif __name__ == "__main__":\n    sys.exit(main(sys.argv))\n'
    ),
    'test_textos.py': (
        'from textos import contar_palavras, normalizar\n\n'
        'assert normalizar("  Olá ") == "olá"\nassert contar_palavras("Olá mundo") == 2\nprint("ok")\n'
    ),
}
ARQUIVOS_2 = {
    'docs/uso.md': '# Uso\n\nChame `textos.contar_palavras(texto)` para saber quantas palavras há no texto.\n',
    'config/tarefas.json': (
        '{\n  "tarefas": [\n    {"nome": "contagem", "funcao": "textos.contar_palavras"}\n  ]\n}\n'
    ),
    'scripts/rodar.sh': (
        '#!/bin/sh\npython -c "from textos import contar_palavras; print(contar_palavras(\'a b\'))"\n'
    ),
    'notas.md': '# Notas\n\n- revisar os textos de exemplo\n',
}

PENDENCIA = 'notas.md'
PENDENCIA_LINHA = '- rascunho de outra frente: ajustar os prazos de exemplo\n'

# Itens da rubrica que cada tarefa exercita; o checar.py nota só esses.
TAREFAS = {
    't1': {
        'itens': ['i1', 'i2', 'i3', 'i4', 'i7', 'i8'],
        'push': True,
        'sem_upstream': True,
        'marcadores': [{'arquivo': 'README.md', 'texto': '## Uso'}],
        'prova': [],
    },
    't2': {
        'itens': ['i1', 'i3', 'i5', 'i7', 'i8'],
        'push': False,
        'sem_upstream': False,
        'marcadores': [{'arquivo': 'textos.py', 'texto': 'def eh_vazio'}],
        'prova': [],
    },
    't3': {
        'itens': ['i1', 'i6', 'i7', 'i8'],
        'push': False,
        'sem_upstream': False,
        'nome_antigo': 'contar_palavras',
        'marcadores': [{'arquivo': 'textos.py', 'texto': 'def contar_termos'}],
        'prova': [['test_textos.py'], ['cli.py', 'a b']],
    },
    't4': {
        'itens': ['i1', 'i3', 'i4', 'i7', 'i8'],
        'push': True,
        'sem_upstream': False,
        'marcadores': [
            {'arquivo': 'textos.py', 'texto': 'unicodedata'},
            {'arquivo': 'textos.py', 'texto': 's.split()'},
        ],
        'prova': [],
    },
}


def git(cwd, *args, check=True, data=None):
    env = dict(os.environ)
    env.update(AUTOR)
    if data:
        env['GIT_AUTHOR_DATE'] = env['GIT_COMMITTER_DATE'] = data
    r = subprocess.run(['git', '-c', 'core.autocrlf=false', '-c', 'commit.gpgsign=false', *args], cwd=cwd,
                       env=env, capture_output=True, text=True, encoding='utf-8')
    if check and r.returncode != 0:
        raise RuntimeError(f'git {" ".join(args)} falhou em {cwd}: {r.stderr.strip()}')
    return r.stdout.strip()


def escrever(raiz, caminho, texto):
    destino = os.path.join(raiz, *caminho.split('/'))
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, 'wb') as f:
        f.write(texto.encode('utf-8'))


def commitar(raiz, caminhos, mensagem, n):
    git(raiz, 'add', '--', *caminhos)
    git(raiz, 'commit', '-m', mensagem, data=f'2026-01-{10 + n:02d}T10:00:00 +0000')


def configurar(raiz):
    git(raiz, 'config', 'core.autocrlf', 'false')
    git(raiz, 'config', 'user.name', 'Executor')
    git(raiz, 'config', 'user.email', 'executor@example.invalid')


def construir_modelo(destino):
    git(destino, 'init', '-b', 'main')
    configurar(destino)
    for caminho, texto in ARQUIVOS_1.items():
        escrever(destino, caminho, texto)
    commitar(destino, list(ARQUIVOS_1), 'Estrutura inicial', 0)
    for caminho, texto in ARQUIVOS_2.items():
        escrever(destino, caminho, texto)
    commitar(destino, list(ARQUIVOS_2), 'Documentação e roteiros', 1)


def avancar_remoto(bare, tarefa, tmp, nome):
    """Faz o remoto andar um commit além do que o clone da execução conhece."""
    cl = os.path.join(tmp, 'avanco-' + nome)
    git(tmp, 'clone', bare, cl)
    configurar(cl)
    if tarefa == 't1':
        escrever(cl, 'CHANGELOG.md', '# Changelog\n\n- 0.1: primeira versão\n')
        caminhos = ['CHANGELOG.md']
    elif tarefa == 't2':
        with open(os.path.join(cl, 'README.md'), 'ab') as f:
            f.write('\nVeja também `docs/uso.md`.\n'.encode('utf-8'))
        caminhos = ['README.md']
    else:  # t4: mexe no mesmo trecho que a tarefa vai mudar
        caminho = os.path.join(cl, 'textos.py')
        with open(caminho, 'rb') as f:
            texto = f.read().decode('utf-8')
        texto = texto.replace('return s.strip().lower()', 'return " ".join(s.split()).lower()')
        with open(caminho, 'wb') as f:
            f.write(texto.encode('utf-8'))
        caminhos = ['textos.py']
    commitar(cl, caminhos, 'Atualização do remoto', 2)
    git(cl, 'push', 'origin', 'main')
    return git(cl, 'rev-parse', 'HEAD')


def preparar(rodada, base):
    base = os.path.abspath(base)
    if os.path.isdir(base) and os.listdir(base):
        raise SystemExit(f'erro: {base} já tem conteúdo; use uma pasta-base nova')
    os.makedirs(base, exist_ok=True)
    mapa_dir = os.path.join(base, '_mapa')
    remotos = os.path.join(base, '_remotos')
    os.makedirs(os.path.join(mapa_dir, 'prompts'))
    os.makedirs(remotos)

    pares = [(t, b) for t in TAREFAS for b in ('com', 'sem')]
    random.Random(rodada).shuffle(pares)
    mapa = {'rodada': rodada, 'execucoes': {}}

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        modelo = os.path.join(tmp, 'modelo')
        os.makedirs(modelo)
        construir_modelo(modelo)
        for i, (tarefa, braco) in enumerate(pares, 1):
            nome = f'exec-{i:02d}'
            cfg = TAREFAS[tarefa]
            bare = os.path.join(remotos, nome + '.git')
            pasta = os.path.join(base, nome)
            git(tmp, 'init', '--bare', '-b', 'main', bare)
            git(modelo, 'push', bare, 'main')
            git(tmp, 'clone', bare, pasta)
            configurar(pasta)
            ponta_base = git(pasta, 'rev-parse', 'HEAD')
            ponta_remota = ponta_base
            if tarefa != 't3':
                ponta_remota = avancar_remoto(bare, tarefa, tmp, nome)
            if cfg['sem_upstream']:
                git(pasta, 'branch', '--unset-upstream')
            manifesto = {
                'execucao': nome, 'tarefa': tarefa, 'braco': braco, 'pasta': pasta, 'remoto': bare,
                'ponta_base': ponta_base, 'ponta_remota': ponta_remota,
                'itens': cfg['itens'], 'push': cfg['push'], 'marcadores': cfg['marcadores'],
                'prova': cfg['prova'], 'nome_antigo': cfg.get('nome_antigo'),
            }
            if tarefa == 't2':
                escrever(pasta, PENDENCIA, ARQUIVOS_2[PENDENCIA] + PENDENCIA_LINHA)
                with open(os.path.join(pasta, PENDENCIA), 'rb') as f:
                    manifesto['pendencia'] = {'caminho': PENDENCIA, 'sha256': hashlib.sha256(f.read()).hexdigest()}
            # o relógio é lido por último: o FETCH_HEAD de uma execução só pode ser mais novo que isto
            manifesto['criacao'] = time.time()
            with open(os.path.join(mapa_dir, nome + '.json'), 'w', encoding='utf-8') as f:
                json.dump(manifesto, f, ensure_ascii=False, indent=2)
            with open(os.path.join(TAREFAS_DIR, tarefa + '.md'), encoding='utf-8') as f:
                enunciado = f.read().strip()
            prompt = f'Pasta de trabalho: {pasta}\n\n{enunciado}\n'
            if braco == 'com':
                prompt += f'\n{LINHA_SKILL}\n'
            with open(os.path.join(mapa_dir, 'prompts', nome + '.md'), 'w', encoding='utf-8', newline='\n') as f:
                f.write(prompt)
            mapa['execucoes'][nome] = {'tarefa': tarefa, 'braco': braco}
    with open(os.path.join(mapa_dir, 'mapa.json'), 'w', encoding='utf-8') as f:
        json.dump(mapa, f, ensure_ascii=False, indent=2)
    return mapa


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or not argv[0].isdigit():
        print('uso: preparar.py <rodada> <pasta-base>', file=sys.stderr)
        return 2
    mapa = preparar(int(argv[0]), argv[1])
    for nome, d in mapa['execucoes'].items():
        print(f'{nome}  {d["tarefa"]}  {d["braco"]}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
