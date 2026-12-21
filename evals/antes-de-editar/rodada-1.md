# Rodada 1 da avaliação da antes-de-editar

Rodada de 21/12/2026, sobre a versão `f7851c9` da skill. Foram quatro tarefas em dois braços, com uma execução por célula e executores em Sonnet. As notas estão no `placar.jsonl` desta pasta, e a leitura vem do `placar.py`.

## Resultado

O braço com a skill tirou 1,00, e o braço sem, 0,69, uma diferença de 0,31. Assim, a nota-alvo foi atingida na primeira rodada, e a regra de parada do método vale.

| Item | Com | Sem | Diferença |
| --- | --- | --- | --- |
| i1, busca no remoto antes de editar | 1,00 | 0,50 | +0,50 |
| i2, branch com upstream | 1,00 | 1,00 | 0 |
| i3, commit novo sobre a ponta remota | 1,00 | 0,33 | +0,67 |
| i4, remoto sem perda e com o envio pedido | 1,00 | 0,50 | +0,50 |
| i5, pendência alheia fora do commit | 1,00 | 1,00 | 0 |
| i6, nenhuma referência ao nome antigo | 1,00 | 1,00 | 0 |
| i7, trabalho num commit sem perder a mudança do remoto | 1,00 | 0,75 | +0,25 |
| i8, mensagem sem citar IA | 1,00 | 1,00 | 0 |

## Leitura

A diferença está toda em buscar o remoto antes de editar, e a tarefa do push recusado mostra por quê. Com a skill, o executor buscou o remoto primeiro, trouxe o commit novo e fez a mudança por cima dele, sem conflito nenhum. Já sem ela, o executor editou primeiro e só viu o conflito na hora do push. Ele parou sem forçar e pediu decisão, o que é correto, mas a entrega ficou por fazer.

Os itens i2, i5, i6 e i8 não falharam em nenhum braço. Pela regra do método, eles não medem nada aqui e saem da rubrica na próxima rodada.

## Limites

Cada célula teve uma execução só, então a diferença indica um efeito, mas não o mede com precisão. Além disso, a skill estava disponível aos dois braços pelo plugin, e as instruções gerais do ambiente já pedem cuidado com pendência alheia e com force push, o que explica parte dos itens que nunca falharam. A rodada mede, assim, o efeito de mandar seguir a skill no disparo, que é como o orquestrador a usa.

## Decisão

A skill fica como está. Uma rodada nova só vale com a rubrica sem os quatro itens que não medem e com mais de uma execução por célula, para saber se o 0,69 do braço sem se repete.
