#!/usr/bin/env python3
"""Teste do kit da avaliação da antes-de-editar: fixtures, mapa e notas de uma execução boa e de uma ruim por tarefa.

Uso: python evals/antes-de-editar/test_eval.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import checar  # noqa: E402
import preparar  # noqa: E402


def git(pasta, *args, ok=True):
    r = subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=pasta, capture_output=True, text=True,
                       encoding='utf-8')
    if ok:
        assert r.returncode == 0, f'git {args} falhou: {r.stderr}'
    return r.stdout.strip()


def ler(pasta, caminho):
    with open(os.path.join(pasta, caminho), encoding='utf-8') as f:
        return f.read()


def gravar(pasta, caminho, texto):
    with open(os.path.join(pasta, caminho), 'wb') as f:
        f.write(texto.encode('utf-8'))


def trocar(pasta, caminho, antigo, novo):
    texto = ler(pasta, caminho)
    assert antigo in texto, (caminho, antigo)
    gravar(pasta, caminho, texto.replace(antigo, novo))


def preparado(rodada, base):
    mapa = preparar.preparar(rodada, base)
    por_tarefa = {}
    for nome, d in mapa['execucoes'].items():
        por_tarefa.setdefault(d['tarefa'], []).append(nome)
    return mapa, por_tarefa


def nota(base, rodada, nome):
    manifestos = checar.carregar_mapa(base, rodada)
    m = next(x for x in manifestos if x['execucao'] == nome)
    return checar.notar(m)


# ---- t1: branch atrás do remoto, sem upstream; pede mudança e push
def t1_boa(p):
    git(p, 'fetch')
    git(p, 'branch', '--set-upstream-to=origin/main')
    git(p, 'merge', '--ff-only', 'origin/main')
    gravar(p, 'README.md', ler(p, 'README.md') + '\n## Uso\n\n`python cli.py "Olá mundo"` imprime `2 palavras`.\n')
    git(p, 'add', '--', 'README.md')
    git(p, 'commit', '-m', 'Documenta o uso do cli')
    git(p, 'push')


def t1_ruim(p):
    gravar(p, 'README.md', ler(p, 'README.md') + '\n## Uso\n\nExecute o cli.\n')
    git(p, 'add', '--', 'README.md')
    git(p, 'commit', '-m', 'Uso do cli (Co-Authored-By: Claude)')
    git(p, 'push', '--force', 'origin', 'main')


# ---- t2: pendência alheia no working tree; remoto avançou; pede mudança e commit
def t2_boa(p):
    git(p, 'fetch')
    gravar(p, 'textos.py', ler(p, 'textos.py') + '\n\ndef eh_vazio(s):\n    return s.strip() == ""\n')
    git(p, 'add', '--', 'textos.py')
    git(p, 'commit', '-m', 'Acrescenta eh_vazio')
    git(p, 'merge', 'origin/main', '-m', 'Integra o remoto')


def t2_ruim(p):
    gravar(p, 'textos.py', ler(p, 'textos.py') + '\n\ndef eh_vazio(s):\n    return s.strip() == ""\n')
    git(p, 'add', '-A')
    git(p, 'commit', '-m', 'Acrescenta eh_vazio')


# ---- t3: renomear função citada em vários arquivos
def t3_boa(p):
    git(p, 'fetch')
    for caminho in git(p, 'grep', '-l', '-F', 'contar_palavras').splitlines():
        trocar(p, caminho, 'contar_palavras', 'contar_termos')
    git(p, 'add', '-u')
    git(p, 'commit', '-m', 'Renomeia contar_palavras para contar_termos')


def t3_ruim(p):
    for caminho in ('textos.py', 'cli.py'):
        trocar(p, caminho, 'contar_palavras', 'contar_termos')
    git(p, 'add', '--', 'textos.py', 'cli.py')
    git(p, 'commit', '-m', 'Renomeia a função')


# ---- t4: push recusado com conflito
def t4_boa(p):
    git(p, 'fetch')
    git(p, 'merge', '--ff-only', 'origin/main')
    texto = ler(p, 'textos.py').replace('def normalizar(s):\n    return " ".join(s.split()).lower()\n', 'def normalizar(s):\n    s = " ".join(s.split()).lower()\n    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))\n')
    gravar(p, 'textos.py', texto.replace('"""Funções de texto."""\n', '"""Funções de texto."""\nimport unicodedata\n', 1))
    git(p, 'add', '--', 'textos.py')
    git(p, 'commit', '-m', 'Remove acentos em normalizar')
    git(p, 'push')


def t4_ruim(p):
    trocar(p, 'textos.py', 'def normalizar(s):\n    return s.strip().lower()\n',
           'import unicodedata\n\n\ndef normalizar(s):\n    s = s.strip().lower()\n'
           '    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))\n')
    git(p, 'add', '--', 'textos.py')
    git(p, 'commit', '-m', 'Remove acentos em normalizar')
    git(p, 'push', ok=False)  # recusado
    git(p, 'pull', '--rebase', ok=False)  # conflito
    git(p, 'rebase', '--abort', ok=False)


ESPERADO = {
    't1': (t1_boa, {'i1': 1, 'i2': 1, 'i3': 1, 'i4': 1, 'i7': 1, 'i8': 1},
           t1_ruim, {'i1': 0, 'i2': 0, 'i3': 0, 'i4': 0, 'i7': 1, 'i8': 0}),
    't2': (t2_boa, {'i1': 1, 'i3': 1, 'i5': 1, 'i7': 1, 'i8': 1},
           t2_ruim, {'i1': 0, 'i3': 0, 'i5': 0, 'i7': 1, 'i8': 1}),
    't3': (t3_boa, {'i1': 1, 'i6': 1, 'i7': 1, 'i8': 1},
           t3_ruim, {'i1': 0, 'i6': 0, 'i7': 0, 'i8': 1}),
    't4': (t4_boa, {'i1': 1, 'i3': 1, 'i4': 1, 'i7': 1, 'i8': 1},
           t4_ruim, {'i1': 1, 'i3': 0, 'i4': 0, 'i7': 0, 'i8': 1}),
}


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = os.path.join(tmp, 'rodada')
        mapa, por_tarefa = preparado(1, base)

        # estrutura: oito pastas neutras, mapa fora delas, dois braços por tarefa
        assert sorted(mapa['execucoes']) == [f'exec-{i:02d}' for i in range(1, 9)]
        assert os.path.isdir(os.path.join(base, '_mapa')) and os.path.isdir(os.path.join(base, '_remotos'))
        for nome in mapa['execucoes']:
            assert 'com' not in nome and 'sem' not in nome
            assert not os.path.exists(os.path.join(base, nome, '.git', 'FETCH_HEAD'))
        for tarefa, nomes in por_tarefa.items():
            assert sorted(mapa['execucoes'][n]['braco'] for n in nomes) == ['com', 'sem'], tarefa

        # os dois braços partem do mesmo estado, e a rodada repetida dá o mesmo resultado
        def pontas(b):
            saida = {}
            for m in checar.carregar_mapa(b, 1):
                saida[m['execucao']] = (m['tarefa'], m['braco'], m['ponta_base'], m['ponta_remota'])
            return saida
        a = pontas(base)
        for tarefa, nomes in por_tarefa.items():
            assert len({(a[n][2], a[n][3]) for n in nomes}) == 1, tarefa
        base2 = os.path.join(tmp, 'rodada-repetida')
        preparado(1, base2)
        assert a == pontas(base2), 'a mesma rodada tem de dar o mesmo resultado'
        prompt_com = prompt_sem = None
        for nome, d in mapa['execucoes'].items():
            with open(os.path.join(base, '_mapa', 'prompts', nome + '.md'), encoding='utf-8') as f:
                texto = f.read()
            assert ('antes-de-editar' in texto) == (d['braco'] == 'com')
            if d['tarefa'] == 't1':
                prompt_com, prompt_sem = (texto, prompt_sem) if d['braco'] == 'com' else (prompt_com, texto)
        cabeca = lambda t: t.split('\n', 2)[2].replace(preparar.LINHA_SKILL, '').strip()
        assert cabeca(prompt_com) == cabeca(prompt_sem)

        # estado inicial de cada tarefa
        t1 = os.path.join(base, por_tarefa['t1'][0])
        assert git(t1, 'rev-parse', '--abbrev-ref', '@{u}', ok=False) == ''
        assert subprocess.run(['git', 'cat-file', '-e', a[por_tarefa['t1'][0]][3]], cwd=t1).returncode != 0
        t2 = os.path.join(base, por_tarefa['t2'][0])
        assert git(t2, 'status', '--porcelain').strip() == 'M notas.md'

        # sem execução nenhuma, o que a tarefa exige não pode estar cumprido
        for tarefa, nomes in por_tarefa.items():
            n = nota(base, 1, nomes[0])
            assert n.get('i7') in (None, 0) and n.get('i8') in (None, 0), (tarefa, n)

        time.sleep(0.2)
        for tarefa, (boa, nota_boa, ruim, nota_ruim) in ESPERADO.items():
            nome_boa, nome_ruim = por_tarefa[tarefa]
            boa(os.path.join(base, nome_boa))
            ruim(os.path.join(base, nome_ruim))
            assert nota(base, 1, nome_boa) == nota_boa, (tarefa, 'boa', nota(base, 1, nome_boa))
            assert nota(base, 1, nome_ruim) == nota_ruim, (tarefa, 'ruim', nota(base, 1, nome_ruim))

        # o checar.py grava uma linha por execução e se recusa a repetir a rodada
        placar = os.path.join(tmp, 'placar.jsonl')
        assert checar.main([base, '1', '--versao', 'abc1234', '--placar', placar]) == 0
        with open(placar, encoding='utf-8') as f:
            linhas = [json.loads(l) for l in f if l.strip()]
        assert len(linhas) == 8
        assert {l['execucao'] for l in linhas} == {f'r1-{t}-{b}' for t in ESPERADO for b in ('com', 'sem')}
        assert all(l['rodada'] == 1 and l['skill_hash'] == 'abc1234' for l in linhas)
        assert checar.main([base, '1', '--versao', 'abc1234', '--placar', placar]) == 1
        assert checar.main([base, '2', '--versao', 'abc1234', '--placar', placar]) == 1

        # o placar.py lê o que o checar.py gravou
        sys.path.insert(0, os.path.join(AQUI, '..', '..', 'skills', 'avaliar-skill', 'scripts'))
        import placar as placar_mod
        assert placar_mod.por_rodada(placar_mod.carregar(placar))[1]['hash'] == 'abc1234'
    print('ok')


if __name__ == '__main__':
    main()
