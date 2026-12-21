---
name: deck-numeros-html
description: Monta slides HTML para reunião de decisão em que a conversa depende de números (quantos são, quanto custa, quantos serão afetados), com cada número lido de um arquivo gerado por script de medição e cada slide desenhado a partir do mecanismo do negócio. Use quando pedirem apresentação, deck, slides ou "um HTML para a reunião" com dados, ou quando for revisar um deck antes de mandar. Não use para status, acompanhamento ou mensagem que cabe em cinco linhas.
when_to_use: Pedidos como monta uma apresentação, faz uns slides com esses números, prepara o deck da reunião, HTML para eu mostrar ao cliente, de onde saiu esse número, ou revisão de deck antes de enviar.
---

# Deck de números em HTML

Sem apontamento, o caminho de menor esforço é uma página de painel, rolável, com gráficos, que não anda por fases, não responde às perguntas da reunião e não tem apêndice de fontes. Esta skill evita isso. O método completo, com as perguntas, a regra da forma e as regras do deck, está em `${CLAUDE_SKILL_DIR}/../../vogel-stack/apresentacoes.md`: leia antes do primeiro slide. Aqui ficam só os passos e as paradas.

## Antes de tudo

1. **Vale o trabalho?** A reunião decide algo, o público mistura quem conhece o dado e quem só conhece a operação, e alguém vai perguntar "de onde saiu esse número?". Sem isso, diga e proponha texto ou planilha. Uma página de painel só entra se o dono a escolher, dita em voz alta.
2. **Achar o kit.** Procure no `AGENTS.md`/`CLAUDE.md` do projeto onde ele está. Um kit costuma trazer `ferramentas/montar.py`, `verificar.py`, `derivar.py`, `nucleo/`, um exemplo pequeno (`exemplos/<nome>/`) como manual do motor, `METAFORAS.md` e `LICOES.md`. A stack não carrega o kit e esta skill não o copia. Sem registro no projeto, **pergunte onde está**; não improvise uma página.
3. **Reúna o que o pedido precisa:** quem assiste e o que já sabe, quem apresenta (ou se circula sem apresentador), o que o deck quer na ordem de importância, restrições de sigilo, e a frase real que se quer desmentir, se houver (não invente).

## Passos

1. **ROTEIRO.md com ficha por slide**, antes de qualquer HTML ([modelos.md](modelos.md)). Cada ficha: pergunta, mecanismo, objeto do mundo do cliente, o que obedece ao dado, cor, fases, prova, versão parada. Leve dois ou três objetos candidatos para os slides principais. **Parada:** quem encomendou vê a ficha antes de o HTML existir ("isso não é a cara deles" custa uma conversa agora, o deck depois).
2. **`medir.py` gera os dados.** Mede na fonte primária e grava `dados.json` com data e ambiente; constantes (câmbio, preço) entram com a origem. Para se a tabela ou o formato de origem mudar. Título, legenda e porcentagem saem desse arquivo; número escrito à mão não existe. Um `medir.py` que lê tabelas de documentos deve parar, com erro claro, se a forma da tabela mudar.
3. **Montagem.** Do exemplo do kit (`exemplos/<nome>/`, no projeto) vêm só o `deck.json` e o andaime do `template.html`. Os slides se escrevem do zero a partir do roteiro; o deck anterior não é ponto de partida, e o nome do cliente anterior entra nos proibidos. `python <kit>/ferramentas/montar.py <pasta-do-deck> --navegar`. O `montar.py` do kit recusa sem ROTEIRO.md completo e roda o `verificar.py` dele em cada saída; o `verificar_deck.py` desta skill roda de todo jeito, com ou sem kit. Componente genérico (barra, tabela, cartão) é apoio; se for mais da metade dos slides, o deck foi copiado. A autoria segue a seção abaixo.
4. **Verificação (laço).** Abaixo.
5. **Conferência de sigilo.** Cada variante (interna, cliente, outro idioma) é derivada por `derivar.py` com trocas conferidas e nunca editada à mão. Declare a lista de proibidos (nomes de quem disse cada frase, outros clientes, números internos, nomes de tabela, projeto ainda não aprovado, o cliente do deck de onde veio o andaime) e rode a checagem no **arquivo entregue**, não só na tela. Dado pessoal de terceiro nem na versão interna: só agregados, e caso ilustrativo é fictício e declarado na tela.
6. **Ciclo de reunião.** Mande o HTML autocontido (nunca a pasta do projeto). Depois da reunião: `REUNIAO-<data>.md` interno, `PASSAGEM.md` atualizada, e congele o que foi apresentado com a data no nome. Detalhes na seção "Ciclo da reunião" de `apresentacoes.md`.

Ao responder, termine citando o caminho do HTML montado entre crases, como o `montar.py` imprime em `abrir`.

## Autoria: todo número com endereço

O verificador protege contra o erro honesto de quem monta o deck: o número digitado à mão, o calculado no deck, o arredondamento que distorce, o sinal trocado, a dica escondida, o slide que não se visita, o contador que termina noutro valor e a unidade separada pelo layout. Ele não foi feito contra quem quer enganá-lo, e a seção "O que o verificador não pega" diz onde ele para. Ele confere o que o navegador monta, e não o fonte, então o número só passa se disser de onde vem:

- **Fonte embutida.** O deck traz `<script id="dados" type="application/json">` com o conteúdo do `dados.json`, igual ao arquivo, e os scripts leem os números dele (`const D = JSON.parse(document.getElementById("dados").textContent)`).
- **Número derivado se calcula no `medir.py`.** Diferença, razão, projeção e total vão ao `dados.json` com nome próprio; o deck só formata o que lê. Por isso o deck não tem ouvinte de clique, hover, tecla ou input que não seja a navegação: tecla, clique, toque e roda em `window`, `document`, `html` ou `body` são navegação; o ouvinte num elemento pede `data-livre="interacao"` nele (o botão que abre um painel já montado no DOM), e o verificador aperta esse elemento e confere o que aparece.
- **`data-fonte` em todo número de dado.** `<span data-fonte="pedidos">1.240</span>` (ou vazio, preenchido pelo script a partir de `D`). O caminho usa ponto e índice (`serie.1`). O valor mostrado, com o sinal, bate com o JSON na precisão mostrada (`1,2 mil` aceita 1240, `1,3 mil` não), e com escala (mil, mi, milhões, M, B) o erro fica também abaixo de 5% (`1 mil` não aceita 1240). `data-formato` leva palavras separadas por espaço: `pct` (fonte 0,38, tela `38`), `abs` (fonte -12, tela "queda de 12") e `aprox` (arredondamento grosso declarado: `cerca de 1 mil` aceita 1240). O elemento com `data-fonte` envolve só o número e a unidade, pois todo número dentro dele é comparado com aquele caminho; o odômetro com um algarismo por `span` leva o `data-fonte` no contêiner.
- **A unidade vale pela ordem no documento.** `<div><span>8</span><span>%</span></div>` em flex é `8%`, e dígitos vizinhos sem espaço são um número só (`<span>7</span><span>7</span>` é 77). Só os elementos de texto próprio (`p`, `h1` a `h6`, `li`, `td`, `option`, `text` de SVG) e a troca de `data-fonte` separam.
- **`data-livre="<motivo>"` no número que não é dado**, com o motivo de um vocabulário fechado: `ano`, `data`, `hora`, `periodo`, `versao`, `telefone`, `pagina`, `codigo`, `eixo` (tick de gráfico) e `decorativo`. Ele isenta o texto e os atributos do próprio elemento, e não os filhos; o elemento envolve só o número (até 30 caracteres de texto), e o número não pode existir no `dados.json` (aí é `data-fonte`). Vazio ou fora do vocabulário reprova, e o relatório lista cada motivo para quem revisa.
- **Sem marca, passam só:** o inteiro de 0 a 10 sem unidade (`3 fases`, `1º`, `3x`), o ano sozinho ou depois de "em", "desde", "plano" (`Plano 2027`), o "N / M" de paginação sozinho no elemento e o código de letra e algarismo (`B2B`, `5G`, `14h30`, `COVID-19`). `8%`, `R$ 5`, `5 mil`, `9M`, `2017 unidades` e `28/12` pedem `data-fonte` ou `data-livre`.
- **Gráfico em SVG ou HTML**, com o rótulo no DOM e com `data-fonte`. `<canvas>` reprova, salvo `data-livre="decorativo"` nele, e contador de CSS (`counter()` em `content`) também, pois o valor não se lê.
- **`?final=1`.** O template que lê `location.search` e, com `final`, mostra o valor final sem animar (contador, barra que cresce) é fotografado no estado certo. O caminho sem o parâmetro, que é o que o cliente abre, também se confere, até o contador parar: o contador que termina noutro valor reprova.

O `exemplos/passa` é um deck anotado que passa (fonte embutida, `data-fonte`, `data-formato`, `data-livre`, gráfico em SVG, fases montadas a partir de `D` e `?final=1`), o `exemplos/kpi` mostra os padrões de cartão (flex, odômetro, sinal, `abs`, `aprox`, dica de hover e botão com `data-livre="interacao"`), e o `exemplos/reprova` mostra cada falha.

## O que o verificador não pega

- Número desenhado em imagem: `<img>` ou `background` com SVG ou PNG em `data:` ou `blob:`, e o `canvas.toDataURL()` posto num `<img>`.
- O conteúdo de iframe, `<object>` ou `<embed>` de outra origem: esses reprovam por ilegíveis, e o da mesma origem se lê.
- O `<script src>` externo no literal em script (sai como aviso); o que ele põe no DOM se confere.
- Se o rótulo diz o que o caminho mede: `<span data-fonte="pedidos">` ao lado de "clientes" passa.
- O inteiro de 0 a 10 com qualquer substantivo (`9 pedidos`), deixado de fora de propósito.
- A interação que não é de elemento marcado: o verificador aperta letras e algarismos e o que tem `data-livre="interacao"`, e não arrasta nem digita em campo.

## Verificação (laço)

Depois de cada montagem:

0. **Um comando só (falha dura, antes de entregar).** `python ${CLAUDE_SKILL_DIR}/scripts/verificar_deck.py <html> --dados dados.json --saida prints/`. Ele roda três partes e sai com 1 se qualquer uma reprovar:
   - **estático:** travessão (o traço longo, a meia-risca entre espaços e o " -- ", inclusive em escape de script, entidade, `content:` e `list-style` de CSS, `<title>`, todo atributo e toda string de script), abertura encenada em qualquer frase de qualquer bloco da primeira tela ("Imagine", "Pense em", "Suponha", "Considere", "Visualize", "Faça de conta", "Já se perguntou", "E se", "Quem nunca", "Sabe aquele", "Será que", "Quantas vezes", "Era uma", "Tudo começou"), pergunta retórica na primeira tela e número por extenso (`--ignorar-extenso` libera);
   - **literal em script, como apoio:** reprova só a série de dados (lista ou objeto com dois ou mais números acima de 10, como `[12,45,78]`), salvo a de configuração, cujo nome ou cujas chaves são de layout, tempo ou cor (`largura`, `delays`, `cor`, `palco`). O resto (chave `value`, número somado a texto, string com número, `<script src>`) sai como aviso, pois o DOM é o que vale. `--ignorar 'TRECHO=MOTIVO'` libera o achado dentro daquele trecho do script, e o relatório repete o motivo;
   - **DOM:** percorre o deck duas vezes, com `?static=1&final=1` (o das fotos) e sem parâmetro, com o tempo da página simulado (o `setTimeout` de 6 s entra), e em cada tela e fase lê todo o texto, visível ou não (slide oculto, dica, `<option>`, `<defs>` de SVG, shadow DOM), o conteúdo de `::before`, `::after` e `::marker`, o `list-style-type` de texto, a numeração de `<ol>` que não é a natural, o `<title>`, os atributos que viram texto (`title`, `aria-label`, `aria-valuetext`, `alt`, `placeholder`, `value`), os `data-*` e as variáveis CSS em linha que não são configuração, o HTML guardado em `<template>`, `<noscript>` e `<script type="text/...">` e o iframe da mesma origem, com dígito fora do ASCII lido como dígito. Depois aperta letras e algarismos (quando o deck ouve tecla) e cada `data-livre="interacao"`. Aplica a regra da autoria, reprova o slide nunca visto na tela, confere que o `#dados` é igual ao `dados.json`, acusa travessão montado em tempo de execução e reprova o erro de JavaScript e a requisição que falha.

   Com `--texto`, imprime o texto plano do fonte e grava o de cada tela: leia em voz alta, de ponta a ponta. **Deck que reprova não vale: corrija na origem, remonte e rode de novo; entrega com reprova não sai.** Os scripts por baixo (`verificar_texto.py` e `fotografar_telas.py --dados`) rodam sozinhos para depurar, mas a entrega passa pelo comando único.
1. Se o projeto usa o kit, `montar.py --navegar` (ou `verificar.py <html> --proibidos "a,b" --navegar`) sai sem problema: nenhum marcador sobrando (`__X__`, `TODO`), nenhum padrão de CPF, e-mail ou telefone, nenhum proibido. O kit mora no projeto, e não nesta stack; sem ele, a lista de proibidos se confere com uma busca no arquivo entregue.
2. **Olhe** os prints que o passo 0 gravou em `prints/` (um por slide, no estado final, a 1280x720; o `fotografar_telas.py` sozinho faz o mesmo sem a conferência). Sobreposição, rótulo que quebra, barra que não cresce e dica que não abre só aparecem assim. Como o script anda:
   - abre a página com `?static=1&final=1` e o relógio da página simulado: antes de cada foto avança o tempo até o DOM ficar quieto (`--quieto`, 400 ms simulados, com teto de `--espera`, 8 s simulados) e salta dez minutos para disparar o temporizador longo, o que cobre contador em JavaScript sem esperar de verdade, mas não relógio que nunca para: depois de `--esgotadas` estados seguidos (3) em que a espera se esgota sem a tela quietar, o script encerra e reprova com "animação que não para";
   - descobre a tecla de avançar (→, Espaço, PageDown, ↓ ou Enter, ou a de `--tecla`) e a aperta até duas seguidas não mudarem a assinatura do slide nem o DOM (fase que troca só a classe conta como mudança); com teto de `--setas` (300) e de `--telas` (60), e chegar a um deles reprova. O grupo de slides (`--slides`, padrão `section, .slide, .tela, [data-slide]`, o maior grupo de irmãos) tem de passar inteiro pela tela;
   - sai com 1 se a página lançar erro de JavaScript, `console.error` ou requisição que falhe. Ruído de terceiro (fonte, analytics, pixel) se libera com `--ignorar-url <regex>` (repetível), que vale para a requisição que falha com aquela URL e para o `console.error` que o navegador registra por causa dela; o resto continua reprovando;
   - `--ativo` é o seletor do slide ativo (padrão `.slide.on, section.on, section.ativo, [data-ativo]`). Template com outra marcação precisa passar o seletor dele; sem elemento casado, a assinatura vira o início do texto da página, as telas se contam por esse texto (uma fase que mexe no início do texto vira tela nova) e o script avisa no erro padrão.
3. Percorra o checklist de arte ([ajustes-de-arte.md](ajustes-de-arte.md)) com os prints em sequência, incluindo o **teste do vizinho**: trocando o nome do cliente, o deck serviria a outro negócio de outro ramo? Se serve, a forma não saiu do mecanismo e o roteiro volta.
4. Meça de novo (`medir.py`), remonte todas as variantes e confira que o número na tela é o de hoje ou que a data da medição aparece.

Se algo falhar, corrija **na origem** e remonte; nunca edite o HTML gerado:

| falhou | corrija em |
|---|---|
| número errado ou velho | `medir.py` ou `dados.json`, depois remonte |
| travessão, proibido, marcador | template, script da variante ou `derivar.py` |
| erro de JS, fase que pula | template (reserve a altura do subtítulo pela maior fase) |
| teste do vizinho, deck genérico | ROTEIRO.md: ficha nova, objeto novo, e volte ao passo 1 |
| item de arte do checklist | template, e anote a correção como regra em `LICOES.md` do kit |

Teto: **3 rodadas** de corrigir e remontar. Na terceira falha, pare e entregue o que o `verificar_deck.py` mostrou, o que foi tentado e a hipótese da causa. Passar no script não é aprovar: a decisão de mandar é de quem encomendou, com o que ficou pendente de confirmação dito por escrito.

## Arquivos ao lado

- `scripts/verificar_deck.py`: o comando único. Por baixo, `scripts/verificar_texto.py` (estático e tokenizador de JavaScript), `scripts/conferir_dom.py` (a regra do número no DOM) e `scripts/fotografar_telas.py` (as telas e fases, e as fotos). `exemplos/passa`, `exemplos/kpi` e `exemplos/reprova` são os decks de exemplo, `scripts/furos/` (e `scripts/furos/r4/`, da quarta revisão, com os falsos positivos que passam e os limites registrados) guarda os decks mínimos de cada furo achado nas revisões, e `scripts/test_deck.py` roda um caso por regra. O plugin de conteúdo leva uma cópia idêntica do `verificar_texto.py` (`conteudo/skills/video-produto-html/scripts/`), e o CI reprova se as duas divergirem: edite aqui e copie.
- `tema-papeis.json`: papéis de cor (fundo, texto, destaque, frio, quente, suave, neutro, ok, alerta); o template usa a variável `--papel-...`, não o hexadecimal. Os hexadecimais moram só aí, e o bloco CSS sai de `python ${CLAUDE_SKILL_DIR}/scripts/tema_css.py`.
- [modelos.md](modelos.md): ficha do ROTEIRO, REUNIAO e PASSAGEM em branco, e o README da pasta do deck.
- [ajustes-de-arte.md](ajustes-de-arte.md): correções que quem encomenda pede de novo a cada deck. Leia antes de mostrar o deck.
