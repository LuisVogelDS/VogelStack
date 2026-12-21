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
3. **Montagem.** Do exemplo do kit (`exemplos/<nome>/`) vêm só o `deck.json` e o andaime do `template.html`. Os slides se escrevem do zero a partir do roteiro; o deck anterior não é ponto de partida, e o nome do cliente anterior entra nos proibidos. `python <kit>/ferramentas/montar.py <pasta-do-deck> --navegar`. O `montar.py` recusa sem ROTEIRO.md completo e roda o `verificar.py` em cada saída. Componente genérico (barra, tabela, cartão) é apoio; se for mais da metade dos slides, o deck foi copiado.
4. **Verificação (laço).** Abaixo.
5. **Conferência de sigilo.** Cada variante (interna, cliente, outro idioma) é derivada por `derivar.py` com trocas conferidas e nunca editada à mão. Declare a lista de proibidos (nomes de quem disse cada frase, outros clientes, números internos, nomes de tabela, projeto ainda não aprovado, o cliente do deck de onde veio o andaime) e rode a checagem no **arquivo entregue**, não só na tela. Dado pessoal de terceiro nem na versão interna: só agregados, e caso ilustrativo é fictício e declarado na tela.
6. **Ciclo de reunião.** Mande o HTML autocontido (nunca a pasta do projeto). Depois da reunião: `REUNIAO-<data>.md` interno, `PASSAGEM.md` atualizada, e congele o que foi apresentado com a data no nome. Detalhes na seção "Ciclo da reunião" de `apresentacoes.md`.

Ao responder, termine citando o caminho do HTML montado entre crases, como o `montar.py` imprime em `abrir`.

## Verificação (laço)

Depois de cada montagem:

0. **Verificador de texto (falha dura, antes de entregar).** `python ${CLAUDE_SKILL_DIR}/scripts/verificar_texto.py <html> --dados dados.json --texto`. Reprova, com linha e motivo e saída 1:
   - **travessão:** o traço longo em qualquer posição, a meia-risca entre espaços e o " -- " (a meia-risca colada de intervalo, como `5–7`, passa), inclusive em escape de script (`"\u2014"`), em entidade (`&mdash;`) e em `content:` de CSS, e em toda string de script, mesmo a de uma palavra só (`'—'`, o placeholder de `textContent`);
   - **abertura encenada:** "Imagine...", "Imaginemos...", "Pense em...", "Você já parou para pensar..." na primeira frase de cada título e parágrafo do primeiro slide, e pergunta retórica na primeira frase do deck;
   - **número sem fonte:** o que não está no `dados.json` do script de medição, comparado pelo valor e lido em pt-BR (`1.240` é mil duzentos e quarenta, `12,5` é doze e meio, `1,2 mil` é 1.240 arredondado, `38%` casa com a fração `0,38` e o inverso, esta só quando a fonte é inteira de 0 a 100). Só entra como fonte o valor numérico do JSON ou a string que seja só número: a data `"2026-03-31"` não empresta o 31. `1 mil` (sem casa decimal) só aceita fonte inexata se o texto marcar o arredondamento (`cerca de 1 mil`); `1,2 mil` e `2 milhões` exatos passam sozinhos.

   Na dúvida o verificador verifica: falso positivo se resolve com `--ignorar`, falso negativo vai ao cliente. Não pedem fonte os anos (19xx e 20xx) e os inteiros até 10 sem unidade (contagem de estrutura: `3 fases` passa, mas `8%`, `R$ 5` e `3 mil` pedem), as datas válidas (`31/03/2026`, `2026-03-31`, `01/2026`; `17/03` e `12:30` só quando não vem palavra de contagem depois, pois `12/10 pedidos` é razão), as horas (`14:30`), os telefones (`0800 123 4567`, com DDD, com prefixo 9, com `+55` ou com "tel:" antes; `1500-2000` é faixa e pede fonte) e as versões (`2.0.1`). O resto só passa com `--ignorar` e motivo escrito. Entram na leitura o texto de `<svg>` (`text` e `tspan`), o `<noscript>`, os atributos de texto (`title`, `aria-label`, `alt`, `placeholder`, `value`, `data-*`, `<meta content>`), o `content:` de CSS com letras e as strings do script, estas sem a marcação `<tag>`, com `${...}` tratado como lacuna e lidas quando têm duas palavras ou um número com uma palavra (`'777 pedidos'`, `'R$ 777'`). O estilo (`rgba(...)`, `300ms`, `ease`, `#fff`) sai só no trecho que casa, e não na string toda. **Limite:** número por extenso ("trinta pedidos") não é lido; o script só avisa no erro padrão, e a conferência dele é humana. Com `--texto`, imprime o texto plano do deck: leia em voz alta, de ponta a ponta. **Deck que reprova não vale: corrija na origem, remonte e rode de novo; entrega com reprova não sai.**
1. `montar.py --navegar` (ou `verificar.py <html> --proibidos "a,b" --navegar`) sai sem problema: nenhum travessão (inclusive nas strings do script), nenhum marcador sobrando (`__X__`, `TODO`), nenhum padrão de CPF, e-mail ou telefone, nenhum proibido, nenhum erro de JavaScript ao percorrer todos os slides e fases.
2. Tire print de cada slide no estado final com `python ${CLAUDE_SKILL_DIR}/scripts/fotografar_telas.py <html> --saida prints/` (1280x720; `--texto` grava também o texto de cada tela) e **olhe**. Sobreposição, rótulo que quebra, barra que não cresce e dica que não abre só aparecem assim. Como o script anda:
   - abre a página com `?static=1&final=1`; o template que honrar `?final=1` já nasce no estado final, e o que não honra é esperado até o DOM e a imagem ficarem quietos (`--quieto`, 400 ms, com teto de `--espera`, 4 s), o que cobre contador em JavaScript, mas não relógio que nunca para: depois de `--esgotadas` estados seguidos (3) em que a espera se esgota sem a tela quietar, o script encerra e reprova com "animação que não para", em vez de gastar o teto em cada seta. **Contador com tick de 1 s** passa pela janela de 400 ms de `--quieto` e a foto pega um quadro do meio: o template do deck deve honrar `?final=1` (o script lê `location.search` e mostra o valor final, sem contar), e é por ele que esse caso se resolve; aumentar `--quieto` além do tick é o remendo;
   - aperta → até duas setas seguidas não mudarem a assinatura do slide, o screenshot nem o DOM (fase que troca só a classe conta como mudança); com teto de `--setas` (300) e de `--telas` (60), e chegar a um deles reprova;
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

Teto: **3 rodadas** de corrigir e remontar. Na terceira falha, pare e entregue o que o `verificar.py` mostrou, o que foi tentado e a hipótese da causa. Passar no script não é aprovar: a decisão de mandar é de quem encomendou, com o que ficou pendente de confirmação dito por escrito.

## Arquivos ao lado

- `scripts/verificar_texto.py` e `scripts/fotografar_telas.py`: o verificador e as fotos; `exemplos/passa` e `exemplos/reprova` são os dois decks de teste do verificador, e `scripts/test_deck.py` roda um caso por regra dos dois scripts. O plugin de conteúdo leva uma cópia idêntica do verificador (`conteudo/skills/video-produto-html/scripts/`), e o CI reprova se as duas divergirem: edite aqui e copie.
- `tema-papeis.json`: papéis de cor (fundo, texto, destaque, frio, quente, suave, neutro, ok, alerta); o template usa a variável `--papel-...`, não o hexadecimal. Os hexadecimais moram só aí, e o bloco CSS sai de `python ${CLAUDE_SKILL_DIR}/scripts/tema_css.py`.
- [modelos.md](modelos.md): ficha do ROTEIRO, REUNIAO e PASSAGEM em branco, e o README da pasta do deck.
- [ajustes-de-arte.md](ajustes-de-arte.md): correções que quem encomenda pede de novo a cada deck. Leia antes de mostrar o deck.
