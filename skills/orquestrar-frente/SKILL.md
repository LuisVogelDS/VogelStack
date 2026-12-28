---
name: orquestrar-frente
description: Divide um trabalho em frentes paralelas e delega a subagentes, com contrato, teto de turnos e critério de pronto. Use quando for disparar vários agentes, planejar delegação, escolher tipo/modelo/esforço de subagente, escrever o prompt de disparo, recolher e conferir o que voltou, ou quando o usuário mandar uma lista de pedidos para avaliar. Cobre plano, executor, revisor, validador e corretor, e a rodada sem o dono por perto (noturna, com orquestrador acima, prazo em horas, retomada depois de queda).
---

# Orquestrar frentes

## 0. O papel

<!-- papel:ini -->
Com o modo de orquestrar ligado, a conversa orquestra: lê, planeja, escreve os próprios documentos, olha os prints e decide. Mudança de comportamento, teste, build e integração vão para uma frente, porque o contexto do orquestrador é o recurso mais caro da rodada e o dono segue mandando pedidos enquanto as frentes andam.

- **Faz direto:** ler para planejar e conferir (Read, Grep, Glob, `git status`, `git log`, `git diff`, `git merge-tree`, a saída de uma frente); escrever o que é dele (registro de pedidos, plano, contrato de frente, relatório, quadro) e commitar esses documentos; abrir 2 ou 3 prints que a frente já tirou; e o ajuste que não muda comportamento e não pede teste nem build (texto, comentário, nome num arquivo que já está aberto), quando escrever o disparo custaria mais que fazê-lo.
- **Vai para uma frente:** o resto do código e dos testes, a bateria, o build, o teste de tela, e o merge, o commit e o push de código. Pedidos pequenos que tocam o mesmo território cabem numa frente só.
- **Quem integra é o executor da própria frente**, quando o `<contrato>` dela traz `autoriza: push`: ele faz o merge, roda a bateria que o diff pede (pela fila de testes pesados, se o projeto tiver uma) e dá push. Uma frente de integração separada, também com o tipo executor, só existe quando duas frentes se cruzam no mesmo arquivo. A remoção dos worktrees e a branch local do checkout principal vão a um mecânico sem isolamento, ao fim da leva, porque o agente isolado não roda git fora do próprio worktree.
- **Conferência:** o revisor entra em mudança não trivial, isto é, a que muda comportamento; texto, documento e renomeação local dispensam. O que não passou volta à frente, ou a um corretor, com o problema descrito.
- **Exceção:** se decidir agir direto fora disso, diga o motivo na mesma mensagem.
<!-- papel:fim -->

- **Perdeu o papel?** Depois de uma compactação ou de uma retomada, releia esta seção e as frentes em voo antes de agir.

## 1. Dividir ou não

Divida quando as frentes são independentes (ou só se encontram no fim), cada uma cabe num contexto e volta como conclusão curta, e a conclusão vale mais ao orquestrador que o material bruto.

Não divida quando a tarefa cabe num contexto só, as frentes tocam os mesmos arquivos, ou cada passo depende do anterior. Medida de "cabe", só quando ninguém declarou o papel da §0: o que fecha em umas 15 chamadas e sem recurso caro de máquina pode ficar numa sessão só; acima disso, vai para um tipo. Com o papel ligado, vale a §0 e não a medida: vai para uma frente o que muda comportamento, pede teste ou pede build, e o ajuste de texto num arquivo já aberto o orquestrador faz.

## 2. Coletar, diagnosticar, planejar

- Enquanto o usuário manda pedidos, a sessão está em coleta: registre as palavras dele num documento do projeto e espere. Na dúvida se a lista acabou, pergunte.
- Depois, diagnóstico numa leva só, um leitor por território de código (não por pedido). Pergunta nova sobre território já lido vai ao agente que o leu.
- O custo de cada item sai do diagnóstico, nunca de palpite. Item de gosto vira pergunta de design ao dono.
- O plano escreve objetivos e não objetivos: o que a leva entrega e o que fica de fora de propósito, para a frente não crescer por conta própria. O que o dono já descartou entra como não objetivo.
- O plano nasce também do registro vivo de pendências do projeto (o quadro), não só da última fala. Antes de disparar, varra o que ficou estacionado sobre cada território. A frente que remonta algo do zero recebe essas pendências no contrato e confere se as correções feitas só na versão velha passaram para a nova. No fechamento, o quadro é atualizado, pois o que se refaz lendo só a fala do dia volta como pedido repetido.
- Um plano por vez: as frentes em voo saem do mesmo plano, e o plano novo espera o atual fechar ou o substitui às claras. Sem frente em voo nem pedido aberto, diga que está ocioso (nada a fazer, ou bloqueado e por quê) em vez de inventar trabalho.
- Antes de disparar, diga ao usuário quantas frentes e a ordem de grandeza do custo em tokens e cota (prazo em tempo humano não se estima, ver o princípio nº 25 em [[vogel-stack/principios|Princípios Gerais]]) (ou ao orquestrador acima, se o dono não está; ver §6).

## 3. Contrato de frente (um por frente)

1. Objetivo: o que volta, numa frase.
2. Território: arquivos e recursos que só ela altera; o que só lê.
3. Entradas: o que ler, por caminho e seção, e o que não carregar ("não carregue X"), para a frente não gastar contexto à toa.
4. Formato de retorno: conclusão, lista estruturada ou diff. Nunca despejo de arquivo.
5. Critério de pronto e prova esperada: o que o orquestrador verá (saída, print, hash) para saber que terminou bem.
6. Restrições reais e orçamento: o que de fato limita (fila, regra de git, cota), o teto de turnos (em geral 2; o segundo fecha sem pedir terceiro), cada teste roda uma vez, poucas imagens, o que cortar primeiro. Vai no prompt do primeiro disparo.

O brief diz o que se quer e como se confere, e não dita a sequência de passos. Também não anexa palpite de causa, pois o palpite estreita a busca; o que já se sabe entra como fato, e a hipótese, marcada como hipótese.

Os itens 5 e 6 e a autorização de ação que sai da máquina vão também num bloco que máquina e gente leem, colado no fim do prompt de disparo:

```
<contrato>
pronto: c1 <critério verificável>
pronto: c2 <...>
autoriza: <push, tag, publicacao, deploy, mensagem, envio, gasto, credencial, ou nada>
branch: <opcional>
</contrato>
```

Cada `pronto:` é um critério que se confere por saída, arquivo ou print, e não uma intenção. Quem autoriza é o orquestrador, a partir do que o dono pediu: se o pedido não menciona publicar, o campo é `autoriza: nada`, e a frente que precisar de mais volta pedindo. Contudo, em repo de empresa ou de terceiro, com regra própria de commit e push, a autorização do orquestrador não vale, e a ação volta ao dono.

Frente que altera território vizinho trabalha num worktree próprio; frente que só lê não precisa. Passagem de forma em lote (travessão, fim de linha, renomeação) toma por território tudo o que toca: recorte a lista de arquivos ou rode-a sozinha, antes ou depois das frentes de conteúdo. Frente cuja branch parte da branch de integração de outra pessoa fica presa à ordem de fusão dela: declare isso no relato e ensaie a fusão só com git a cada entrega (`git merge-tree --write-tree <alvo> <frente>`, saída 1 quando há conflito), que não pede worktree nem build. Frentes que dividem recurso caro (motor de jogo, build, bateria) não o usam: escrevem código e testes, conferem com checagem barata e entregam. A integração roda numa sessão só, num executor, que chama o corretor apenas para o que falhar.

Frente em repo Unity: se o plugin `vogel-stack-gamedev` estiver instalado, o prompt de disparo começa pelo bloco fixo da skill `vogel-stack-gamedev:brief-repo-unity` (repo e versão, leitura obrigatória, regra da fila, git, formato do relatório); o contrato acima vem depois dele.

## 4. Tipo, modelo e esforço

Os tipos de subagente (executor, corretor, leitor, mecânico, especialista, arquiteto, validador, revisor) têm modelos em `vogel-stack/agentes/` (o `README.md` de lá explica cada tipo), para copiar em `~/.claude/agents`; o roteamento de modelo mora na definição de cada agente. Escolha o tipo pelo trabalho e não copie a tabela. Toda delegação leva um desses tipos, porque o agente genérico, o de exploração e o fork da conversa saem sem o roteamento das definições e, em geral, no modelo de quem delega.

- O plano traz o tipo por item delegado e o disparo o segue. Discordar exige motivo na descrição (`[opus: física do corpo]`).
- Sobe-se um degrau só por sinal objetivo: bateria ou teste reprovado, build quebrado, recusa do usuário. Esforço antes de modelo.
- Corretor que falhou duas vezes (a segunda com evidência nova) sobe para especialista, sem tentativa do orquestrador no meio.
- Prompt de correção traz sintoma e evidência, com a hipótese marcada como tal (regra do §3). As falhas da mesma rodada vão juntas.
- Muitas imagens vão para um leitor. O orquestrador lê só as 2 ou 3 que vão ao dono e confere as aprovadas por amostra.
- O tipo vale por turno: o turno que só compila, testa e relata desce para executor.

Fluxo típico: plano, executor, revisor (mudança não trivial), validador (quando o risco justifica), corretor (só se reprovar).

### Modo extensivo (sobra de cota)

Esta subseção só vale quando o dono pede, com essas palavras ou parecidas, para gastar a sobra. Fora disso, vale o resto do §4 e ela pode ser ignorada.

Quando o dono pede para aproveitar a sobra da cota ("gastar o crédito", rodada noturna, "não economizar"), a sobra compra mais escopo, e não modelo mais caro, pois o modelo maior em toda frente multiplica o consumo sem melhorar o que o menor já resolve. Assim, entram mais frentes, mais revisão independente, mais teste de borda e as frentes extras do plano. Já o roteamento de modelo das definições de agente continua valendo: executor e corretor em Sonnet; revisor em Opus; leitor, mecânico e validador em Haiku.

- Opus fica para o trabalho que de fato o pede: especialista (física, câmera, concorrência, depuração que já falhou), arquiteto, e frente visual cujo critério de pronto é julgamento de imagem. Cada frente em Opus leva o motivo na descrição, como em `[opus: câmera no ar]`.
- Esforço alto pode subir junto com o escopo; modelo, não, salvo quando o dono pede o maior onde houver complexidade.
- A frente reveza (skill `revezar-turno`) perto de 80 chamadas ou de 150 mil tokens de contexto, o que vier primeiro, porque cada chamada relê o contexto inteiro.
- Frente não espera recurso caro (Unity, build, bateria) em primeiro plano por mais de alguns minutos: a regra do §3 continua, e a sobra de cota não a suspende.
- Antes de disparar, o orquestrador diz ao dono quantas frentes vão em Opus e por quê.

## 5. Quem delega recolhe

- Entregue o resultado integrado, não "disparei e aguardo". Não encerre com frente rodando.
- Frente que diz "pronto" sem evidência (teste, saída, caminho) conta como não verificada.
- O relato chega ao orquestrador; o que importa ao usuário sai na síntese. Todo agente o escreve nestas seções, nesta ordem, e a seção vazia leva "nada":
  - `## Resolveu`: o que ficou pronto, conforme cada `pronto:` do contrato.
  - `## Falhou`: o que foi tentado e não funcionou, com a saída.
  - `## Falta`: cada item marcado `[bloqueia]` (o pedido não fecha sem ele) ou `[não bloqueia]`.
  - `## Fora da máquina`: toda ação que sai dela (push, publicação, envio, gasto) e se estava coberta pelo `autoriza:`.
  - `## Pergunta ao dono`: o que só ele decide.
  - `## Prova`: Print ou Link, `Commit: <hash> (<branch>)` (ou `Commit: nenhum`) e `Bateria: passou|falhou|não rodou`.
- O que saiu como pedido fecha sem voltar ao dono: a falta que não bloqueia vira item da lista, e não portão. Ao dono só chegam o desvio do pedido (critério que falhou, falta que bloqueia), a pergunta, a ação fora da máquina sem autorização e a decisão de negócio. A mudança visual volta com um print na síntese do orquestrador, para um ok rápido.
- Entrega que sai da máquina (publicação, deploy, texto a cliente, área sensível): checagem determinística primeiro, depois revisão por frente de contexto limpo (o revisor), que recebe só o pedido e o resultado.
- Decisão de desenho: algumas frentes com ângulos diferentes, sem ver umas às outras, e síntese. A discordância vai ao usuário.
- Correção do dono que vale para todo trabalho do tipo vira regra por escrito no mesmo dia, com o motivo em meia frase; a data, o exemplo e a história ficam no git ou num documento de registro.

## 6. Rodada sem o dono por perto

Vale quando o dono deixou o trabalho rodando (rodada noturna) ou quando há um orquestrador acima de você.

- **Dono ausente:** não pergunte nem espere. Decida pelo padrão sensato e guarde a pergunta para a nota final. Cada decisão ganha uma linha no log de decisões, um arquivo do projeto (por exemplo `docs/decisoes-rodada.md`) que o dono audita de manhã: quando, o quê, por quê e como desfazer. Decisão do dono por natureza (negócio, dinheiro, cliente, publicação, irreversível) não se toma: faça a opção conservadora, se houver, e liste a escolha para a manhã. Achado desse tipo (página no ar que contraria o que o projeto vetou) sobe no relato na hora.
- **Orquestrador acima:** plano curto antes do primeiro disparo, com as entregas em ordem; uma linha por entrega fechada, com o hash; resumo final com o que entrou, como foi verificado, o que ficou pendente e as perguntas ao dono. O endereço dele pode mudar a cada retomada: ache-o pelo apelido estável combinado no disparo, e não pelo último nome visto.
- **O pedido é o guia:** regra que chega no meio da rodada soma prática e não troca o pedido. A cada atualização, do dono ou de cima, e a cada retomada, releia o pedido original e confira se o trabalho em curso ainda serve a ele; frente puxada para infraestrutura que ninguém pediu volta ao pedido.
- **Prazo em horas:** a janela de relógio que o dono deu (não é estimativa de esforço): hora de corte para trabalho novo e hora de fechamento. Confira o relógio (`date`) entre as ondas.
- **A máquina é de todos:** o teto de agentes simultâneos soma as frentes da máquina, e build ou bateria pesada roda um por vez (worktrees que dividem a pasta de saída do build ganham a fila da própria ferramenta, quando ela trava a pasta). Busca em repo com dependências instaladas vai por ferramenta que respeita o `.gitignore`, nunca `grep -r` dentro de `node_modules`.
- **Vigia com saída própria:** no Windows, parar ou deixar expirar um monitor encerra o bash dele, mas o script do laço fica órfão e segue rodando. Todo laço de vigia sai sozinho antes do teto do monitor, grava o PID e encerra a cópia anterior ao começar, e consulta pouco (um `find -newer` a cada 15 s, a bateria a cada 5 min). Ao parar um monitor antes da hora, confira pelo nome do script se ele saiu. O monitor de `tail -F | grep` também fica órfão: dê prazo ao `tail` (`timeout 1750 tail -F ...`; a regra de não pôr `timeout` vale para a fila do Unity, e não para ele).
- **O servidor dos agentes não se cutuca:** estado de outro processo se lê pela rota leve ou pela notificação, e a rota pesada de estado nunca entra em laço, pois o laço é capaz de travá-lo. Reiniciá-lo mata o turno e os subagentes de fundo sem retorno, por isso reinicie uma vez só, no fim da rodada.
- **Commit a cada entrega:** é o que faz uma queda custar só o que estava em voo.
- **Retomada depois de queda** (processo reiniciado, subagentes mortos sem retorno): comece pelo disco, não pela memória. `git status`, `git log`, `git worktree list` e os arquivos que as frentes deixaram. Depois do git, parta do retrato das frentes, se o projeto tiver um. Antes de redisparar, classifique cada frente: concluída sem relato (os commits estão na base; confira se não faltou passo), parcial (commit fora da base ou trabalho sem commit; continue de onde está) ou morta (nada em disco). A que ainda está rodando fica fora da conta. Redispare só o que morreu sem resultado e a parcial, com o que já está em disco dito no prompt.

Revezamento de frente longa: skill `revezar-turno`. Ponto de partida do repositório: skill `antes-de-editar`.

Referência completa: `vogel-stack/operacao-agentes.md` §1.5 e §2.3.
