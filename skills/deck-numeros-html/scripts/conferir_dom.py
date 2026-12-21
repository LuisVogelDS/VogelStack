"""Conferência de número no DOM do deck, no estado em que a tela está (o fotografar_telas.py a chama em cada tela e fase).

A verdade é o que o navegador mostra, e não o fonte. Em cada estado, o script lê:
  - todo nó de texto visível (inclusive o de SVG) e o conteúdo gerado por CSS legível (::before e ::after, com
    attr() resolvido), juntos por bloco, para que a unidade em elemento vizinho conte (<span>8</span><span>%</span>);
  - o document.title, o <title> e o <desc> de SVG;
  - os atributos que viram texto (title, aria-label, aria-valuetext, alt, placeholder, value), os data-* (onde o
    contador guarda o alvo; data-fonte, data-livre, data-formato, data-casas, data-slide, data-fase e data-tela são
    estrutura) e as variáveis CSS do style em linha (--v:777);
  - o HTML guardado em <template>, <noscript> e <script type="text/...">, e o iframe da mesma origem.

Cada número achado, com a unidade junta, segue a regra:
  - dentro de data-fonte="caminho.no.json": o valor bate com o dados.json naquele caminho, com a tolerância da
    precisão mostrada ("1,2 mil" contra 1240); data-formato="pct" quer dizer valor vezes 100;
  - dentro de data-livre="<motivo>": passa, e o relatório lista o motivo;
  - inteiro de 0 a 10 sem unidade: passa;
  - o resto reprova como "número sem fonte".
Reprovam também: <canvas> sem data-livre="decorativo", contador de CSS (counter()) no conteúdo gerado fora de
data-livre, travessão no texto montado em tempo de execução e a falta do bloco <script id="dados">.
"""
from __future__ import annotations

JS_CONFERIR = r"""
(dados) => {
  const achados = [], livres = [];
  const INLINE = new Set(['inline', 'inline-block', 'inline-flex', 'inline-grid', 'inline-table', 'contents', 'ruby', 'ruby-text']);
  const TAG_INLINE = new Set(['a', 'abbr', 'b', 'bdi', 'bdo', 'cite', 'code', 'data', 'dfn', 'em', 'i', 'kbd', 'mark', 'q', 's',
    'samp', 'small', 'span', 'strong', 'sub', 'sup', 'time', 'u', 'var', 'tspan', 'label', 'font', 'textpath']);
  const SVG = 'http://www.w3.org/2000/svg';
  const ATRS = ['title', 'aria-label', 'aria-valuetext', 'alt', 'placeholder', 'value'];
  const DATA_ESTRUTURA = new Set(['data-fonte', 'data-livre', 'data-formato', 'data-casas', 'data-slide', 'data-fase', 'data-tela']);
  const TRAV = new RegExp('\u2014|(?:^|\\s)\u2013(?:\\s|$)| -- ');
  const NUM = /(?<![\d.,])\d(?:[\d.,]*\d)?/g;
  const ESCALA = /^\s*(mil|milh(?:ão|ões|ao|oes)|bilh(?:ão|ões|ao|oes)|mi|bi|k)(?![\p{L}\d])/iu;
  const PCT = /^\s*(%|por\s+cento(?![\p{L}])|pct(?![\p{L}]))/iu;
  const MOEDA_ANTES = /(?:R\$|US\$|[$€£])\s*$/;
  const MOEDA_DEPOIS = /^\s*(?:reais|real|d[óo]lares?|euros?|centavos?)(?![\p{L}])/iu;
  const FIM_LIMPO = /^(?:$|\s|[,;!?)\]"'»]|\.(?:\s|$))/;

  function resolver(obj, cam) {
    let v = obj;
    for (const p of String(cam).split('.')) {
      if (v === null || typeof v !== 'object' || !(p in v)) return undefined;
      v = v[p];
    }
    return v;
  }
  function lerNumero(bruto) {
    let n = bruto;
    if (n.includes('.') && n.includes(',')) n = n.lastIndexOf(',') > n.lastIndexOf('.') ? n.replace(/\./g, '').replace(',', '.') : n.replace(/,/g, '');
    else if (n.includes(',')) n = (n.split(',').length === 2) ? n.replace(',', '.') : n.replace(/,/g, '');
    else if (n.includes('.')) {
      if (/^\d{1,3}(?:\.\d{3})+$/.test(n)) n = n.replace(/\./g, '');
      else if (n.split('.').length > 2) return null;
    }
    const v = Number(n);
    if (!isFinite(v)) return null;
    return { v, casas: n.includes('.') ? n.split('.')[1].length : 0 };
  }
  function onde(el) {
    if (!el || !el.localName) return '';
    let s = el.localName;
    if (el.id) s += '#' + el.id;
    else if (el.classList && el.classList.length) s += '.' + [...el.classList].slice(0, 2).join('.');
    return s;
  }
  function marca(el) {
    return el && el.closest ? el.closest('[data-fonte],[data-livre]') : null;
  }

  // Confere os números de um texto. elDe(i) diz de que elemento vem o caractere i; fragmento = HTML guardado.
  function conferir(texto, elDe, origem, fragmento) {
    if (TRAV.test(texto)) achados.push({ motivo: 'travessão', numero: '', trecho: texto.trim().slice(0, 80), onde: origem || onde(elDe(0)) });
    for (const m of texto.matchAll(NUM)) {
      const bruto = m[0], ini = m.index, fim = ini + bruto.length;
      const antes = texto.slice(0, ini), depois = texto.slice(fim);
      const el = elDe(ini);
      const mPct = depois.match(PCT), mEsc = mPct ? null : depois.match(ESCALA);
      const moeda = MOEDA_ANTES.test(antes) || MOEDA_DEPOIS.test(depois);
      const fimUnid = mPct ? mPct[0] : mEsc ? mEsc[0] : '';
      const mostrado = ((MOEDA_ANTES.exec(antes) || [''])[0] + bruto + fimUnid).trim();
      const trecho = texto.slice(Math.max(0, ini - 30), fim + 30).replace(/\s+/g, ' ').trim();
      const m2 = marca(el);
      const base = { numero: mostrado, trecho, onde: origem || onde(el) };
      if (m2 && m2.hasAttribute('data-fonte')) {
        if (fragmento) continue;  // HTML guardado: confere quando for posto na tela
        const cam = m2.getAttribute('data-fonte');
        let src = resolver(dados, cam);
        if (typeof src === 'string' && /^\s*-?\d[\d.,]*\s*$/.test(src)) src = (lerNumero(src.trim().replace(/^-/, '')) || {}).v;
        if (typeof src !== 'number') {
          achados.push({ ...base, motivo: `data-fonte="${cam}" não aponta para número no dados.json` });
          continue;
        }
        const lido = lerNumero(bruto);
        const fator = (m2.getAttribute('data-formato') || '').trim() === 'pct' ? 100 : 1;
        let escala = 1;
        if (mEsc) {
          const e = mEsc[1].toLowerCase();
          escala = (e === 'mil' || e === 'k') ? 1e3 : (e.startsWith('milh') || e === 'mi') ? 1e6 : 1e9;
        }
        const alvo = Math.abs(src * fator / escala);
        const tol = 0.5 * Math.pow(10, -(lido ? lido.casas : 0)) + 1e-9;
        if (!lido || Math.abs(lido.v - alvo) > tol)
          achados.push({ ...base, motivo: `não bate com data-fonte="${cam}" (${src}${fator === 100 ? ' x 100' : ''})` });
        continue;
      }
      if (m2) {
        livres.push({ motivo: m2.getAttribute('data-livre') || '(sem motivo)', numero: mostrado, onde: base.onde });
        continue;
      }
      const semUnidade = !mPct && !mEsc && !moeda && FIM_LIMPO.test(depois) && !/\d[\/:\-]$/.test(antes);
      if (/^\d+$/.test(bruto) && Number(bruto) <= 10 && semUnidade) continue;
      achados.push({ ...base, motivo: 'número sem fonte (falta data-fonte ou data-livre)' });
    }
  }

  function estilo(el, pseudo) {
    const w = el.ownerDocument.defaultView;
    return w ? w.getComputedStyle(el, pseudo) : null;
  }
  function lerContent(el, pseudo) {
    const st = estilo(el, pseudo);
    const c = st ? st.content : 'none';
    if (!c || c === 'none' || c === 'normal') return '';
    let out = '';
    const re = /"((?:\\.|[^"\\])*)"|'((?:\\.|[^'\\])*)'|attr\(\s*([\w-]+)[^)]*\)|(counters?\([^)]*\))/g;
    for (const m of c.matchAll(re)) {
      if (m[1] !== undefined || m[2] !== undefined) {
        out += (m[1] ?? m[2]).replace(/\\([0-9a-fA-F]{1,6})\s?/g, (_, h) => String.fromCodePoint(parseInt(h, 16))).replace(/\\(.)/g, '$1');
      } else if (m[3]) out += el.getAttribute(m[3]) || '';
      else if (m[4]) {
        const mk = marca(el);
        if (!(mk && mk.hasAttribute('data-livre')))
          achados.push({ motivo: 'contador de CSS no conteúdo gerado (o valor não se lê; ponha o número no DOM com data-fonte, ou data-livre)', numero: m[4], trecho: c.slice(0, 80), onde: onde(el) + pseudo });
      }
    }
    return out;
  }
  function visivel(no) {
    const el = no.nodeType === 1 ? no : no.parentElement;
    if (!el) return false;
    if (el.closest('title, desc')) return true;  // dica de svg e título: lidos mesmo sem caixa
    if (el.checkVisibility && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    const doc = el.ownerDocument, w = doc.defaultView;
    let r;
    if (no.nodeType === 3) { const rg = doc.createRange(); rg.selectNodeContents(no); r = rg.getBoundingClientRect(); }
    else r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return false;
    return r.right > 0 && r.left < w.innerWidth && r.bottom > 0;
  }
  function ehBloco(el, vivo) {
    if (el.namespaceURI === SVG) return !TAG_INLINE.has(el.localName.toLowerCase());
    if (!vivo) return !TAG_INLINE.has(el.localName);
    const st = estilo(el, null);
    return !(st && INLINE.has(st.display));
  }

  // Junta o texto por bloco, guardando de que elemento veio cada pedaço.
  function blocos(raiz, vivo) {
    const lista = [];
    const novo = () => { const b = { texto: '', segs: [] }; lista.push(b); return b; };
    const add = (b, t, el) => { if (!t) return; b.segs.push([b.texto.length, b.texto.length + t.length, el]); b.texto += t; };
    const fragmentos = [];
    function visita(no, b) {
      for (const f of no.childNodes) {
        if (f.nodeType === 3) {
          if (!vivo || visivel(f)) add(b, f.data.replace(/\s+/g, ' '), f.parentElement);
          else add(b, ' ', f.parentElement);
        } else if (f.nodeType === 1) {
          const tag = f.localName.toLowerCase();
          if (tag === 'style') continue;
          if (tag === 'script') {
            const tipo = (f.getAttribute('type') || '').trim().toLowerCase();
            if (tipo.startsWith('text/') && tipo !== 'text/javascript' && tipo !== 'text/ecmascript') fragmentos.push(f.textContent);
            continue;
          }
          if (tag === 'template') { fragmentos.push(f.innerHTML); continue; }
          if (tag === 'noscript') { fragmentos.push(f.textContent); continue; }
          if (tag === 'iframe') {
            let d = null;
            try { d = f.contentDocument; } catch (e) { d = null; }
            if (d && d.documentElement) for (const x of blocos(d.documentElement, vivo)) lista.push(x);
            continue;
          }
          if (tag === 'br') { add(b, ' ', f); continue; }
          const bl = ehBloco(f, vivo);
          const alvo = bl ? novo() : b;
          if (bl) add(b, ' ', f);
          const ve = !vivo || visivel(f);
          if (vivo && ve) add(alvo, lerContent(f, '::before'), f);
          visita(f, alvo);
          if (vivo && ve) add(alvo, lerContent(f, '::after'), f);
          if (bl) add(b, ' ', f);
        }
      }
    }
    visita(raiz, novo());
    for (const h of fragmentos) {
      const d = new DOMParser().parseFromString('<body>' + h, 'text/html');
      for (const x of blocos(d.body, false)) { x.fragmento = true; lista.push(x); }
      for (const el of d.body.querySelectorAll('*')) atributos(el, true);
    }
    return lista;
  }

  function atributos(el, fragmento) {
    const lidos = [];
    for (const a of ATRS) if (el.hasAttribute(a)) lidos.push([a, el.getAttribute(a)]);
    if ((el.localName === 'input' || el.localName === 'textarea') && typeof el.value === 'string' && el.value !== el.getAttribute('value'))
      lidos.push(['value', el.value]);
    for (const a of el.getAttributeNames()) if (a.startsWith('data-') && !DATA_ESTRUTURA.has(a)) lidos.push([a, el.getAttribute(a)]);
    if (el.style) for (let i = 0; i < el.style.length; i++) {
      const p = el.style[i];
      if (p.startsWith('--')) lidos.push([p, el.style.getPropertyValue(p)]);
    }
    for (const [a, v] of lidos) if (v) conferir(v, () => el, onde(el) + '[' + a + ']', fragmento);
  }

  // O bloco #dados.
  let embutido = null, erroDados = null;
  const bd = document.getElementById('dados');
  if (!bd) erroDados = 'falta o bloco <script id="dados" type="application/json"> com o dados.json';
  else if (bd.localName !== 'script' || (bd.getAttribute('type') || '').trim() !== 'application/json')
    erroDados = 'o #dados precisa ser <script id="dados" type="application/json">';
  else { try { embutido = JSON.parse(bd.textContent); } catch (e) { erroDados = 'o bloco #dados não é JSON válido: ' + e.message; } }

  for (const b of blocos(document.documentElement, true)) {
    const segs = b.segs;
    const elDe = i => { for (const s of segs) if (i >= s[0] && i < s[1]) return s[2]; return null; };
    conferir(b.texto, elDe, '', !!b.fragmento);
  }
  conferir(document.title || '', () => document.querySelector('title'), 'document.title', false);
  const docs = [document];
  for (const f of document.querySelectorAll('iframe')) { try { if (f.contentDocument) docs.push(f.contentDocument); } catch (e) {} }
  for (const d of docs) {
    for (const el of d.querySelectorAll('*')) {
      if (el.localName === 'script' || el.localName === 'style') continue;
      atributos(el, false);
    }
    for (const c of d.querySelectorAll('canvas')) {
      const l = c.closest('[data-livre]');
      if (!(l && /^\s*decorativ/i.test(l.getAttribute('data-livre'))))
        achados.push({ motivo: 'canvas: gráfico de dado vai em SVG ou HTML, com o texto no DOM (canvas só com data-livre="decorativo")', numero: '', trecho: '', onde: onde(c) });
    }
  }
  return { achados, livres, embutido, erroDados };
}
"""


def conferir(pagina, dados) -> dict:
    """Roda a conferência no estado atual da página e devolve {achados, livres, embutido, erroDados}."""
    return pagina.evaluate(JS_CONFERIR, dados)
