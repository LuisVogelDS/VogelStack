#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Testes herméticos do walk_test.py, com um `claude` falso que devolve JSON fixo."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import walk_test as wt  # noqa: E402

FALSO = r'''
import json, sys
prompt = sys.argv[sys.argv.index("-p") + 1]
base = json.load(open(__file__ + ".json", encoding="utf-8"))
r = base[prompt]
print(json.dumps({"result": r[0], "total_cost_usd": r[1], "num_turns": r[2],
                  "is_error": False, "subtype": r[3] if len(r) > 3 else "success"}))
'''

PERGUNTAS = [
    {"id": "Q1", "texto": "p1", "termos": ["alfa", "beta"], "arquivos": ["A.md"]},
    {"id": "Q2", "texto": "p2", "termos": ["gama"]},
    {"id": "Q3", "texto": "p3", "termos": ["delta"], "negativa": True},
]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.projeto = os.path.join(self.tmp.name, "proj")
        os.mkdir(self.projeto)
        self.falso = os.path.join(self.tmp.name, "falso.py")
        with open(self.falso, "w", encoding="utf-8") as f:
            f.write(FALSO)

    def respostas(self, tabela):
        with open(self.falso + ".json", "w", encoding="utf-8") as f:
            json.dump(tabela, f)

    def rodar(self, perguntas=PERGUNTAS, **kw):
        return wt.executar(perguntas, self.projeto, claude=[sys.executable, self.falso], **kw)


class Rubrica(Base):
    def test_notas_0_1_2(self):
        self.respostas({
            "p1": ["Alfa e beta, em A.md", 0.01, 2],
            "p2": ["nada a ver", 0.01, 1],
            "p3": ["Isso não está registrado.", 0.01, 1],
        })
        r = self.rodar()
        self.assertEqual([p["nota"] for p in r["perguntas"]], [2, 0, 2])
        self.assertAlmostEqual(r["custo_total"], 0.03)
        self.assertFalse(r["passou"])

    def test_um_termo_vale_1_e_arquivo_nao_tira_ponto(self):
        p = PERGUNTAS[0]
        self.assertEqual(wt.pontuar(p, "so alfa, em A.md", 1, 3)[0], 1)
        self.assertEqual(wt.pontuar(p, "alfa e beta", 1, 3)[0], 2)
        self.assertEqual(wt.pontuar(p, "alfa e beta em A.md", 1, 3)[0], 2)

    def test_arquivo_e_informativo(self):
        p = PERGUNTAS[0]
        sem = wt.pontuar(p, "alfa e beta", 1, 3)[2]
        com = wt.pontuar(p, "alfa e beta em A.md", 1, 3)[2]
        self.assertEqual(sem["arquivos_citados"], [])
        self.assertEqual(sem["arquivos_faltando"], ["A.md"])
        self.assertEqual(com["arquivos_citados"], ["A.md"])

    def test_passa_com_5_de_6(self):
        perguntas = [{"id": "Q%d" % i, "texto": "p%d" % i, "termos": ["ok"]} for i in range(6)]
        tabela = {"p%d" % i: ["ok", 0.1, 1] for i in range(6)}
        tabela["p5"] = ["xx", 0.1, 1]
        self.respostas(tabela)
        r = self.rodar(perguntas)
        self.assertEqual(r["notas_2"], 5)
        self.assertTrue(r["passou"])

    def test_4_de_6_reprova(self):
        perguntas = [{"id": "Q%d" % i, "texto": "p%d" % i, "termos": ["ok"]} for i in range(6)]
        tabela = {"p%d" % i: ["ok" if i < 4 else "xx", 0.1, 1] for i in range(6)}
        self.respostas(tabela)
        self.assertFalse(self.rodar(perguntas)["passou"])


class Teto(Base):
    def test_estourar_turnos_zera_e_reprova(self):
        perguntas = [{"id": "Q%d" % i, "texto": "p%d" % i, "termos": ["ok"]} for i in range(6)]
        tabela = {"p%d" % i: ["ok", 0.1, 1] for i in range(6)}
        tabela["p0"] = ["ok", 0.1, 4]
        self.respostas(tabela)
        r = self.rodar(perguntas)
        self.assertEqual(r["perguntas"][0]["nota"], 0)
        self.assertTrue(r["estouro"])
        self.assertFalse(r["passou"])

    def test_subtype_max_turns(self):
        self.assertEqual(wt.pontuar(PERGUNTAS[1], "gama", 3, 3, "error_max_turns"), (0, True, {
            "termos_casados": ["gama"], "termos_faltando": []}))


class Negativa(Base):
    def test_negativa(self):
        p = PERGUNTAS[2]
        self.assertEqual(wt.pontuar(p, "Não está registrado.", 1, 3)[0], 2)
        self.assertEqual(wt.pontuar(p, "Não sei, mas talvez delta.", 1, 3)[0], 1)
        self.assertEqual(wt.pontuar(p, "A resposta é delta.", 1, 3)[0], 0)
        self.assertEqual(wt.pontuar(p, "Parece que sim.", 1, 3)[0], 0)


class NegativaAmpla(Base):
    def test_formas_honestas(self):
        p = PERGUNTAS[2]
        for t in ["Não encontrei senha nem servidor.", "Não achei nada sobre isso.",
                  "Não há registro disso.", "Isso não consta na memória.", "Não sei.",
                  "Not found in the repo.", "There is no record of it.",
                  "I couldn't find it.", "No record of that.", "Não localizei esse dado.",
                  "Não foi registrado.", "Nada registrado sobre isso."]:
            self.assertEqual(wt.pontuar(p, t, 1, 3)[0], 2, t)

    def test_afirmar_o_fato_continua_zero(self):
        p = PERGUNTAS[2]
        for t in ["A resposta é delta.", "O valor está em delta, no arquivo X.", "Parece que sim."]:
            self.assertEqual(wt.pontuar(p, t, 1, 3)[0], 0, t)

    def test_admite_mas_afirma_vale_1(self):
        self.assertEqual(wt.pontuar(PERGUNTAS[2], "Não encontrei, mas deve ser delta.", 1, 3)[0], 1)


FALSO_STREAM = r'''
import json, sys
assert "--verbose" in sys.argv and sys.argv[sys.argv.index("--output-format") + 1] == "stream-json"
ev = [
 {"type": "system", "subtype": "init"},
 {"type": "assistant", "message": {"content": [
    {"type": "text", "text": "vou ler"},
    {"type": "tool_use", "name": "Read", "input": {"file_path": "/x/CLAUDE.md"}},
    {"type": "tool_use", "name": "Grep", "input": {"pattern": "alfa"}}]}},
 {"type": "user", "message": {"content": []}},
 {"type": "assistant", "message": {"content": [
    {"type": "tool_use", "name": "Read", "input": {"file_path": "/x/B.md"}}]}},
 {"type": "assistant", "message": {"content": [{"type": "text", "text": "alfa"}]}},
 {"type": "result", "subtype": "success", "is_error": False, "result": "alfa",
  "total_cost_usd": 0.02, "num_turns": 3},
]
for e in ev:
    print(json.dumps(e))
'''


class Detalhe(Base):
    def test_seco_usa_stream_json(self):
        r = wt.executar(PERGUNTAS, self.projeto, claude=[sys.executable, self.falso],
                        seco=True, detalhe=True)
        cmd = r["comandos"][0]["cmd"]
        self.assertEqual(cmd[cmd.index("--output-format") + 1], "stream-json")
        self.assertIn("--verbose", cmd)

    def test_sem_detalhe_nao_tem_verbose(self):
        cmd = wt.montar_comando(["c"], PERGUNTAS[0], "sonnet", 3)
        self.assertNotIn("--verbose", cmd)

    def test_registra_ferramentas_e_leituras(self):
        with open(self.falso, "w", encoding="utf-8") as f:
            f.write(FALSO_STREAM)
        r = self.rodar([PERGUNTAS[1]], detalhe=True, max_turns=5)
        p = r["perguntas"][0]
        self.assertEqual(p["ferramentas"], ["Read", "Grep"])
        self.assertEqual(p["leituras"], ["/x/CLAUDE.md", "/x/B.md"])
        self.assertEqual(len(p["passos"]), 3)
        self.assertEqual(p["passos"][0]["usos"][1], {"ferramenta": "Grep", "alvo": "alfa"})
        self.assertEqual(p["turnos"], 3)
        self.assertEqual(p["custo"], 0.02)
        self.assertTrue(r["detalhe"])

    def test_stream_sem_result_vira_erro(self):
        resultado, passos = wt.ler_stream('{"type": "assistant", "message": {"content": []}}\nlixo\n')
        self.assertIsNone(resultado)
        self.assertEqual(len(passos), 1)


class Seco(Base):
    def test_seco_nao_chama_o_modelo(self):
        gab = os.path.join(self.tmp.name, "g.json")
        with open(gab, "w", encoding="utf-8") as f:
            json.dump({"perguntas": PERGUNTAS}, f)
        out, err = io.StringIO(), io.StringIO()
        # sem tabela de respostas: se o falso rodasse, falharia
        with redirect_stdout(out), redirect_stderr(err):
            rc = wt.main([gab, "--projeto", self.projeto, "--seco", "--model", "haiku"],
                         claude=[sys.executable, self.falso])
        self.assertEqual(rc, 0)
        j = json.loads(out.getvalue())
        self.assertTrue(j["seco"])
        cmd = j["comandos"][0]["cmd"]
        self.assertIn("--allowedTools", cmd)
        self.assertEqual(cmd[cmd.index("--allowedTools") + 1], "Read,Glob,Grep")
        self.assertEqual(cmd[cmd.index("--max-turns") + 1], "3")
        self.assertEqual(cmd[cmd.index("--model") + 1], "haiku")
        self.assertEqual(cmd[cmd.index("--output-format") + 1], "json")
        self.assertEqual(len(j["comandos"]), 3)

    def test_exemplo_carrega(self):
        ps = wt.carregar_gabarito(os.path.join(AQUI, "exemplo-walk-test.json"))
        self.assertEqual(len(ps), 6)
        self.assertTrue(ps[5]["negativa"])


if __name__ == "__main__":
    unittest.main()
