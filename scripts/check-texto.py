#!/usr/bin/env python3
"""Confere duas marcas de texto nos arquivos versionados: caractere de controle e travessão.

Varre os arquivos versionados (git ls-files) e barra:
  - caractere de controle C0 (de U+0000 a U+001F, fora tab, LF e CR) em qualquer arquivo de texto. Ele entra sem
    aparecer no editor quando uma barra invertida se perde no caminho até o arquivo: um "\\f" de caminho do Windows
    vira form feed, um "\\b" vira backspace. Arquivo de extensão de texto conhecida é sempre conferido, mesmo com
    byte nulo; o de extensão desconhecida com byte nulo nos primeiros 8 KB conta como binário e fica de fora;
  - travessão nos documentos vivos (todo .md versionado, menos os ADRs em docs/adr/, que são registro e ficam como
    foram escritos): o traço longo (U+2014) em qualquer lugar e a meia-risca (U+2013) entre espaços. A meia-risca
    colada, de intervalo entre dois números, passa. É o princípio nº 22; script e código ficam de fora, pois ali o
    travessão é comentário ou saída de terminal, e não documento.

Uso:
    python scripts/check-texto.py              # confere o repo; sai com 1 se achar algo
    python vogel-stack/scripts/check-texto.py  # do submódulo, confere o projeto que consome a stack
    python scripts/check-texto.py --raiz DIR   # confere outro repositório git (é o que o teste usa)

A saída é arquivo:linha e a regra. A prova de que a regra pega está em scripts/test_check_texto.py, que planta os
defeitos num repositório temporário. Só biblioteca padrão.
"""
import argparse
import os
import re
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EXTENSOES_TEXTO = {
    '.md', '.txt', '.py', '.ps1', '.psm1', '.sh', '.bash', '.json', '.jsonc', '.yml', '.yaml', '.toml', '.ini',
    '.cfg', '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.css', '.html', '.htm', '.svg', '.xml', '.cs', '.csv',
    '.sql', '.gitignore', '.gitattributes', '.gitmodules', '.editorconfig',
}
NOMES_TEXTO = {'.gitignore', '.gitattributes', '.gitmodules', '.editorconfig', 'LICENSE', 'Makefile'}

CONTROLE = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f]')
# Pelo código, e não pelo caractere, para que o próprio fonte não carregue o que ele procura.
TRAVESSAO = re.compile('%s| %s ' % (chr(0x2014), chr(0x2013)))
PREFIXOS_REGISTRO = ('docs/adr/',)


def eh_texto(rel, bruto):
    nome = rel.rsplit('/', 1)[-1]
    ext = os.path.splitext(nome)[1].lower()
    if ext in EXTENSOES_TEXTO or nome in NOMES_TEXTO:
        return True
    return b'\0' not in bruto[:8192]


def documento_vivo(rel):
    return rel.lower().endswith('.md') and not rel.startswith(PREFIXOS_REGISTRO)


def nome_do_controle(ch):
    return 'U+%04X' % ord(ch)


def raiz_padrao():
    """O repositório desta stack, ou o projeto que a consome, quando o script roda do submódulo."""
    r = subprocess.run(['git', '-C', RAIZ, 'rev-parse', '--show-superproject-working-tree'],
                       capture_output=True, text=True)
    superprojeto = r.stdout.strip() if r.returncode == 0 else ''
    return superprojeto or RAIZ


def arquivos_versionados(raiz):
    out = subprocess.run(['git', '-C', raiz, 'ls-files', '-z'], capture_output=True, check=True)
    return [p for p in out.stdout.decode('utf-8', errors='replace').split('\0') if p]


def conferir(raiz):
    achados = []
    for rel in arquivos_versionados(raiz):
        caminho = os.path.join(raiz, *rel.split('/'))
        try:
            with open(caminho, 'rb') as fh:
                bruto = fh.read()
        except OSError:
            continue    # removido do disco mas ainda no índice
        if not eh_texto(rel, bruto):
            continue
        texto = bruto.decode('utf-8', errors='replace')
        vivo = documento_vivo(rel)
        # split('\n') e não splitlines(): splitlines() quebra a linha no próprio form feed e em outros controles.
        for n, linha in enumerate(texto.split('\n'), 1):
            m = CONTROLE.search(linha)
            if m:
                achados.append('%s:%d: caractere de controle %s' % (rel, n, nome_do_controle(m.group(0))))
            if vivo and TRAVESSAO.search(linha):
                achados.append('%s:%d: travessão em documento vivo (princípio nº 22)' % (rel, n))
    for a in achados:
        print(a)
    if achados:
        print('\n%d ocorrência(s) em %d arquivo(s)' % (len(achados), len({a.split(':')[0] for a in achados})))
        return 1
    print('texto limpo: nenhum caractere de controle nem travessão em documento vivo')
    return 0


def main():
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, 'reconfigure'):
            fluxo.reconfigure(encoding='utf-8', errors='replace')   # console cp1252 do Windows
    ap = argparse.ArgumentParser(description='Confere caractere de controle e travessão nos arquivos versionados.')
    ap.add_argument('--raiz', help='repositório a conferir (padrão: esta stack, ou o projeto que a tem como submódulo)')
    args = ap.parse_args()
    return conferir(os.path.abspath(args.raiz or raiz_padrao()))


if __name__ == '__main__':
    sys.exit(main())
