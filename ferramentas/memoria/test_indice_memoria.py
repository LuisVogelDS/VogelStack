#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Testes herméticos do indice_memoria.py, sobre pastas de fixture em diretorio temporario."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import indice_memoria as im  # noqa: E402

HOOK = os.path.join(os.path.dirname(os.path.dirname(AQUI)), "hooks", "memoria-indice.py")


def memoria(pasta, nome, tipo="project", titulo=None, gancho=None, corpo="corpo\n", antigo=False, nl="\n"):
    meta = ["metadata:", "  node_type: memory"]
    if not antigo:
        meta.append("  type: " + tipo)
        if titulo:
            meta.append('  titulo: "%s"' % titulo)
        if gancho:
            meta.append('  gancho: "%s"' % gancho)
    topo = ["---", "name: " + nome[:-3], "description: desc de " + nome[:-3]]
    if antigo:
        topo.append("type: " + tipo)
    txt = nl.join(topo + meta + ["---", ""]) + corpo.replace("\n", nl)
    with open(os.path.join(pasta, nome), "wb") as f:
        f.write(txt.encode("utf-8"))


def le(pasta, nome):
    with open(os.path.join(pasta, nome), "rb") as f:
        return f.read().decode("utf-8")


def mudo(*a, **k):
    pass


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = self.tmp.name
        self.pasta = os.path.join(self.raiz, ".claude", "projects", "proj", "memory")
        os.makedirs(self.pasta)

    def tearDown(self):
        self.tmp.cleanup()

    def indice_antigo(self):
        memoria(self.pasta, "a.md", tipo="user")
        memoria(self.pasta, "b.md", tipo="feedback", corpo="x\ny\n")
        memoria(self.pasta, "c.md", antigo=True, tipo="reference")
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8", newline="") as f:
            f.write("- [Alfa](a.md) — gancho a\n- [Beta](b.md) — gancho b: com dois pontos\n- [Gama](c.md) — g\n")

    def hook(self, arquivo):
        p = {"tool_name": "Edit", "tool_input": {"file_path": os.path.join(self.pasta, arquivo)}}
        return im.processa_hook(p)


class Migracao(Base):
    def test_ponto_fixo_e_copia(self):
        self.indice_antigo()
        antigos = {n: le(self.pasta, n) for n in ("a.md", "b.md", "c.md", "MEMORY.md")}
        esperado = {("a.md", "Alfa", "gancho a"), ("b.md", "Beta", "gancho b: com dois pontos"), ("c.md", "Gama", "g")}
        self.assertEqual(im.cmd_migrar(self.pasta, saida=mudo), 0)
        self.assertEqual(im.conjunto_gerado(self.pasta), esperado)
        entradas, prosa = im.ler_indice(le(self.pasta, "MEMORY.md"))
        self.assertEqual(set(entradas), esperado)
        self.assertEqual(prosa, [])
        self.assertTrue(le(self.pasta, "MEMORY.md").startswith(im.MARCA))
        # copia guardada, identica ao original
        dest = os.path.join(self.pasta, "_arquivo", im.datetime.date.today().isoformat())
        for n, t in antigos.items():
            self.assertEqual(le(dest, n), t)
        # so o frontmatter mudou: o corpo e o resto ficam iguais
        for n in ("a.md", "b.md", "c.md"):
            novo = le(self.pasta, n).splitlines(keepends=True)
            ant = antigos[n].splitlines(keepends=True)
            self.assertEqual(novo[-1], ant[-1])
            self.assertEqual([l for l in novo if "titulo:" not in l and "gancho:" not in l and "metadata:" not in l],
                             [l for l in ant if "metadata:" not in l])
        # idempotente
        self.assertEqual(im.cmd_migrar(self.pasta, saida=mudo), 0)
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 0)

    def test_preserva_crlf(self):
        memoria(self.pasta, "a.md", nl="\r\n")
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8") as f:
            f.write("- [Alfa](a.md) — g\n")
        self.assertEqual(im.cmd_migrar(self.pasta, saida=mudo), 0)
        txt = le(self.pasta, "a.md")
        self.assertNotIn("\n", txt.replace("\r\n", ""))

    def test_prosa_e_orfa_param_sem_gravar(self):
        self.indice_antigo()
        memoria(self.pasta, "orfa.md")
        with open(os.path.join(self.pasta, "MEMORY.md"), "a", encoding="utf-8") as f:
            f.write("\nTexto solto do índice\n")
        antes = {n: le(self.pasta, n) for n in os.listdir(self.pasta) if n.endswith(".md")}
        saidas = []
        self.assertEqual(im.cmd_migrar(self.pasta, saida=saidas.append), 3)
        self.assertTrue(any("prosa" in s for s in saidas) and any("orfa.md" in s for s in saidas))
        self.assertEqual(antes, {n: le(self.pasta, n) for n in os.listdir(self.pasta) if n.endswith(".md")})
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "_arquivo")))

    def test_titulo_de_secao_nao_e_prosa(self):
        memoria(self.pasta, "a.md")
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8") as f:
            f.write("# Memory Index\n\n- [Alfa](a.md) — g\n")
        self.assertEqual(im.cmd_migrar(self.pasta, seco=True, saida=mudo), 0)

    def test_seco_nao_grava(self):
        self.indice_antigo()
        antes = le(self.pasta, "a.md")
        self.assertEqual(im.cmd_migrar(self.pasta, seco=True, saida=mudo), 0)
        self.assertEqual(antes, le(self.pasta, "a.md"))
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "_arquivo")))


class Geracao(Base):
    def test_sem_frontmatter_vira_pendente_e_nao_e_reescrito(self):
        with open(os.path.join(self.pasta, "solta.md"), "w", encoding="utf-8", newline="") as f:
            f.write("Primeira linha solta\noutra\n")
        memoria(self.pasta, "a.md", tipo="user", titulo="T", gancho="G")
        arquivos, _, pend = im.gerar_textos(self.pasta)
        self.assertEqual([p["arquivo"] for p in pend], ["solta.md"])
        self.assertIn("PENDENTE", arquivos["MEMORY.md"])
        self.assertIn("Primeira linha solta", arquivos["MEMORY.md"])
        self.assertEqual(le(self.pasta, "solta.md"), "Primeira linha solta\noutra\n")

    def test_frontmatter_antigo_e_fallback(self):
        memoria(self.pasta, "c.md", antigo=True, tipo="reference")
        (e,) = [m for m in im.ler_pasta(self.pasta)]
        self.assertEqual((e["tipo"], e["titulo"], e["gancho"]), ("reference", "c", "desc de c"))

    def test_subindice_acima_de_55(self):
        for i in range(40):
            memoria(self.pasta, "p%02d.md" % i, tipo="project", titulo="P%d" % i, gancho="g")
        for i in range(30):
            memoria(self.pasta, "f%02d.md" % i, tipo="feedback", titulo="F%d" % i, gancho="g")
        arquivos, _, _ = im.gerar_textos(self.pasta)
        self.assertLessEqual(len(arquivos["MEMORY.md"].splitlines()), 55)
        self.assertIn("indice-project.md", arquivos)
        self.assertEqual(len(arquivos["indice-project.md"].splitlines()), 42)
        self.assertIn("(indice-project.md)", arquivos["MEMORY.md"])
        # cada memoria continua alcancavel em duas leituras
        todas = set()
        for t in arquivos.values():
            todas |= {a for a, _, _ in im.ler_indice(t)[0]}
        self.assertTrue({"p00.md", "f29.md"} <= todas)

    def test_avisos(self):
        memoria(self.pasta, "a.md", titulo="T", gancho="x" * 201, corpo="l\n" * 70)
        _, avisos, _ = im.gerar_textos(self.pasta)
        self.assertEqual(len(avisos), 2)

    def test_gerar_recusa_indice_sem_marca_e_checar_ignora(self):
        self.indice_antigo()
        self.assertEqual(im.cmd_gerar(self.pasta, saida=mudo), 2)
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 0)

    def test_checar_acusa_divergencia(self):
        memoria(self.pasta, "a.md", titulo="T", gancho="G")
        self.assertEqual(im.cmd_gerar(self.pasta, saida=mudo), 0)
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 0)
        memoria(self.pasta, "b.md", titulo="T2", gancho="G2")
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 1)

    def test_gravacao_guarda_copia_do_indice(self):
        memoria(self.pasta, "a.md", titulo="T", gancho="G")
        im.cmd_gerar(self.pasta, saida=mudo)
        memoria(self.pasta, "b.md", titulo="T2", gancho="G2")
        im.cmd_gerar(self.pasta, saida=mudo)
        dest = os.path.join(self.pasta, "_arquivo", im.datetime.date.today().isoformat())
        self.assertIn("(a.md)", le(dest, "MEMORY.md"))
        self.assertNotIn("(b.md)", le(dest, "MEMORY.md"))


class Hook(Base):
    def gerado(self):
        memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
        im.cmd_gerar(self.pasta, saida=mudo)

    def test_caminho_fora_da_pasta_de_memoria(self):
        self.assertIsNone(im.processa_hook({"tool_input": {"file_path": os.path.join(self.raiz, "x.md")}}))

    def test_pasta_sem_marca_nao_e_tocada(self):
        self.indice_antigo()
        antes = le(self.pasta, "MEMORY.md")
        self.assertIsNone(self.hook("a.md"))
        self.assertEqual(antes, le(self.pasta, "MEMORY.md"))

    def test_memoria_nova_regenera_e_lembra_durabilidade(self):
        self.gerado()
        memoria(self.pasta, "n.md", titulo="Nova", gancho="gn")
        r = self.hook("n.md")
        self.assertIn("durabilidade", r["hookSpecificOutput"]["additionalContext"])
        self.assertIn("(n.md)", le(self.pasta, "MEMORY.md"))
        self.assertIsNone(self.hook("a.md"))  # edicao de memoria conhecida: sem lembrete

    def test_absorve_remendo_a_mao(self):
        self.gerado()
        memoria(self.pasta, "n.md")  # sem titulo/gancho no frontmatter
        with open(os.path.join(self.pasta, "MEMORY.md"), "a", encoding="utf-8") as f:
            f.write("- [Titulo à mão](n.md) — gancho à mão\n")
        r = self.hook("MEMORY.md")
        self.assertIn("n.md", r["hookSpecificOutput"]["additionalContext"])
        info = im.ler_memoria(os.path.join(self.pasta, "n.md"))
        self.assertEqual((info["titulo"], info["gancho"]), ("Titulo à mão", "gancho à mão"))
        self.assertIn("(n.md)", le(self.pasta, "MEMORY.md"))
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 0)

    def test_prosa_da_block_sem_sobrescrever(self):
        self.gerado()
        with open(os.path.join(self.pasta, "MEMORY.md"), "a", encoding="utf-8") as f:
            f.write("Lembrete solto que não é entrada\n")
        antes = le(self.pasta, "MEMORY.md")
        r = self.hook("MEMORY.md")
        self.assertEqual(r["decision"], "block")
        self.assertIn("Lembrete solto", r["reason"])
        self.assertEqual(antes, le(self.pasta, "MEMORY.md"))

    def test_hook_pelo_processo(self):
        self.gerado()
        memoria(self.pasta, "n.md", titulo="Nova", gancho="gn")
        p = {"tool_input": {"file_path": os.path.join(self.pasta, "n.md")}}
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(p), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0)
        self.assertIn("durabilidade", r.stdout)
        r = subprocess.run([sys.executable, HOOK], input="lixo", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
