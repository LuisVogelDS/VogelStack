#!/usr/bin/env python3
"""Prova o verificador de texto e o fotografador de telas do deck, um caso por achado das revisões (1 a 10, e a segunda rodada).

Os decks de teste são gerados em uma pasta temporária; os dois exemplos versionados (`exemplos/passa` e
`exemplos/reprova`) precisam manter o resultado. O fotografador pede playwright com chromium: sem ele, os casos dele
saem como pulados (e a bateria acusa, para não passar em silêncio por engano).

Uso:
    python skills/deck-numeros-html/scripts/test_deck.py      # sai com 1 se algum caso falhar
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SKILL = AQUI.parent
RAIZ = SKILL.parent.parent
VERIFICAR = AQUI / "verificar_texto.py"
FOTOGRAFAR = AQUI / "fotografar_telas.py"
COPIA = RAIZ / "conteudo" / "skills" / "video-produto-html" / "scripts" / "verificar_texto.py"

TRACO = chr(0x2014)
MEIA = chr(0x2013)

falhas: list[str] = []
pulados: list[str] = []
tmp = Path(tempfile.mkdtemp(prefix="test-deck-"))


def confere(nome: str, ok: bool, detalhe: str = ""):
    print(("ok   " if ok else "FALHA") + " " + nome)
    if not ok:
        falhas.append(nome + (": " + detalhe if detalhe else ""))


def roda(args: list) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, encoding="utf-8")


_n = [0]


def verifica(corpo: str, dados=None, *extra, completo: bool = False):
    """Roda o verificador num deck feito de `corpo` (ou, com completo=True, no HTML inteiro)."""
    _n[0] += 1
    html = tmp / f"deck{_n[0]}.html"
    html.write_text(corpo if completo else f"<!doctype html><html><body>{corpo}</body></html>", encoding="utf-8")
    args = [VERIFICAR, html, *extra]
    if dados is not None:
        js = tmp / f"dados{_n[0]}.json"
        js.write_text(json.dumps(dados), encoding="utf-8")
        args += ["--dados", js]
    return roda(args)


def slide(*itens: str) -> str:
    return '<section class="s on"><h1>Titulo do slide</h1>' + "".join(itens) + "</section>"


def passa(nome, corpo, dados=None, *extra):
    r = verifica(corpo, dados, *extra)
    confere(nome, r.returncode == 0, r.stderr.strip())
    return r


def reprova(nome, corpo, dados=None, *extra, contem=""):
    r = verifica(corpo, dados, *extra)
    confere(nome, r.returncode == 1 and contem in r.stderr, f"rc={r.returncode} {r.stderr.strip()}")
    return r


# ---------- exemplos versionados ----------
ex = SKILL / "exemplos"
r = roda([VERIFICAR, ex / "passa" / "deck.html", "--dados", ex / "passa" / "dados.json"])
confere("exemplo passa continua passando", r.returncode == 0, r.stderr)
r = roda([VERIFICAR, ex / "reprova" / "deck.html", "--dados", ex / "passa" / "dados.json"])
confere("exemplo reprova continua reprovando", r.returncode == 1 and "REPROVADO" in r.stderr, r.stderr)
for motivo in ("travessão", "abertura encenada", "pergunta retórica", "número sem fonte"):
    confere(f"exemplo reprova acusa {motivo}", motivo in r.stderr)

# ---------- achado 2: texto dentro de svg ----------
reprova("2. svg text com travessão e número sem fonte",
        f"<svg><text>Perdemos 5.678 pedidos {TRACO} ou 91%</text></svg>", {"x": 1},
        contem="travessão")
r = verifica(f"<svg><text>Perdemos 5.678 pedidos {TRACO} ou 91%</text></svg>", {"x": 1})
confere("2. svg text com número sem fonte", "5.678" in r.stderr and "91%" in r.stderr, r.stderr)
r = verifica(f"<svg><text><tspan>Um {TRACO} dois</tspan></text></svg>")
confere("2. svg tspan com travessão", r.returncode == 1 and "travessão" in r.stderr, r.stderr)
passa("2. svg style, script e title seguem de fora",
      "<svg><style>.a{content:'1234 5678'}</style><title>Gráfico 999</title><text>Dois pedidos</text></svg>")

# ---------- achado 3: a cópia do plugin de conteúdo ----------
confere("3. a cópia do plugin de conteúdo é idêntica ao verificador do deck",
        COPIA.is_file() and COPIA.read_bytes().replace(b"\r\n", b"\n") == VERIFICAR.read_bytes().replace(b"\r\n", b"\n"))
skill_video = (RAIZ / "conteudo" / "skills" / "video-produto-html" / "SKILL.md").read_text(encoding="utf-8")
confere("3. a skill de vídeo chama a cópia do próprio plugin",
        "${CLAUDE_SKILL_DIR}/scripts/verificar_texto.py" in skill_video and "../../../skills/" not in skill_video)
confere("3. a voz que a skill de vídeo chama existe no plugin de conteúdo",
        (RAIZ / "conteudo" / "ferramentas" / "voz" / "voz.py").is_file())

# ---------- achado 4: falsos positivos ----------
passa("4. data, hora, telefone e versão não pedem fonte",
      slide("<p>Medido em 31/03/2026, 2026-03-31, 01/2026 e 31.03.2026, às 14:30 e 14h30.</p>",
            "<p>Ligue 0800 123 4567 ou (11) 91234-5678, versão 2.0.1 e v3.4.</p>"))
passa("4. string de CSS no script não é texto",
      slide() + '<script>el.style.boxShadow = "0 0 20px rgba(245,158,11,.5)"; el.style.transition = "all .3s ease-in-out";'
                'el.style.transform = "translateX(-50%) scale(1.25)";</script>')
reprova("4. número real ao lado de data ainda reprova", slide("<p>Em 31/03/2026 foram 4.512 pedidos.</p>"), {"x": 1},
        contem="4.512")
r = verifica(slide("<p>Foram trinta pedidos e dois mil clientes.</p>"))
confere("4. número por extenso avisa sem reprovar",
        r.returncode == 0 and "AVISO" in r.stderr and "trinta" in r.stderr, r.stderr)

# ---------- achado 5: falsos negativos, comparação pelo valor ----------
d = {"taxa": 12.5, "pedidos": 1240, "fracao": 0.38, "pct": 62}
reprova("5. 1,2 mil não casa com 12,5", slide("<p>Foram 1,2 mil.</p>"), {"taxa": 12.5}, contem="1,2 mil")
reprova("5. 125 não casa com 12,5", slide("<p>Foram 125 pedidos.</p>"), {"taxa": 12.5}, contem="125")
passa("5. 12,5 casa com 12.5", slide("<p>A taxa é 12,5.</p>"), {"taxa": 12.5})
passa("5. 1.240 é mil duzentos e quarenta", slide("<p>Foram 1.240 pedidos.</p>"), d)
passa("5. 1,2 mil é 1.240 arredondado", slide("<p>Foram 1,2 mil pedidos.</p>"), d)
reprova("5. 1,24 não é 1.240 (vírgula é decimal)", slide("<p>Foram 1,24 pedidos.</p>"), d, contem="1,24")
passa("5. 38% casa com a fração 0,38", slide("<p>São 38% dos pedidos.</p>"), d)
passa("5. 0,62 casa com o percentual 62", slide("<p>A razão é 0,62.</p>"), d)
reprova("5. 38 sem percentual não casa com 3800", slide("<p>Foram 38 pedidos.</p>"), {"x": 3800}, contem="38")

# ---------- achado 6: escape de JavaScript ----------
reprova("6. travessão por escape de script", slide() + '<script>const T = "Perdemos pedidos \\u2014 e clientes";</script>',
        contem="travessão")
reprova("6. travessão por escape hexadecimal e chave",
        slide() + '<script>const T = "Perdemos pedidos \\u{2014} e clientes";</script>', contem="travessão")

# ---------- achado 7: travessão alinhado ao repo ----------
reprova("7. traço longo reprova", slide(f"<p>Um aposto{TRACO}colado.</p>"), contem="travessão")
reprova("7. meia-risca entre espaços reprova", slide(f"<p>Um aposto {MEIA} aqui.</p>"), contem="travessão")
reprova("7. hífen duplo entre espaços reprova", slide("<p>Um aposto -- aqui.</p>"), contem="travessão")
passa("7. meia-risca colada de intervalo passa", slide(f"<p>De 5{MEIA}7 pedidos em 2024{MEIA}2026.</p>"))

# ---------- achado 8: abertura encenada ----------
reprova("8. nav antes do h1 não esconde a pergunta",
        '<nav><span>Marca</span></nav><section class="s on"><h1>Quanto custa o atraso?</h1><p>Medimos.</p></section>',
        contem="pergunta retórica")
reprova("8. abertura encenada no primeiro slide depois de um p de cabeçalho",
        '<header><p>Marca</p></header><section class="s on"><h1>Imagine uma fila parada</h1></section>',
        contem="abertura encenada")
passa("8. Pense em 3 coisas no meio do deck passa",
      slide("<p>Medimos o atraso.</p>") + '<section class="s"><h2>Depois</h2><p>Pense em 3 coisas que mudam.</p></section>')
passa("8. Imaginário não é Imagine (limite de palavra)",
      '<section class="s on"><h1>Imaginário coletivo e pedidos</h1><p>Medimos.</p></section>')

# ---------- segunda rodada, 1: string de script com número inventado (dados sem 777) ----------
def js(codigo: str) -> str:
    return slide() + f"<script>{codigo}</script>"


SEM777 = {"x": 1}
for nome, codigo in [
    ("'777 pedidos'", "const a = '777 pedidos';"),
    ("'R$ 777'", "const a = 'R$ 777';"),
    ("template com ${mes}", "const a = `Foram 777 pedidos em ${mes}`;"),
    ("innerHTML com <b>", "el.innerHTML = '<b>777</b> pedidos novos no mes';"),
    ("innerHTML com <span>", "el.innerHTML = '<span>Foram 777 pedidos</span>';"),
    ("#777 não é cor", "const a = 'Pedidos #777 novos ontem';"),
    ("300ms não descarta a string", "const a = 'Queda de 777 pedidos em 300ms';"),
    ("rgba na mesma string", "const a = 'Queda de 777 pedidos com rgba(1,2,3,.5)';"),
]:
    reprova(f"R2.1 script reprova {nome}", js(codigo), SEM777, contem="777")
passa("R2.1 '1px solid #333' e cor sozinha seguem sendo estilo",
      js("a.style.border = '1px solid #333'; b.style.color = '#777'; c.style.color = '#1a2b3c'; "
         "d.style.transition = 'all 0.3s ease'; e.style.width = '100%'; f.setAttribute('viewBox', '0 0 1280 720');"),
      SEM777)
passa("R2.1 o número que tem fonte passa no mesmo molde", js("el.innerHTML = '<b>777</b> pedidos novos no mes';"), {"x": 777})

# ---------- segunda rodada, 2: travessão em string curta de script ----------
for nome, codigo in [
    ("placeholder do textContent", f"el.textContent = n ? n : '{TRACO}';"),
    ("string com número curta", f"const a = 'Meta {TRACO} 3';"),
    ("travessão sozinho", f"const a = '{TRACO}';"),
    ("escape sozinho", "const a = '\\u2014';"),
    ("escape no meio", "const a = 'Receita \\u2014 hoje';"),
    ("entidade em innerHTML", "el.innerHTML = 'Receita &mdash; hoje';"),
    ("meia-risca entre espaços", f"const a = 'Receita {MEIA} hoje';"),
]:
    reprova(f"R2.2 travessão em script: {nome}", js(codigo), contem="travessão")
reprova("R2.2 travessão em content de CSS",
        "<style>.a::after{content:'\\2014'}</style>" + slide(), contem="travessão")
passa("R2.2 comentário de script não é texto do cliente", js(f"// aposto {TRACO} interno\nconst a = 1;"))

# ---------- segunda rodada, 3: telefone não mascara faixa ----------
reprova("R2.3 1500-2000 clientes é faixa", slide("<p>Entre 1500-2000 clientes.</p>"), SEM777, contem="1500")
reprova("R2.3 de 5000-6000 pedidos é faixa", slide("<p>Foram de 5000-6000 pedidos.</p>"), SEM777, contem="5000")
passa("R2.3 telefone com DDD, prefixo 9, +55 ou contexto segue isento",
      slide("<p>Ligue (11) 91234-5678, 91234-5678, +55 11 91234-5678, 11 3456-7890 ou tel: 3456-7890.</p>"))

# ---------- segunda rodada, 4: data só quando é data ----------
for texto in ("12/10 pedidos", "20/10 clientes", "17/03 pedidos", "12:30 pedidos", "30/1500 pedidos", "10.5-12 pedidos"):
    reprova(f"R2.4 razão ou faixa não é data: {texto}", slide(f"<p>Foram {texto} no mês.</p>"), SEM777, contem="sem fonte")
passa("R2.4 data e hora válidas com fim de frase ou conector passam",
      slide("<p>Medido em 17/03, às 14:30 de ontem, de 12/10 a 20/10 e em 01/2026.</p>"))
passa("R2.4 data completa não depende do que vem depois", slide("<p>Em 12/10/2026 pedidos subiram.</p>"))
reprova("R2.4 data inválida não é data", slide("<p>Medido em 45/13 e 99/2026.</p>"), SEM777, contem="45")

# ---------- segunda rodada, 5: tolerância ----------
reprova("R2.5 fração na tela só de fonte inteira de 0 a 100", slide("<p>A razão é 0,38.</p>"), {"x": 38.4}, contem="0,38")
passa("R2.5 percentual na tela vem da fração da fonte", slide("<p>São 38% dos pedidos.</p>"), {"x": 0.384})
reprova("R2.5 número dentro de string do JSON não é fonte", slide("<p>Foram 31 pedidos.</p>"),
        {"medido_em": "2026-03-31", "obs": "de 12 a 45"}, contem="31")
reprova("R2.5 número dentro de texto do JSON não é fonte", slide("<p>Foram 45 pedidos.</p>"),
        {"obs": "de 12 a 45"}, contem="45")
passa("R2.5 string que é só número é fonte", slide("<p>Foram 1.240 pedidos.</p>"), {"x": "1.240"})
reprova("R2.5 1 mil não aceita 500 a 1499 sem marca", slide("<p>Foram 1 mil pedidos.</p>"), {"x": 1240}, contem="1 mil")
reprova("R2.5 1 mil não aceita 1499", slide("<p>Foram 1 mil pedidos.</p>"), {"x": 1499}, contem="1 mil")
passa("R2.5 cerca de 1 mil marca o arredondamento", slide("<p>Foram cerca de 1 mil pedidos.</p>"), {"x": 1240})
passa("R2.5 2 milhões exatos não precisam de marca", slide("<p>Foram 2 milhões de pedidos.</p>"), {"x": 2000000})
reprova("R2.5 1,3 mil não vem de 1.240", slide("<p>Foram 1,3 mil pedidos.</p>"), {"x": 1240}, contem="1,3 mil")

# ---------- segunda rodada, 6: atributos e textos fora da leitura ----------
reprova("R2.6 placeholder", slide('<input placeholder="Buscar 777 pedidos">'), SEM777, contem="777")
reprova("R2.6 data-* com texto", slide('<div data-nota="Foram 777 pedidos novos"></div>'), SEM777, contem="777")
r = verifica('<!doctype html><html><head><meta name="description" content="Foram 777 pedidos novos"></head>'
             "<body><p>Dois pedidos.</p></body></html>", SEM777, completo=True)
confere("R2.6 meta content", r.returncode == 1 and "777" in r.stderr, r.stderr)
r = verifica('<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">'
             "</head><body><p>Dois pedidos.</p></body></html>", SEM777, completo=True)
confere("R2.6 meta viewport não é texto", r.returncode == 0, r.stderr)
reprova("R2.6 content de CSS com texto", "<style>.a::after{content:'Foram 777 pedidos'}</style>" + slide(), SEM777,
        contem="777")
reprova("R2.6 noscript", slide("<noscript><p>Foram 777 pedidos novos.</p></noscript>"), SEM777, contem="777")

# ---------- segunda rodada: as duas decisões ----------
for forma in ("Imaginemos", "Imaginamos"):
    reprova(f"R2.d {forma} é abertura encenada",
            f'<section class="s on"><h1>{forma} uma fila parada</h1><p>Medimos.</p></section>', contem="abertura encenada")
passa("R2.d Imaginemos fora da abertura passa",
      slide("<p>Medimos.</p>") + '<section class="s"><h2>Depois</h2><p>Imaginemos o caso inverso.</p></section>')
reprova("R2.d 8% pede fonte", slide("<p>Subiu 8% no mês.</p>"), SEM777, contem="8%")
reprova("R2.d R$ 5 pede fonte", slide("<p>Custa R$ 5 por pedido.</p>"), SEM777, contem="5")
reprova("R2.d 5 reais pede fonte", slide("<p>Custa 5 reais por pedido.</p>"), SEM777, contem="5")
reprova("R2.d 3 mil pede fonte", slide("<p>Foram 3 mil pedidos.</p>"), SEM777, contem="3 mil")
passa("R2.d 3 fases não pede fonte", slide("<p>O processo tem 3 fases.</p>"), SEM777)
passa("R2.d 8% com fonte passa", slide("<p>Subiu 8% no mês.</p>"), {"x": 8})

# ---------- achado 10: uma fonte só das cores ----------
sys.path.insert(0, str(AQUI))
import tema_css  # noqa: E402

tema = json.loads((SKILL / "tema-papeis.json").read_text(encoding="utf-8"))
confere("10. tema-papeis.json guarda os hexadecimais só em papeis", "papeis" in tema and "css" not in tema)
gerado = tema_css.css_de(tema["papeis"])
confere("10. o CSS é gerado dos papéis", all(f"--papel-{n}:{c}" in gerado for n, c in tema["papeis"].items()), gerado)

# ---------- fotografador (achados 1 e 9) ----------
try:
    from playwright.sync_api import sync_playwright  # noqa: F401

    com_playwright = True
except ImportError:
    com_playwright = False

NAVEGACAO = """
const S = [...document.querySelectorAll('.s')]; let i = 0, f = 0;
document.addEventListener('keydown', e => {
  if (e.key !== 'ArrowRight') return;
  if (i === 0 && f < 2) { document.getElementById('caixa').className = 'f' + (++f); return; }
  if (i < S.length - 1) { S[i].classList.remove('on'); S[++i].classList.add('on'); %s }
});
"""
ESTILO = ("<style>.s{display:none}.s.on{display:block}#caixa{width:200px;height:100px;background:#ccc}"
          ".f1{background:#c00}.f2{background:#00c}</style>")


def deck_foto(nome: str, corpo: str, script: str) -> Path:
    arq = tmp / f"{nome}.html"
    arq.write_text(f"<!doctype html><html><head><meta charset=utf-8>{ESTILO}</head><body>{corpo}"
                   f"<script>{script}</script></body></html>", encoding="utf-8")
    return arq


def fotografa(arq: Path, *extra) -> tuple:
    saida = tmp / ("prints-" + arq.stem)
    r = roda([FOTOGRAFAR, arq, "--saida", saida, *extra])
    return r, saida


if not com_playwright:
    pulados.append("fotografador (playwright ausente)")
else:
    # achado 1: duas fases só de classe no slide 1; o slide 2 dispara um erro de JS
    arq = deck_foto("duas-fases",
                    '<section class="s on" data-slide="1"><h1>Um</h1><div id="caixa"></div></section>'
                    '<section class="s" data-slide="2"><h1>Dois</h1></section>',
                    NAVEGACAO % "throw new Error('estouro do slide dois');")
    r, saida = fotografa(arq)
    confere("1. o fotografador chega ao slide 2 depois de fases só de classe", "2 telas" in r.stdout, r.stdout + r.stderr)
    confere("1. o erro de JS do slide 2 aparece e reprova",
            r.returncode == 1 and "estouro do slide dois" in r.stderr, f"rc={r.returncode} {r.stderr}")
    confere("1. cada slide tem a sua foto", (saida / "tela-01.png").is_file() and (saida / "tela-02.png").is_file())

    arq = deck_foto("sem-erro",
                    '<section class="s on" data-slide="1"><h1>Um</h1><div id="caixa"></div></section>'
                    '<section class="s" data-slide="2"><h1>Dois</h1></section>', NAVEGACAO % "")
    r, saida = fotografa(arq)
    confere("1. deck sem erro sai com 0 e fotografa os dois slides", r.returncode == 0 and "2 telas" in r.stdout,
            r.stdout + r.stderr)

    arq = deck_foto("laco", '<section class="s on" data-slide="1"><h1>Um</h1><p id="n">0</p></section>',
                    "let k = 0; document.addEventListener('keydown', () => { document.getElementById('n').textContent = ++k; });")
    r, _ = fotografa(arq, "--setas", "5")
    confere("1. o teto de setas reprova um deck que nunca para", r.returncode == 1 and "teto de setas" in r.stderr,
            r.stdout + r.stderr)

    # achado 9: estado final de um contador em JS, console.error e requisição que falha
    arq = deck_foto("contador", '<section class="s on"><h1>Contador</h1><p id="c">0</p></section>',
                    "let v = 0; const t = setInterval(() => { v += 10; document.getElementById('c').textContent = v;"
                    " if (v >= 1000) clearInterval(t); }, 10);")
    r, saida = fotografa(arq, "--texto")
    texto = (saida / "tela-01.txt").read_text(encoding="utf-8") if (saida / "tela-01.txt").is_file() else ""
    confere("9. a foto espera o contador de JS chegar ao fim", "1000" in texto and r.returncode == 0, f"{texto!r} {r.stderr}")

    arq = deck_foto("console", '<section class="s on"><h1>Console</h1></section>', "console.error('falha registrada');")
    r, _ = fotografa(arq)
    confere("9. console.error reprova", r.returncode == 1 and "falha registrada" in r.stderr, r.stderr)

    arq = deck_foto("imagem", '<section class="s on"><h1>Imagem</h1><img src="nao-existe.png"></section>', "")
    r, _ = fotografa(arq)
    confere("9. requisição que falha reprova", r.returncode == 1 and "nao-existe.png" in r.stderr, r.stderr)

    # segunda rodada, 7: animação sem fim encerra cedo e reprova
    arq = deck_foto("sem-fim", '<section class="s on"><h1>Relogio</h1><p id="c">0</p></section>',
                    "setInterval(() => { document.getElementById('c').textContent = performance.now(); }, 15);")
    t0 = time.monotonic()
    r, _ = fotografa(arq, "--espera", "600", "--quieto", "200")
    gasto = time.monotonic() - t0
    confere("R2.7 animação sem fim reprova com a causa", r.returncode == 1 and "animação que não para" in r.stderr,
            r.stdout + r.stderr)
    confere("R2.7 e encerra em poucas setas, sem gastar o teto de 300", "(2 setas)" in r.stdout and gasto < 60,
            f"{gasto:.0f}s {r.stdout}")
    r, _ = fotografa(arq, "--espera", "600", "--quieto", "200", "--esgotadas", "5")
    confere("R2.7 --esgotadas muda o limite", r.returncode == 1 and "(4 setas)" in r.stdout, r.stdout + r.stderr)

    # segunda rodada, 8: ruído de terceiro com --ignorar-url
    corpo = '<section class="s on"><h1>Terceiro</h1><img src="https://127.0.0.1:9/pixel-de-terceiro.gif"></section>'
    arq = deck_foto("terceiro", corpo, "")
    r, _ = fotografa(arq)
    confere("R2.8 sem --ignorar-url o ruído de terceiro reprova", r.returncode == 1 and "pixel-de-terceiro" in r.stderr,
            r.stderr)
    r, _ = fotografa(arq, "--ignorar-url", r"127\.0\.0\.1:9")
    confere("R2.8 --ignorar-url libera a requisição e o console.error dela", r.returncode == 0, r.stderr)
    arq = deck_foto("terceiro-outro", corpo + '<img src="nao-existe.png">', "")
    r, _ = fotografa(arq, "--ignorar-url", r"127\.0\.0\.1:9")
    confere("R2.8 o que não casa com --ignorar-url continua reprovando",
            r.returncode == 1 and "nao-existe.png" in r.stderr and "pixel-de-terceiro" not in r.stderr, r.stderr)

    arq = deck_foto("outro-seletor", '<section class="s on"><h1>Um</h1></section>', "")
    r, _ = fotografa(arq, "--ativo", ".nao-existe")
    confere("11. seletor sem elemento avisa", "--ativo" in r.stderr and "aviso" in r.stderr, r.stderr)

print()
if pulados:
    print("pulados: " + "; ".join(pulados))
if falhas:
    print(f"{len(falhas)} falha(s):")
    for f in falhas:
        print("  - " + f)
    sys.exit(1)
if pulados:
    sys.exit(1)
print("tudo certo")
