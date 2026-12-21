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

    @property
    def raiz_arquivo(self):
        return os.path.join(os.path.dirname(self.pasta), "memory-arquivo")

    def arquivo_hoje(self):
        return os.path.join(self.raiz_arquivo, im.datetime.date.today().isoformat())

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
        dest = self.arquivo_hoje()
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
        self.assertFalse(os.path.exists(self.raiz_arquivo))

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
        self.assertFalse(os.path.exists(self.raiz_arquivo))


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

    def test_particao_nao_sobrescreve_memoria_chamada_indice_tipo(self):
        for i in range(40):
            memoria(self.pasta, "p%02d.md" % i, tipo="project", titulo="P%d" % i, gancho="g")
        for i in range(30):
            memoria(self.pasta, "f%02d.md" % i, tipo="feedback", titulo="F%d" % i, gancho="g")
        memoria(self.pasta, "indice-project.md", tipo="reference", titulo="Minha", gancho="gm")
        antes = le(self.pasta, "indice-project.md")
        saidas = []
        self.assertEqual(im.cmd_gerar(self.pasta, saida=saidas.append), 3)
        self.assertTrue(any("indice-project.md" in l and "recusado" in l for l in saidas), saidas)
        self.assertEqual(le(self.pasta, "indice-project.md"), antes)
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "MEMORY.md")))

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
        dest = self.arquivo_hoje()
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


class Reescrita(Base):
    """Achado 1: toda reescrita guarda o estado anterior; prosa no índice trava a regeneração."""

    def gerado(self):
        memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
        im.cmd_gerar(self.pasta, saida=mudo)

    def test_segunda_reescrita_do_dia_tambem_guarda_copia(self):
        self.gerado()
        memoria(self.pasta, "n.md", titulo="N", gancho="gn")
        self.hook("n.md")
        v2 = le(self.pasta, "MEMORY.md")
        memoria(self.pasta, "m.md", titulo="M", gancho="gm")
        self.hook("m.md")
        dest = self.arquivo_hoje()
        self.assertEqual(le(dest, "MEMORY.md").count("(a.md)"), 1)
        self.assertNotIn("(n.md)", le(dest, "MEMORY.md"))
        self.assertEqual(le(dest, "MEMORY.2.md"), v2)
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "_arquivo")))

    def test_copia_so_quando_difere_da_ultima(self):
        memoria(self.pasta, "a.md")
        dest = im._arquivar(self.pasta, ["a.md"])
        im._arquivar(self.pasta, ["a.md"])
        self.assertEqual(sorted(os.listdir(dest)), ["a.md"])
        memoria(self.pasta, "a.md", corpo="outro\n")
        im._arquivar(self.pasta, ["a.md"])
        self.assertEqual(sorted(os.listdir(dest)), ["a.2.md", "a.md"])

    def test_prosa_nao_some_quando_outra_memoria_e_gravada(self):
        self.gerado()
        with open(os.path.join(self.pasta, "MEMORY.md"), "a", encoding="utf-8") as f:
            f.write("Lembrete solto\n")
        self.assertEqual(self.hook("MEMORY.md")["decision"], "block")
        memoria(self.pasta, "n.md", titulo="N", gancho="gn")
        r = self.hook("n.md")
        self.assertEqual(r["decision"], "block")
        self.assertIn("Lembrete solto", le(self.pasta, "MEMORY.md"))
        self.assertNotIn("(n.md)", le(self.pasta, "MEMORY.md"))
        # tirada a prosa, o índice volta a ser regenerado
        txt = "".join(l for l in le(self.pasta, "MEMORY.md").splitlines(True) if "Lembrete solto" not in l)
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8", newline="") as f:
            f.write(txt)
        self.hook("MEMORY.md")
        self.assertIn("(n.md)", le(self.pasta, "MEMORY.md"))


class Utf8PeloProcesso(Base):
    """Achado 2: o hook não depende de PYTHONUTF8 nem de PYTHONIOENCODING."""

    def roda(self, payload):
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        entrada = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        r = subprocess.run([sys.executable, HOOK], input=entrada, capture_output=True, env=env)
        return r

    def test_caminho_e_texto_com_acento(self):
        self.pasta = os.path.join(self.raiz, ".claude", "projects", "pröjeto-ação", "memory")
        os.makedirs(self.pasta)
        memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
        im.cmd_gerar(self.pasta, saida=mudo)
        memoria(self.pasta, "n.md", titulo="Índice novo", gancho="gancho com ção")
        r = self.roda({"tool_input": {"file_path": os.path.join(self.pasta, "n.md")}})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Índice novo", le(self.pasta, "MEMORY.md"))
        ctx = json.loads(r.stdout.decode("utf-8"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Você poria", ctx)
        # block com seta e acento na prosa
        with open(os.path.join(self.pasta, "MEMORY.md"), "a", encoding="utf-8") as f:
            f.write("seta → aqui, Índice\n")
        r = self.roda({"tool_input": {"file_path": os.path.join(self.pasta, "MEMORY.md")}})
        self.assertEqual(r.returncode, 0, r.stderr)
        saida = json.loads(r.stdout.decode("utf-8"))
        self.assertEqual(saida["decision"], "block")
        self.assertIn("seta → aqui", saida["reason"])


class MetadataComplexo(Base):
    FORMAS = {
        "lista": "metadata:\n  type: project\n  tags:\n    - x\n    - y\n",
        "aninhado": "metadata:\n  type: project\n  origem:\n    fonte: a\n    dia: b\n",
        "inline": "metadata: {type: user}\n",
    }

    def escreve(self, nome, forma):
        txt = "---\nname: %s\ndescription: desc\n%s---\ncorpo\n" % (nome[:-3], self.FORMAS[forma])
        with open(os.path.join(self.pasta, nome), "w", encoding="utf-8", newline="") as f:
            f.write(txt)
        return txt

    def test_campos_detecta_complexo_e_tipo_inline(self):
        for forma in self.FORMAS:
            self.escreve("x.md", forma)
            info = im.ler_memoria(os.path.join(self.pasta, "x.md"))
            self.assertTrue(info["complexo"], forma)
        self.assertEqual(info["tipo"], "user")
        memoria(self.pasta, "y.md", titulo="T", gancho="G")
        self.assertFalse(im.ler_memoria(os.path.join(self.pasta, "y.md"))["complexo"])

    def test_migrar_nao_reescreve_e_lista_pendencia(self):
        for forma in self.FORMAS:
            txt = self.escreve("x.md", forma)
            with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8", newline="") as f:
                f.write("- [Título à mão](x.md) — gancho à mão\n")
            saidas = []
            self.assertEqual(im.cmd_migrar(self.pasta, saida=saidas.append), 3, forma)
            self.assertTrue(any("pendência" in s and "x.md" in s for s in saidas), forma)
            self.assertEqual(le(self.pasta, "x.md"), txt, forma)
            self.assertFalse(os.path.exists(self.raiz_arquivo), forma)

    def test_hook_nao_reescreve_e_avisa(self):
        for forma in self.FORMAS:
            memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
            im.cmd_gerar(self.pasta, saida=mudo)
            txt = self.escreve("x.md", forma)
            self.hook("x.md")
            with open(os.path.join(self.pasta, "MEMORY.md"), "a", encoding="utf-8") as f:
                f.write("- [Título à mão](x.md) — gancho à mão\n")
            r = self.hook("MEMORY.md")
            self.assertEqual(le(self.pasta, "x.md"), txt, forma)
            self.assertIn("x.md", r["hookSpecificOutput"]["additionalContext"], forma)
            self.assertIn("Pendência", r["hookSpecificOutput"]["additionalContext"], forma)


class Mensagens(Base):
    def gerado(self):
        memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
        im.cmd_gerar(self.pasta, saida=mudo)

    def test_block_mostra_formato_e_dica_do_travessao(self):
        self.gerado()
        with open(os.path.join(self.pasta, "MEMORY.md"), "a", encoding="utf-8") as f:
            f.write("- [T](a.md) - gancho com hífen\n")
        r = self.hook("MEMORY.md")
        self.assertIn(im.FORMATO_ENTRADA, r["reason"])
        self.assertIn("travessão", r["reason"])
        self.assertIn("índice não foi regenerado", r["reason"])
        self.assertIn("edição do agente foi gravada", r["reason"])

    def test_avisos_vao_para_o_contexto(self):
        self.gerado()
        memoria(self.pasta, "n.md", titulo="N", gancho="x" * 201, corpo="l\n" * 70)
        ctx = self.hook("n.md")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("gancho com 201", ctx)
        self.assertIn("linhas (limite 60)", ctx)


class NomesDificeis(Base):
    def gerado(self):
        memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
        im.cmd_gerar(self.pasta, saida=mudo)

    def test_nome_com_parenteses_nao_vira_prosa(self):
        self.gerado()
        memoria(self.pasta, "nota (1).md", titulo="Nota", gancho="g1")
        r = self.hook("nota (1).md")
        self.assertNotEqual((r or {}).get("decision"), "block", r)
        self.assertIn("(nota (1).md) — g1", le(self.pasta, "MEMORY.md"))
        entradas, prosa = im.ler_indices(self.pasta)
        self.assertEqual(prosa, [])
        self.assertIn(("nota (1).md", "Nota", "g1"), entradas)
        # depois de apagar o arquivo o índice ainda deixa a pasta escrever
        os.remove(os.path.join(self.pasta, "nota (1).md"))
        self.assertNotEqual((self.hook("MEMORY.md") or {}).get("decision"), "block")
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 0)

    def test_gancho_com_md_e_parenteses_continua_inteiro(self):
        m = im.RE_ENTRADA.match("- [T](a.md) — veja (b.md)")
        self.assertEqual((m.group(2), m.group(3)), ("a.md", "veja (b.md)"))

    def test_memoria_chamada_indice_sem_marca_e_memoria(self):
        self.gerado()
        memoria(self.pasta, "indice-de-precos.md", tipo="reference", titulo="Preços", gancho="gp")
        r = self.hook("indice-de-precos.md")
        self.assertNotEqual((r or {}).get("decision"), "block", r)
        self.assertIn("(indice-de-precos.md) — gp", le(self.pasta, "MEMORY.md"))
        self.assertEqual([m["arquivo"] for m in im.ler_pasta(self.pasta)].count("indice-de-precos.md"), 1)
        self.assertEqual(im.ler_indices(self.pasta)[1], [])
        self.assertNotEqual((self.hook("MEMORY.md") or {}).get("decision"), "block")
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 0)


class PastaDesligada(Base):
    def test_marca_removida_de_pasta_gerada_bloqueia(self):
        memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
        im.cmd_gerar(self.pasta, saida=mudo)
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8", newline="") as f:
            f.write("- [Alfa](a.md) — ga\n")
        for arq in ("MEMORY.md", "a.md"):
            r = self.hook(arq)
            self.assertEqual(r["decision"], "block", arq)
            self.assertIn("marca", r["reason"])
        self.assertEqual(le(self.pasta, "MEMORY.md"), "- [Alfa](a.md) — ga\n")


class Absorcao(Base):
    def gerado(self):
        memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
        im.cmd_gerar(self.pasta, saida=mudo)

    def test_linha_igual_ao_gerado_nao_congela_campos(self):
        self.gerado()
        memoria(self.pasta, "n.md")  # sem titulo/gancho: a linha sai do name/description
        self.hook("n.md")
        antes = le(self.pasta, "n.md")
        self.assertIsNone(self.hook("MEMORY.md"))
        self.assertEqual(antes, le(self.pasta, "n.md"))

    def test_titulo_editado_a_mao_e_revertido_com_aviso(self):
        self.gerado()
        txt = le(self.pasta, "MEMORY.md").replace("[Alfa]", "[Outro]")
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8", newline="") as f:
            f.write(txt)
        r = self.hook("MEMORY.md")
        self.assertIn("Revertido", r["hookSpecificOutput"]["additionalContext"])
        self.assertIn("a.md (titulo)", r["hookSpecificOutput"]["additionalContext"])
        self.assertIn("[Alfa](a.md)", le(self.pasta, "MEMORY.md"))

    def test_linha_apagada_volta_com_aviso(self):
        self.gerado()
        memoria(self.pasta, "b.md", tipo="user", titulo="Beta", gancho="gb")
        self.hook("b.md")
        linhas = [l for l in le(self.pasta, "MEMORY.md").splitlines(True) if "(b.md)" not in l]
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8", newline="") as f:
            f.write("".join(linhas))
        r = self.hook("MEMORY.md")
        ctx = r["hookSpecificOutput"]["additionalContext"]
        self.assertIn("b.md", ctx)
        self.assertIn("apague ou arquive", ctx)
        self.assertIn("(b.md)", le(self.pasta, "MEMORY.md"))

    def test_so_grava_o_campo_que_difere(self):
        self.gerado()
        memoria(self.pasta, "n.md")
        self.hook("n.md")
        txt = le(self.pasta, "MEMORY.md").replace("[n](n.md)", "[Só o título](n.md)")
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8", newline="") as f:
            f.write(txt)
        self.hook("MEMORY.md")
        info = im.ler_memoria(os.path.join(self.pasta, "n.md"))
        self.assertTrue(info["tem_titulo"])
        self.assertFalse(info["tem_gancho"])


class Concorrencia(Base):
    SCRIPT = (
        "import sys, os\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import indice_memoria as im\n"
        "pasta, prefixo, n = sys.argv[2], sys.argv[3], int(sys.argv[4])\n"
        "for i in range(n):\n"
        "    nome = '%s%02d.md' % (prefixo, i)\n"
        "    txt = '---\\nname: %s\\ndescription: d\\nmetadata:\\n  type: project\\n---\\ncorpo\\n' % nome[:-3]\n"
        "    open(os.path.join(pasta, nome), 'wb').write(txt.encode())\n"
        "    im.processa_hook({'tool_input': {'file_path': os.path.join(pasta, nome)}})\n"
    )

    def test_tres_processos_quarenta_memorias(self):
        memoria(self.pasta, "a.md", tipo="user", titulo="Alfa", gancho="ga")
        im.cmd_gerar(self.pasta, saida=mudo)
        procs = [subprocess.Popen([sys.executable, "-c", self.SCRIPT, AQUI, self.pasta, pref, "40"],
                                  stderr=subprocess.PIPE) for pref in ("p", "q", "r")]
        for pr in procs:
            _, err = pr.communicate(timeout=300)
            self.assertEqual(pr.returncode, 0, err.decode("utf-8", "replace"))
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 0)
        listadas = {a for a, _, _ in im.ler_indices(self.pasta)[0]}
        self.assertEqual(len(listadas), 121)
        self.assertFalse([n for n in os.listdir(self.pasta) if n.endswith(".tmp") or n == im.NOME_TRAVA])

    def test_trava_velha_e_timeout(self):
        caminho = os.path.join(self.pasta, im.NOME_TRAVA)
        with open(caminho, "w") as f:
            f.write("999999")
        antigo = os.path.getmtime(caminho) - 3600
        os.utime(caminho, (antigo, antigo))
        with im.trava(self.pasta, timeout=2):
            pass
        self.assertFalse(os.path.exists(caminho))
        with im.trava(self.pasta):
            with self.assertRaises(TimeoutError):
                with im.trava(self.pasta, timeout=0.2):
                    pass


class MigrarIdempotente(Base):
    def test_segunda_rodada_depois_do_subindice(self):
        for i in range(70):
            memoria(self.pasta, "p%02d.md" % i, tipo="project", antigo=True)
        with open(os.path.join(self.pasta, "MEMORY.md"), "w", encoding="utf-8", newline="") as f:
            f.write("".join("- [P%d](p%02d.md) — g%d\n" % (i, i, i) for i in range(70)))
        self.assertEqual(im.cmd_migrar(self.pasta, saida=mudo), 0)
        self.assertTrue(os.path.exists(os.path.join(self.pasta, "indice-project.md")))
        saidas = []
        self.assertEqual(im.cmd_migrar(self.pasta, saida=saidas.append), 0, saidas)
        self.assertEqual(im.cmd_migrar(self.pasta, saida=mudo), 0)
        self.assertEqual(im.cmd_gerar(self.pasta, checar=True, saida=mudo), 0)


if __name__ == "__main__":
    unittest.main()
