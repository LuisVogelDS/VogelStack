"""Conferência de número no DOM do deck, no estado em que a página está (o fotografar_telas.py a chama em cada tela,
fase e interação).

O modelo de ameaça é o erro honesto de quem monta o deck (número digitado à mão, calculado no deck, arredondado de
mais, com o sinal trocado, numa dica escondida, num slide que não se visita, num contador que termina noutro valor,
com a unidade separada pelo layout), e não quem quer enganar o verificador. Em cada estado, o script lê:
  - todo nó de texto do documento, visível ou não (o slide oculto, a dica de hover, o <option> e o <defs> de SVG
    entram), mais o conteúdo gerado por CSS (::before, ::after e ::marker, com attr() resolvido, inclusive o do
    <html>), o list-style-type de texto e a numeração de <ol> que não é a natural (start, value, reversed);
  - o texto em ordem de documento, e não por bloco de layout: o filho de flex ou grid não separa o número da
    unidade (<span>8</span><span>%</span>) e dígitos vizinhos sem espaço viram um número só (<span>7</span><span>7</span>);
    só os elementos de texto próprio (p, h1 a h6, li, td, th, option, text de SVG...) e a troca de data-fonte separam;
  - dígitos fora do ASCII (７７７, ٧٧٧) como dígitos, e os caracteres invisíveis de formatação (U+FEFF, U+200B) fora;
  - o shadow DOM (aberto ou fechado, pelo script injetado antes da página), o iframe e o <object> da mesma origem;
    iframe, <object> ou <embed> ilegível reprova;
  - os atributos que viram texto (title, aria-label, aria-valuetext, alt, placeholder, value, label), os data-* que
    não são configuração (data-delay, data-ordem...) e as variáveis CSS em linha que não são configuração (--i, --delay)
    nem medida (--w:40px);
  - o HTML guardado em <template>, <noscript> e <script type="text/...">.

Cada número achado, com a unidade e o sinal juntos, segue a regra:
  - dentro de data-fonte="caminho.no.json": o valor, com o sinal, bate com o dados.json na precisão mostrada; com
    escala (mil, milhões) o erro também fica abaixo de 5% do valor. data-formato leva palavras separadas por espaço:
    "pct" (valor vezes 100), "abs" (a tela mostra o módulo) e "aprox" (arredondamento grosso declarado: meia unidade
    do último algarismo significativo, ou 5%);
  - com data-livre="<motivo>" no próprio elemento do texto (não alcança os filhos), e o motivo no vocabulário fechado
    (ano, data, hora, periodo, versao, telefone, pagina, codigo, eixo, decorativo): passa, e o relatório lista; o
    elemento envolve só o número (até 30 caracteres de texto próprio) e o número não pode existir no dados.json;
  - inteiro de 0 a 10 sem unidade (também ordinal e multiplicador: 1º, 3x), ano isolado ou depois de "em", "plano",
    "desde"..., e o "N / M" de paginação sozinho no elemento: passam;
  - código de letra e dígito (B2B, 5G, 14h30, COVID-19) não é número;
  - o resto reprova como "número sem fonte".
O valor que não bate com o data-fonte reprova sempre no caminho com ?final=1; no caminho sem ele, só quando o elemento
está visível (o contador de um slide que ainda não entrou mostra 0).

Reprovam também: <canvas> sem data-livre="decorativo" nele, contador de CSS (counter()) no conteúdo gerado fora de
data-livre, data-livre vazio ou fora do vocabulário, travessão no texto montado em tempo de execução, a falta do bloco
<script id="dados"> e o ouvinte de interação fora da navegação: tecla, clique, toque e roda em window, document, html ou
body são a navegação do deck; ouvinte em elemento pede data-livre="interacao" nele (e é exercitado: hover e clique), e
ouvinte global de mouseover, mouseout, input ou change (delegação) reprova.
"""
from __future__ import annotations

# Injetado antes de qualquer script da página: registra os ouvintes e guarda as raízes de shadow DOM.
JS_INIT = r"""
(() => {
  const K = Symbol.for('hn.ouvintes'), S = Symbol.for('hn.sombras');
  if (globalThis[K]) return;
  const reg = new Map(), sombras = new WeakMap();
  Object.defineProperty(globalThis, K, { value: reg });
  Object.defineProperty(globalThis, S, { value: sombras });
  const cap = op => typeof op === 'boolean' ? op : !!(op && op.capture);
  const add = EventTarget.prototype.addEventListener, rem = EventTarget.prototype.removeEventListener;
  EventTarget.prototype.addEventListener = function (tipo, fn, op) {
    if (fn) {
      let a = reg.get(this);
      if (!a) reg.set(this, a = []);
      const c = cap(op);
      if (!a.some(o => o.tipo === tipo && o.fn === fn && o.cap === c)) a.push({ tipo, fn, cap: c });
    }
    return add.call(this, tipo, fn, op);
  };
  EventTarget.prototype.removeEventListener = function (tipo, fn, op) {
    const a = reg.get(this), c = cap(op);
    if (a) { const i = a.findIndex(o => o.tipo === tipo && o.fn === fn && o.cap === c); if (i >= 0) a.splice(i, 1); }
    return rem.call(this, tipo, fn, op);
  };
  const at = Element.prototype.attachShadow;
  Element.prototype.attachShadow = function (o) { const r = at.call(this, o); sombras.set(this, r); return r; };
})();
"""

JS_CONFERIR = r"""
(arg) => {
  const dados = arg.dados, ocultoFonte = !!arg.ocultoFonte;
  const achados = [], livres = [];
  const SOMBRAS = globalThis[Symbol.for('hn.sombras')];
  const ATRS = ['title', 'aria-label', 'aria-valuetext', 'aria-description', 'alt', 'placeholder', 'value', 'label'];
  const DATA_ESTRUTURA = new Set(['data-fonte', 'data-livre', 'data-formato', 'data-casas', 'data-slide', 'data-fase', 'data-tela']);
  const DATA_CONFIG = /^data-(?:delay|atraso|dur|duracao|duration|ordem|order|index|idx|i|n|passo|step|ms|velocidade|speed|x|y|z|w|h|largura|altura|col|linha|row)$/;
  const VAR_CONFIG = /^--(?:i|idx|index|ordem|order|n|k|delay|atraso|d|dur|duracao|duration|stagger|passo|step|x|y|z|rot|ang|angulo|hue|tam|w|h|largura|altura|col|cols|linha|linhas|row|rows|span)$/;
  const VAR_MEDIDA = /^\s*-?\d*\.?\d+(?:px|r?em|vh|vw|vmin|vmax|ms|s|deg|turn|fr|pt|ch)\s*$/i;
  const MOTIVOS = new Set(['ano', 'data', 'hora', 'periodo', 'versao', 'telefone', 'pagina', 'codigo', 'eixo', 'decorativo', 'interacao']);
  const DURO = new Set(['p', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'td', 'th', 'tr', 'caption', 'option', 'optgroup', 'dt', 'dd',
    'hr', 'figcaption', 'blockquote', 'pre', 'legend', 'textarea', 'button', 'select', 'text', 'title', 'desc']);
  const INLINE_TAG = new Set(['a', 'abbr', 'b', 'bdi', 'bdo', 'cite', 'code', 'data', 'dfn', 'em', 'i', 'kbd', 'mark', 'q', 's',
    'samp', 'small', 'span', 'strong', 'sub', 'sup', 'time', 'u', 'var', 'tspan', 'label', 'font', 'textpath', 'wbr', 'img', 'abbr']);
  const TRAV = new RegExp('\u2014|(?:^|\\s)\u2013(?:\\s|$)| -- ', 'g');
  const Z = '\u200b';  // fronteira de elemento de bloco que não é de texto (div): não separa dígito nem unidade
  const NUM = /(?<![\d.,_])\d(?:[\d.,\u200b]*\d)?/gu;
  const ESCALA_LETRA = /^[ \u200b]*([MB])(?![\p{L}\d])/u;  // 9M, 3B
  const ESCALA = /^[ \u200b]*(mil|milh(?:ão|ões|ao|oes)|bilh(?:ão|ões|ao|oes)|mi|bi|k)(?![\p{L}\d])/iu;
  const PCT = /^[ \u200b]*(%|％|por cento(?!\p{L})|pct(?!\p{L}))/iu;
  const MOEDA_ANTES = /(?:R\$|US\$|[$€£])[ \u200b]*$/;
  const MOEDA_DEPOIS = /^[ \u200b]*(?:reais|real|d[óo]lares?|euros?|centavos?)(?!\p{L})/iu;
  const SINAL = /(?<![\p{L}\d.,])([-\u2212+])$/u;
  const FIM_LIMPO = /^(?:$|[ \n\u200b]|[,;:!?)\]"'»]|\.(?:[ \n]|$)|[ºª](?!\p{L})|[xX×](?!\p{L}))/u;
  const FIM_FRASE = /^[ \u200b]*(?:$|\n|[,;:!?)\]"'».])/;
  const MES = 'janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro|jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez';
  const ANO_ANTES = new RegExp('(?:^|[^\\p{L}])(?:em|desde|até|ate|ano|anos|plano|meta|safra|ciclo|exercício|exercicio|temporada|orçamento|orcamento|(?:' + MES + ')\\.?(?: de)?)[ \u200b]*$', 'iu');
  const INTER = ['click', 'dblclick', 'auxclick', 'contextmenu', 'mousedown', 'mouseup', 'mouseover', 'mouseout', 'mouseenter',
    'mouseleave', 'mousemove', 'pointerdown', 'pointerup', 'pointerover', 'pointerout', 'pointerenter', 'pointerleave', 'pointermove',
    'touchstart', 'touchend', 'touchmove', 'keydown', 'keyup', 'keypress', 'input', 'change', 'wheel'];
  const GLOBAL_PROIBIDO = new Set(['mouseover', 'mouseout', 'pointerover', 'pointerout', 'input', 'change']);

  const semAcento = s => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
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
    const casas = n.includes('.') ? n.split('.')[1].length : 0;
    const zeros = casas ? 0 : (n.match(/0*$/)[0].length);
    return { v, casas, zeros: Math.min(zeros, n.length - 1) };
  }
  const numerosJson = [];
  (function junta(o) {
    if (typeof o === 'number') numerosJson.push(o);
    else if (typeof o === 'string' && /^\s*-?\d[\d.,]*\s*$/.test(o)) { const l = lerNumero(o.trim().replace(/^-/, '')); if (l) numerosJson.push(o.trim().startsWith('-') ? -l.v : l.v); }
    else if (o && typeof o === 'object') for (const k in o) junta(o[k]);
  })(dados);
  function onde(el) {
    if (!el || !el.localName) return '';
    let s = el.localName;
    if (el.id) s += '#' + el.id;
    else if (el.classList && el.classList.length) s += '.' + [...el.classList].slice(0, 2).join('.');
    return s;
  }
  function motivoLivre(el) {
    return el && el.hasAttribute && el.hasAttribute('data-livre') ? semAcento(el.getAttribute('data-livre')) : null;
  }
  // data-livre só isenta o texto e os atributos do próprio elemento, e só com motivo do vocabulário (fora interacao).
  function livreDe(el) {
    const m = motivoLivre(el);
    return (m && MOTIVOS.has(m) && m !== 'interacao') ? el : null;
  }
  function fonteDe(el) {
    return el && el.closest ? el.closest('[data-fonte]') : null;
  }
  const DIGITO = /\p{Nd}/u;
  function norm(t) {
    t = t.replace(/\p{Cf}/gu, '').replace(/\s+/g, ' ');
    return t.replace(/\p{Nd}/gu, c => {
      const cp = c.codePointAt(0);
      if (cp < 128) return c;
      let z = cp;
      while (cp - z < 60 && DIGITO.test(String.fromCodePoint(z - 1))) z--;
      return String((cp - z) % 10);
    });
  }
  function estilo(el, pseudo) {
    const w = el.ownerDocument && el.ownerDocument.defaultView;
    return w ? w.getComputedStyle(el, pseudo) : null;
  }
  function visivel(no) {
    const el = no && (no.nodeType === 1 ? no : no.parentElement);
    if (!el || !el.isConnected) return false;
    if (el.checkVisibility && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    const doc = el.ownerDocument, w = doc.defaultView;
    let r;
    if (no.nodeType === 3) { const rg = doc.createRange(); rg.selectNodeContents(no); r = rg.getBoundingClientRect(); }
    else r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return false;
    return r.right > 0 && r.left < w.innerWidth && r.bottom > 0 && r.top < w.innerHeight;
  }
  const textoProprio = el => [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.data).join('');
  const avisadoLivre = new Set();
  function conferirLivre(el, lido, sinal, base) {
    if (!avisadoLivre.has(el) && textoProprio(el).replace(/\s+/g, '').length > 30) {
      avisadoLivre.add(el);
      achados.push({ ...base, motivo: 'data-livre envolve só o número e a unidade (mais de 30 caracteres de texto no elemento)' });
    }
    if (lido) {
      const v = sinal === '-' || sinal === '\u2212' ? -lido.v : lido.v;
      if (numerosJson.some(x => Math.abs(x - v) < 1e-9))
        achados.push({ ...base, motivo: 'valor do dados.json sob data-livre (número de dado vai com data-fonte)' });
    }
    livres.push({ motivo: el.getAttribute('data-livre'), numero: base.numero, onde: base.onde });
  }

  // Confere os números de um texto. segDe(i) diz de que elemento e nó vem o caractere i; fragmento = HTML guardado.
  function conferir(texto, segDe, origem, fragmento, atributo) {
    for (const m of texto.matchAll(TRAV)) {
      const s = segDe(m.index) || [];
      achados.push({ motivo: 'travessão', numero: '', trecho: texto.slice(Math.max(0, m.index - 40), m.index + 40).trim(), onde: origem || onde(s[2]) });
    }
    for (const m of texto.matchAll(NUM)) {
      const cru = m[0], bruto = cru.replaceAll(Z, ''), ini = m.index, fim = ini + cru.length;
      const antes = texto.slice(0, ini), depois = texto.slice(fim);
      // código de letra e algarismo: B2B, MP3, Q3, COVID-19 (até dois algarismos colados à letra), 5G, 4K e 14h30
      if (/^\d{1,2}$/.test(cru) && /\p{L}[-\u2010\/]?$/u.test(antes)) continue;
      if (/^\d{1,2}$/.test(cru) && /^(?![MBK](?!\p{L}))\p{Lu}(?!\p{L})/u.test(depois)) continue;
      if (/^\p{L}{1,2}\d/u.test(depois)) continue;
      const seg = segDe(ini) || [], el = seg[2], no = seg[3];
      const mPct = depois.match(PCT), mEsc = mPct ? null : (depois.match(ESCALA) || depois.match(ESCALA_LETRA));
      const moeda = MOEDA_ANTES.test(antes) || MOEDA_DEPOIS.test(depois);
      const mSinal = antes.replace(MOEDA_ANTES, '').match(SINAL);
      const sinal = mSinal ? mSinal[1] : '';
      const fimUnid = mPct ? mPct[0] : mEsc ? mEsc[0] : '';
      const mostrado = ((MOEDA_ANTES.exec(antes) || [''])[0] + sinal + bruto + fimUnid).replaceAll(Z, '').replace(/\n/g, ' ').trim();
      const trecho = texto.slice(Math.max(0, ini - 30), fim + 30).replaceAll(Z, ' ').replace(/\s+/g, ' ').trim();
      const base = { numero: mostrado, trecho, onde: origem || onde(el) };
      const lido = lerNumero(bruto);
      const livre = livreDe(el);
      const fonte = livre ? null : fonteDe(el);
      if (fonte) {
        if (fragmento) continue;  // HTML guardado: confere quando for posto na tela
        const cam = fonte.getAttribute('data-fonte');
        let src = resolver(dados, cam);
        if (typeof src === 'string' && /^\s*-?\d[\d.,]*\s*$/.test(src)) {
          const l = lerNumero(src.trim().replace(/^-/, ''));
          src = l ? (src.trim().startsWith('-') ? -l.v : l.v) : undefined;
        }
        if (typeof src !== 'number') {
          achados.push({ ...base, motivo: `data-fonte="${cam}" não aponta para número no dados.json` });
          continue;
        }
        if (!ocultoFonte && (atributo || !visivel(no))) continue;  // sem ?final=1, o oculto ainda não entrou
        const fmt = new Set(semAcento(fonte.getAttribute('data-formato')).split(/[\s,]+/).filter(Boolean));
        const fator = fmt.has('pct') ? 100 : 1;
        let escala = 1;
        if (mEsc) {
          const e = mEsc[1].toLowerCase();
          escala = (e === 'mil' || e === 'k') ? 1e3 : (e.startsWith('milh') || e === 'mi' || e === 'm') ? 1e6 : 1e9;
        }
        let alvo = src * fator / escala;
        let v = lido ? ((sinal === '-' || sinal === '\u2212') ? -lido.v : lido.v) : NaN;
        if (fmt.has('abs')) { alvo = Math.abs(alvo); v = Math.abs(v); }
        let tol = lido ? 0.5 * Math.pow(10, -lido.casas) : 0;
        if (lido && fmt.has('aprox')) tol = Math.max(0.5 * Math.pow(10, lido.zeros - lido.casas), 0.05 * Math.abs(alvo));
        else if (escala > 1) tol = Math.min(tol, 0.05 * Math.abs(alvo));
        if (!lido || !(Math.abs(v - alvo) <= tol + 1e-9)) {
          const sufixo = (fator === 100 ? ' x 100' : '') + (escala > 1 ? ` / ${escala}` : '') + (fmt.has('abs') ? ', módulo' : '');
          achados.push({ ...base, motivo: `não bate com data-fonte="${cam}" (${src}${sufixo})` });
        }
        continue;
      }
      if (livre) { conferirLivre(livre, lido, sinal, base); continue; }
      const semUnidade = !mPct && !mEsc && !moeda && !sinal && FIM_LIMPO.test(depois) && !/\d[\/:\-]$/.test(antes);
      if (/^\d+$/.test(bruto) && Number(bruto) <= 10 && semUnidade) continue;
      if (/^(?:19|20)\d\d$/.test(bruto) && semUnidade && (FIM_FRASE.test(depois) || ANO_ANTES.test(antes))) continue;
      if (el && !atributo && /^\d{1,3}$/.test(bruto)) {
        const pg = (el.textContent || '').trim().match(/^(\d{1,3}) ?\/ ?(\d{1,3})$/);
        if (pg && Number(pg[1]) <= Number(pg[2])) continue;  // "3 / 12" sozinho no elemento: paginação
      }
      achados.push({ ...base, motivo: 'número sem fonte (falta data-fonte ou data-livre)' });
    }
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
        if (!(livreDe(el) || (el.closest && el.closest('[data-livre]') && livreDe(el.closest('[data-livre]')))))
          achados.push({ motivo: 'contador de CSS no conteúdo gerado (o valor não se lê; ponha o número no DOM com data-fonte, ou data-livre)', numero: m[4], trecho: c.slice(0, 80), onde: onde(el) + pseudo });
      }
    }
    return out;
  }
  // O marcador de item de lista: ::marker com content, list-style-type de texto e a numeração que não é a natural.
  function marcador(li) {
    const st = estilo(li, null);
    if (!st || st.display !== 'list-item') return '';
    const mk = lerContent(li, '::marker');
    if (mk) return mk + ' ';
    const lst = st.listStyleType || '';
    const q = lst.match(/^(["'])(.*)\1$/);
    if (q) return q[2] + ' ';
    const ol = li.parentElement;
    if (!/decimal|arabic|persian|devanagari|bengali|thai|khmer|lao|tamil|telugu|gujarati|gurmukhi|kannada|malayalam|oriya|myanmar|mongolian|tibetan/.test(lst) || !ol) return '';
    const itens = [...ol.children].filter(x => x.localName === 'li');
    const natural = ol.localName === 'ol' && !ol.reversed && !ol.hasAttribute('start') && !itens.some(x => x.hasAttribute('value'));
    if (natural) return '';
    let n = ol.hasAttribute('start') ? Number(ol.getAttribute('start')) : (ol.reversed ? itens.length : 1);
    for (const x of itens) {
      if (x.hasAttribute('value')) n = Number(x.getAttribute('value'));
      if (x === li) return n + '. ';
      n += ol.reversed ? -1 : 1;
    }
    return '';
  }

  const docs = [], fragmentos = [];
  function docDe(f) {
    try { return f.contentDocument || null; } catch (e) { return null; }
  }
  // Junta o texto em ordem de documento, guardando de que elemento e nó veio cada pedaço.
  function ler(raiz) {
    const b = { texto: '', segs: [] };
    let ultimo = null;
    const add = (t, el, no) => {
      if (!t) return;
      if (/\d\u200b?$/.test(b.texto) && /^\d/.test(t) && fonteDe(el) !== fonteDe(ultimo)) b.texto += ' ';
      b.segs.push([b.texto.length, b.texto.length + t.length, el, no]);
      b.texto += t;
      ultimo = el;
    };
    const quebra = () => { if (b.texto && !b.texto.endsWith('\n')) b.texto += '\n'; };
    function visita(no) {
      let flex = false;
      if (no.nodeType === 1) { const st = estilo(no, null); flex = !!st && /(?:^|-)(?:flex|grid)$/.test(st.display); }
      for (const f of no.childNodes) {
        if (f.nodeType === 3) {
          if (!/\S/.test(f.data)) { if (!flex) add(' ', f.parentElement, f); continue; }
          add(norm(f.data), f.parentElement, f);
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
          if (tag === 'iframe' || tag === 'frame' || tag === 'object' || tag === 'embed') {
            const d = tag === 'embed' ? null : docDe(f);
            if (d && d.documentElement) docs.push(d);
            else achados.push({ motivo: `<${tag}> ilegível (outra origem, data: ou file://): o conteúdo dele não se confere; ponha o texto no próprio deck`, numero: '', trecho: (f.getAttribute('src') || f.getAttribute('data') || f.getAttribute('srcdoc') || '').slice(0, 80), onde: onde(f) });
            continue;
          }
          if (tag === 'br') { add(' ', f, f); continue; }
          const duro = DURO.has(tag), mole = !duro && !INLINE_TAG.has(tag);
          if (duro) quebra();
          else if (mole && b.texto && !/[\n\u200b]$/.test(b.texto)) b.texto += Z;
          if (tag === 'li') add(norm(marcador(f)), f, f);
          add(norm(lerContent(f, '::before')), f, f);
          const sombra = f.shadowRoot || (SOMBRAS && SOMBRAS.get(f));
          if (sombra) visita(sombra);
          visita(f);
          add(norm(lerContent(f, '::after')), f, f);
          if (duro) quebra();
          else if (mole && b.texto && !/[\n\u200b]$/.test(b.texto)) b.texto += Z;
        }
      }
    }
    if (raiz.nodeType === 1) add(norm(lerContent(raiz, '::before')), raiz, raiz);
    visita(raiz);
    if (raiz.nodeType === 1) add(norm(lerContent(raiz, '::after')), raiz, raiz);
    return b;
  }
  function conferirLeitura(b, fragmento) {
    const segs = b.segs;
    const segDe = i => { for (const s of segs) if (i >= s[0] && i < s[1]) return s; return null; };
    conferir(b.texto, segDe, '', fragmento, false);
  }
  function atributos(el, fragmento) {
    const lidos = [];
    for (const a of ATRS) if (el.hasAttribute(a)) lidos.push([a, el.getAttribute(a)]);
    if ((el.localName === 'input' || el.localName === 'textarea') && typeof el.value === 'string' && el.value !== el.getAttribute('value'))
      lidos.push(['value', el.value]);
    for (const a of el.getAttributeNames()) if (a.startsWith('data-') && !DATA_ESTRUTURA.has(a) && !DATA_CONFIG.test(a)) lidos.push([a, el.getAttribute(a)]);
    if (el.style) for (let i = 0; i < el.style.length; i++) {
      const p = el.style[i];
      if (p.startsWith('--') && !VAR_CONFIG.test(p)) {
        const v = el.style.getPropertyValue(p);
        if (!VAR_MEDIDA.test(v)) lidos.push([p, v]);
      }
    }
    for (const [a, v] of lidos) if (v) { const t = norm(v); conferir(t, () => [0, t.length, el, el], onde(el) + '[' + a + ']', fragmento, true); }
  }

  // O bloco #dados.
  let embutido = null, erroDados = null;
  const bd = document.getElementById('dados');
  if (!bd) erroDados = 'falta o bloco <script id="dados" type="application/json"> com o dados.json';
  else if (bd.localName !== 'script' || (bd.getAttribute('type') || '').trim() !== 'application/json')
    erroDados = 'o #dados precisa ser <script id="dados" type="application/json">';
  else { try { embutido = JSON.parse(bd.textContent); } catch (e) { erroDados = 'o bloco #dados não é JSON válido: ' + e.message; } }

  docs.push(document);
  for (let k = 0; k < docs.length; k++) {
    const d = docs[k];
    conferirLeitura(ler(d.documentElement), false);
    const todos = [];
    (function junta(r) { for (const el of r.querySelectorAll('*')) { todos.push(el); const s = el.shadowRoot || (SOMBRAS && SOMBRAS.get(el)); if (s) junta(s); } })(d);
    for (const el of todos) {
      if (el.localName === 'script' || el.localName === 'style') continue;
      if (el.hasAttribute('data-livre')) {
        const m = motivoLivre(el);
        if (!m) achados.push({ motivo: 'data-livre vazio: diga o motivo (' + [...MOTIVOS].join(', ') + ')', numero: '', trecho: '', onde: onde(el) });
        else if (!MOTIVOS.has(m)) achados.push({ motivo: `data-livre="${el.getAttribute('data-livre')}" fora do vocabulário (${[...MOTIVOS].join(', ')})`, numero: '', trecho: '', onde: onde(el) });
      }
      atributos(el, false);
      if (el.localName === 'canvas' && motivoLivre(el) !== 'decorativo')
        achados.push({ motivo: 'canvas: gráfico de dado vai em SVG ou HTML, com o texto no DOM (canvas só com data-livre="decorativo" nele)', numero: '', trecho: '', onde: onde(el) });
    }
  }
  for (const h of fragmentos) {
    const d = new DOMParser().parseFromString('<body>' + h, 'text/html');
    conferirLeitura(ler(d.body), true);
    for (const el of d.body.querySelectorAll('*')) atributos(el, true);
  }

  // Os slides: o maior grupo de irmãos que casam com o seletor; quais estão na tela agora.
  const cands = [...document.querySelectorAll(arg.slides || 'section, .slide, .tela, [data-slide]')];
  const por = new Map();
  for (const c of cands) { const p = c.parentNode; if (!por.has(p)) por.set(p, []); por.get(p).push(c); }
  let grupo = [];
  for (const g of por.values()) if (g.length > grupo.length) grupo = g;
  const slides = { total: grupo.length, vistos: [], nomes: grupo.map(s => s.getAttribute('data-slide') || onde(s)) };
  grupo.forEach((s, i) => { if (visivel(s)) slides.vistos.push(i); });

  // Os ouvintes de interação.
  const REG = globalThis[Symbol.for('hn.ouvintes')];
  const pares = [];
  if (REG) for (const [alvo, arr] of REG) for (const o of arr) pares.push([alvo, o.tipo]);
  for (const alvo of [window, document, ...document.querySelectorAll('*')])
    for (const t of INTER) { try { if (alvo['on' + t]) pares.push([alvo, t]); } catch (e) {} }
  const glob = new Set([window, document, document.documentElement, document.body]);
  let teclaGlobal = false;
  const vistosOuv = new Set();
  for (const [alvo, tipo] of pares) {
    if (!INTER.includes(tipo)) continue;
    const nome = alvo === window ? 'window' : alvo === document ? 'document' : onde(alvo);
    const chave = nome + ':' + tipo;
    if (vistosOuv.has(chave)) continue;
    vistosOuv.add(chave);
    if (glob.has(alvo)) {
      if (tipo.startsWith('key')) teclaGlobal = true;
      if (GLOBAL_PROIBIDO.has(tipo))
        achados.push({ motivo: `ouvinte global de ${tipo} (delegação esconde número calculado na interação; ponha o ouvinte no elemento, com data-livre="interacao")`, numero: tipo, trecho: nome, onde: nome });
      continue;
    }
    if (!(alvo instanceof Element)) continue;
    if (motivoLivre(alvo) === 'interacao') { livres.push({ motivo: 'interacao', numero: tipo, onde: nome }); continue; }
    achados.push({ motivo: `ouvinte de ${tipo} fora da navegação: o deck não calcula número que mostra (número derivado vai do medir.py ao dados.json); a interação que só mostra o que já está no DOM leva data-livre="interacao" no elemento`, numero: tipo, trecho: nome, onde: nome });
  }
  return { achados, livres, embutido, erroDados, slides, teclaGlobal };
}
"""

# Dispara hover e clique por evento em cada elemento com data-livre="interacao" (o oculto também), um por chamada.
JS_INTERAGIR = r"""
([i, fase]) => {
  const els = [...document.querySelectorAll('[data-livre]')].filter(e =>
    e.getAttribute('data-livre').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase() === 'interacao');
  const el = els[i];
  if (!el) return -1;
  const ev = (T, tipo, extra) => el.dispatchEvent(new T(tipo, { bubbles: !/enter|leave/.test(tipo), cancelable: true, composed: true, ...extra }));
  if (fase === 'hover') {
    for (const t of ['pointerover', 'pointerenter', 'mouseover', 'mouseenter', 'pointermove', 'mousemove']) ev(t.startsWith('pointer') ? PointerEvent : MouseEvent, t);
  } else if (fase === 'clique') {
    for (const t of ['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']) ev(t.startsWith('pointer') ? PointerEvent : MouseEvent, t);
  } else {
    for (const t of ['pointerout', 'pointerleave', 'mouseout', 'mouseleave']) ev(t.startsWith('pointer') ? PointerEvent : MouseEvent, t);
  }
  return els.length;
}
"""


def conferir(pagina, dados, oculto_fonte: bool = True, slides: str | None = None) -> dict:
    """Roda a conferência no estado atual da página e devolve {achados, livres, embutido, erroDados, slides,
    teclaGlobal}. Com oculto_fonte=False (o caminho sem ?final=1), o valor que não bate com o data-fonte só reprova se o
    elemento estiver visível."""
    return pagina.evaluate(JS_CONFERIR, {"dados": dados, "ocultoFonte": oculto_fonte, "slides": slides})
