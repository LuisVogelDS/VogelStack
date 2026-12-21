#!/usr/bin/env python3
"""Teste curto do placar.py: o item que nunca falha, a diferença e o critério de parada.

Uso: python skills/avaliar-skill/scripts/test_placar.py
"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import placar  # noqa: E402


def linha(r, braco, notas, h='h1'):
    return {'rodada': r, 'braco': braco, 'notas': notas, 'skill_hash': h, 'custo_usd': 0.1}


def main():
    # i1 passa sempre (nunca falha); i2 só passa com a skill.
    linhas = [
        linha(1, 'com', {'i1': 1, 'i2': 1}), linha(1, 'sem', {'i1': 1, 'i2': 0}),
        linha(2, 'com', {'i1': 1, 'i2': 0}), linha(2, 'sem', {'i1': 1, 'i2': 0}),
        linha(3, 'com', {'i1': 1, 'i2': 0}), linha(3, 'sem', {'i1': 1, 'i2': 0}),
    ]
    itens = placar.por_item(linhas)
    assert itens['i1']['nunca_falha'] and not itens['i2']['nunca_falha']
    assert placar.diferenca(itens['i2']['com'], itens['i2']['sem']) == 1 / 3 - 0
    rodadas = placar.por_rodada(linhas)
    assert rodadas[1]['com'] == 1.0 and rodadas[2]['com'] == 0.5
    assert placar.veredito(rodadas, 1.0).startswith('PARAR: duas rodadas')
    assert placar.veredito({1: rodadas[1]}, 1.0).startswith('PARAR: nota-alvo')

    sem_dif = {1: {'com': 0.5, 'sem': 0.5}}
    assert placar.veredito(sem_dif, 1.0).startswith('ATENCAO')

    saida = io.StringIO()
    placar.imprimir(linhas, 1.0, saida)
    assert 'nunca falha' in saida.getvalue()

    with tempfile.TemporaryDirectory() as pasta:
        ruim = os.path.join(pasta, 'ruim.jsonl')
        with open(ruim, 'w', encoding='utf-8') as f:
            f.write('{"rodada":1,"braco":"talvez","notas":{}}\n')
        assert placar.main([ruim]) == 1
        skill = os.path.join(pasta, 'SKILL.md')
        with open(skill, 'wb') as f:
            f.write(b'a\r\nb\n')
        with open(skill + '2', 'wb') as f:
            f.write(b'a\nb\n')
        assert placar.hash_arquivo(skill) == placar.hash_arquivo(skill + '2')
    print('ok')


if __name__ == '__main__':
    main()
