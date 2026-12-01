#!/usr/bin/env python3
"""Prova o check-texto.py com o defeito plantado: cada regra precisa reprovar o que diz reprovar.

Monta um repositório git temporário com um arquivo por caso, roda o checador nele e compara o que ele acusou com o
esperado. Os caracteres são montados por chr(), sem barra invertida, porque a barra é justamente o que se perde no
caminho até o arquivo.

Uso:
    python scripts/test_check_texto.py      # sai com 1 se algum caso falhar
"""
import os
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
CHECADOR = os.path.join(AQUI, 'check-texto.py')

TRACO = chr(0x2014)
MEIA = chr(0x2013)
NL = chr(10)

# (caminho, bytes, deve ser acusado)
CASOS = [
    ('limpo.md', ('Texto, com vírgula: e dois-pontos.' + NL).encode('utf-8'), False),
    ('traco.md', ('Um aposto ' + TRACO + ' aqui.' + NL).encode('utf-8'), True),
    ('meia-entre-espacos.md', ('Um aposto ' + MEIA + ' aqui.' + NL).encode('utf-8'), True),
    ('intervalo.md', ('Páginas 1' + MEIA + '3.' + NL).encode('utf-8'), False),
    ('docs/adr/0001-registro.md', ('Registro ' + TRACO + ' antigo.' + NL).encode('utf-8'), False),
    ('registro/DOSSIE.md', ('Dossiê ' + TRACO + ' datado, declarado com --fora.' + NL).encode('utf-8'), False),
    ('crases.md', ('O traço `' + TRACO + '` é citado como assunto.' + NL).encode('utf-8'), False),
    ('cercado.md', ('```' + NL + 'a ' + TRACO + ' b' + NL + '```' + NL + 'Fim.' + NL).encode('utf-8'), False),
    ('crase-e-fora.md', ('Cita `x` e usa ' + TRACO + ' aqui.' + NL).encode('utf-8'), True),
    ('depois-do-bloco.md', ('```' + NL + 'a' + NL + '```' + NL + 'Usa ' + TRACO + ' aqui.' + NL).encode('utf-8'), True),
    ('script.py', ('# comentário ' + TRACO + ' de código' + NL).encode('utf-8'), False),
    ('form-feed.md', ('C:' + chr(92) + 'pasta' + chr(12) + 'ila' + NL).encode('utf-8'), True),
    ('backspace.py', ('x = 1' + chr(8) + NL).encode('utf-8'), True),
    ('nulo.json', b'{"a": 1}' + bytes([0]) + b'\n', True),
    ('tab-e-crlf.ps1', ('a' + chr(9) + 'b' + chr(13) + NL).encode('utf-8'), False),
    ('imagem.png', bytes([137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 1, 2, 3]), False),
]


def git(raiz, *args):
    subprocess.run(['git', '-C', raiz, *args], check=True, capture_output=True)


def main():
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, 'reconfigure'):
            fluxo.reconfigure(encoding='utf-8', errors='replace')
    falhas = 0
    with tempfile.TemporaryDirectory() as raiz:
        git(raiz, 'init', '-q')
        git(raiz, 'config', 'core.autocrlf', 'false')
        for rel, conteudo, _ in CASOS:
            caminho = os.path.join(raiz, *rel.split('/'))
            os.makedirs(os.path.dirname(caminho), exist_ok=True)
            with open(caminho, 'wb') as fh:
                fh.write(conteudo)
        git(raiz, 'add', '.')
        r = subprocess.run([sys.executable, CHECADOR, '--raiz', raiz, '--fora', 'registro/*'], capture_output=True)
        saida = r.stdout.decode('utf-8', errors='replace')
        acusados = {linha.split(':', 1)[0] for linha in saida.splitlines() if ':' in linha and not linha.startswith(' ')}
        for rel, _, esperado in CASOS:
            if (rel in acusados) != esperado:
                falhas += 1
                print('FALHOU %s: esperado %s' % (rel, 'acusar' if esperado else 'passar'))
        if r.returncode != 1:
            falhas += 1
            print('FALHOU código de saída: esperado 1, veio %d' % r.returncode)
        # O repositório só com os casos limpos tem de passar com código 0.
        for rel, _, esperado in CASOS:
            if esperado:
                git(raiz, 'rm', '-q', '--cached', rel)
        r = subprocess.run([sys.executable, CHECADOR, '--raiz', raiz, '--fora', 'registro/*'], capture_output=True)
        if r.returncode != 0:
            falhas += 1
            print('FALHOU repositório limpo: esperado 0, veio %d' % r.returncode)
            print(r.stdout.decode('utf-8', errors='replace'))
    total = len(CASOS) + 2
    print('%d caso(s), %d falha(s)' % (total, falhas))
    return 1 if falhas else 0


if __name__ == '__main__':
    sys.exit(main())
