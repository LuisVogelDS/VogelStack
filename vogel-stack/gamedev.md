# Desenvolvimento de jogos com agentes

Diretrizes permanentes para projetos de jogo em motor com editor pesado (Unity hoje, qualquer um que trave o projeto numa instância só). Nasceram na rodada 7 de um jogo Unity (o jogo de referência deste documento), em 07/10/2026. Com cinco frentes de agentes dividindo uma única instância do Unity, cada frente passou de uma hora na fila, e a bateria de 28 testes pagou a abertura do projeto 28 vezes. Como em [[apresentacoes|Apresentações]], a stack descreve o método; a implementação de referência mora no projeto que a criou (§7).

Complementam a [[operacao-agentes|Operação de Agentes]], que já manda tirar do agente as execuções caras e deixar script e log persistentes.

## 1. Uma sessão do motor, vários testes

Abrir o editor custa perto de um minuto (carregar o projeto, recompilar, abrir a cena) e não diz nada sobre o jogo. Por isso o executor de testes em Play aceita **uma lista de roteiros** e roda todos na mesma sessão, trocando de cena entre um e outro, com um resumo único no fim. Abrir o editor de novo para cada roteiro só se justifica quando o roteiro precisa de um editor limpo, e então isso fica marcado no próprio roteiro.

No jogo de referência, três roteiros saíram em 1 min 38 s, dos quais 56 s eram de jogo: a abertura passou a ser paga uma vez.

O mesmo vale para o que vem antes do teste. Gerar cena e prefab (o bootstrap) e testar em seguida são **uma sessão**, não duas: o executor monta e já roda a lista. Montar só uma parte das etapas economiza mais, mas só quando a frente não mexe no que as outras etapas consomem (a cena principal, por exemplo); na dúvida, monta tudo, ainda na mesma sessão.

## 2. Regressão seletiva durante a rodada, completa no fechamento

Cada frente tem um **grupo de roteiros** que cobre o território dela, registrado num lugar só (o script da bateria). Durante a rodada, a frente roda só o próprio grupo e o roteiro novo que escreveu. A bateria inteira vai para uma frente de integração, com o tipo executor, e roda **uma vez, no fechamento**, depois da montagem de todas as frentes.

Assim, cada frente deixa de pagar os testes das outras, e o fechamento ainda pega a interação entre elas. Roteiro novo entra no grupo da frente no mesmo commit em que nasce.

Isso vale com poucas frentes. Já numa rodada com várias frentes e uma fila só (§3), as frentes não abrem o motor: fecham o código com a compilação fora do editor, deixam os roteiros no grupo delas e relatam o que esperam de cada um. Uma frente de integração, com o tipo executor, monta e roda todos os grupos numa sessão só, no fim, e o orquestrador chama um corretor só para o que falhar ([[operacao-agentes#Recurso caro de máquina é do orquestrador|Operação de Agentes §2.3]]). Numa rodada de um jogo Unity com nove frentes (11/10/2026), as frentes na mesma fila esperavam de 15 a 20 minutos cada e quebravam a execução umas das outras.

## 3. A instância do motor é um recurso com fila

O editor trava o projeto: dois processos no mesmo projeto se atropelam ou deixam o motor órfão. Daí três regras.

- **Uma fila por projeto**, num wrapper que espera a vez sozinho. Ninguém abre o editor por fora dela.
- **Nunca matar nem envolver a fila em `timeout`.** O motor fica órfão segurando o lockfile, e no Windows isso pode exigir reiniciar a máquina. Para limitar tempo, use o timeout da própria ferramenta do agente ou rode em segundo plano.
- **Paralelismo vem de cópias do projeto**, não de forçar a fila. Uma segunda pasta com um clone do repositório tem o seu próprio `Library` e o seu próprio editor. Ela serve para gerar build só com o que está commitado, enquanto as frentes seguem editando a árvore principal, e serve para dar uma fila a uma frente pesada. O custo é a primeira importação (uma vez) e a memória de dois editores abertos: confira a máquina antes de abrir a terceira.

Durante uma bateria longa, a árvore de trabalho fica congelada para quem testa. Uma frente que edite código no meio quebra a compilação e invalida o resto da bateria (aconteceu na mesma rodada 7). O orquestrador avisa quando a fila é da frente de integração, ou a bateria roda na cópia.

## 4. Regulagem de gosto se decide jogando

Agente não acerta feel por tentativa: forma, força, tempos de reação, alcance, cor. Cada rodada de teste empírico gasta tempo e não converge, porque o critério está na mão de quem joga. A regra:

- o agente escolhe um ponto de partida razoável e expõe o valor (Inspector e **painel de desenvolvedor dentro do jogo**);
- o painel lista todos os ajustes registrados, agrupados por frente, com deslizante, valor, restaurar, e vale na hora, sem pausar;
- o valor mexido fica salvo num arquivo fora do repositório e é reaplicado nas sessões seguintes; os testes automáticos ignoram o arquivo e partem do valor do asset;
- quando o dono decide, o agente lê o arquivo e grava os valores no gerador do asset, num commit;
- os testes automáticos cobrem só o que é objetivo: não tremer, não atravessar, não entalar, conservar massa.

O relatório da frente lista as regulagens que ela deixou no painel, para o dono saber o que julgar.

O gosto também pesa antes de implementar. Quando o dono manda o feedback de uma rodada, o item que depende de gosto (o ícone de agarrar, a pose de luta, a sensação de um golpe) não é classificado como barato: entra no plano como pergunta de design, e o custo dos outros sai do diagnóstico no código. A ordem da rodada (coletar a lista inteira, diagnosticar por território de código e só então planejar) está na [[operacao-agentes#Coletar, diagnosticar e planejar, nessa ordem|Operação de Agentes §1.5]].

## 5. Medir antes de estimar

Tempo de bateria, de build e de frente sai do log (horário de início e fim de cada passo), não de impressão. Na rodada 7 a estimativa dita foi de duas horas para a bateria e a build. O log mostrou 44 min e 3 min, e o que pesava de verdade era a fila dividida (§3), não os testes. Estimativa errada leva a otimizar o lugar errado.

## 6. O custo de tokens está no tamanho do agente

Numa rodada com quatro frentes do jogo de referência, as transcrições das quatro frentes foram medidas (08/10/2026). Somaram uns 19 milhões de tokens equivalentes, contra 1,4 milhão do orquestrador. Dentro das frentes, a escrita de código direta foi 1% e o motor quase nada: abrir o Unity, rodar teste, ler log e olhar foto somaram uns 5%. O resto é o contexto do agente relido a cada chamada, que cresceu até 300 a 470 mil tokens. Por isso o custo de uma frente cresce mais ou menos com o quadrado do número de chamadas: a de 204 chamadas custou 7,3 milhões, e as de 104 a 115, de 3 a 5 milhões. Do que se vê nesse contexto, uns dois terços são arquivos lidos inteiros e resultados de busca.

A medição foi estendida depois a 238 agentes do jogo de referência e de outro jogo Unity, com o mesmo padrão: os agentes acima de 100 chamadas eram um quarto do total e respondiam por 62% do gasto, e 96% do gasto tinha ido para o modelo mais caro. As regras gerais que saíram daí (modelo pela tarefa e revezamento de contexto, para toda delegação, inclusive de subagente) estão na [[operacao-agentes#2.3 Modelo, esforço e revezamento de contexto|Operação de Agentes §2.3]]. No jogo, elas se traduzem assim:
- **Frente fundida, em turnos.** Juntar entregas numa frente economiza aberturas do motor (§1) e costura entre frentes, e pode continuar; o que não pode é um agente só carregá-la inteira. Ela roda em turnos de até umas 80 chamadas, com nota de passagem entre eles. A economia de motor vem de juntar os testes numa sessão, que uma frente de integração pode fazer por várias frentes, e não do contexto de quem escreve.
- **Tipo de trabalho no jogo.** Especialista (modelo maior, esforço médio) para o corpo do personagem, a física, a câmera, o piloto automático e a depuração que já falhou; executor (intermediário, médio) para inimigo novo, tela, som ligado a evento, etapa de geração de cena e roteiro de teste; corretor (intermediário, alto) para o que a bateria do fechamento reprovou, e só isso; leitor e mecânico (menor) para levantar código, ler a bateria, atualizar changelog e quadro e organizar arquivos de mídia. Integração e correção em cadeia, com poucas peças, vão a uma frente só, e o orquestrador faz direto apenas o ajuste que não muda comportamento e não pede teste nem build.
- **Ler o trecho, não o arquivo.** Busca com contexto e leitura por faixa de linhas no lugar do arquivo inteiro, e um mapa curto por pasta de sistema, que a frente atualiza junto com o relatório.
- **O teste não é o problema.** Rodar e ler a bateria custa pouco; otimizar a saída dela rende pouco.
- **Medir de novo depois de mudar**, com o mesmo medidor.

O medidor é o `Ferramentas/medir_tokens.py` do jogo de referência: lê as transcrições dos subagentes e reparte o custo entre releitura do contexto, leitura de arquivo, busca, log, imagem e motor.

### A rodada, de ponta a ponta

Consolidada em 13/10/2026 pelos orquestradores de dois jogos Unity:

1. O feedback vai literal para um documento. O diagnóstico começa quando o dono fecha a lista, com um leitor por território, e pergunta nova sobre território já lido volta ao mesmo leitor.
2. O orquestrador escreve o plano da rodada, com um arquiteto quando a parte é grande, e faz o passo 0: os contratos mínimos compartilhados (evento, enum, assinatura, grupo de roteiros) para as frentes não colidirem.
3. As frentes são executores sem motor: compilam fora do editor e escrevem, no mesmo turno, os roteiros de teste ou de foto da própria feature.
4. Uma frente de integração, com o tipo executor, roda uma sessão do motor por rodada, em segundo plano e sem `timeout` em volta (§3), e o orquestrador lê o relatório e as fotos que ela devolve.
5. Cada falha vai a um corretor com a evidência, sem motor. Depois de duas tentativas de corretor falhadas, sobe-se para o especialista, que pode usar a fila. Seguem a sessão nova só com o que falhou, a build e o commit.
6. O orquestrador não escreve código de jogo, a não ser o ajuste que não muda comportamento e não pede teste nem build. A regra geral está na [[operacao-agentes#O orquestrador orquestra|Operação de Agentes §2.3]].

## 7. Implementação de referência

No jogo de referência, a ordem segue a das seções:

- **§1:** `Assets/_Jogo/Editor/TestePlay.cs` (executor com `-roteiro a,b,c`).
- **§2:** `Ferramentas/testar.py` (grupos por frente, `todos` para o fechamento).
- **§3:** `Ferramentas/unity_batch.py` (a fila; a versão canônica está no VogelStack, §8).
- **§4:** `Assets/_Jogo/Scripts/Nucleo/AjustesDev.cs` com `Scripts/UI/PainelDev.cs` (painel no F1).
- **§6:** `Ferramentas/medir_tokens.py` (também canônico no VogelStack, §8).

O contrato de uso está em `docs/arquitetura.md` do projeto.

## 8. Ferramentas e skills da stack

O que nasceu nos jogos e se repetia em várias pastas tem agora uma versão só, neste repositório:

- **Ferramentas**: a fila do Unity (§3) e a compilação fora do editor (§2 e §6) moram em `gamedev/ferramentas/unity/` (plugin opcional `vogel-stack-gamedev`, com `README.md` próprio), e o medidor de tokens (§6) em `ferramentas/medicao/` (ver `ferramentas/README.md`).
- **Skills** do plugin opcional `vogel-stack-gamedev`: `importar-asset-terceiro` (licença na `LICENCAS.md`, extração, `ORIGENS.md`), `build-entrega` (build pela fila, atalho, zip para colega, `docs/builds.md`), `verificar-captura` (grade das capturas e resumo dos relatórios, a forma barata de ler fotos de que a §6 fala) e `brief-repo-unity` (o bloco fixo de brief para frente em repo Unity, que resume as regras das §2, §3 e §6 para o prompt de disparo).
