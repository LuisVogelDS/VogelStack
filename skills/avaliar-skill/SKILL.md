---
name: avaliar-skill
description: Testa uma skill como se testa código, com rubrica escrita antes, tarefas em pastas limpas, execução com e sem a skill e nota dada por um avaliador que não sabe qual é qual. Use ao criar uma skill nova, ao mudar o texto de uma skill existente, ao duvidar de que uma skill muda o resultado, ou para decidir se ela vale o custo. Não use para skill de uma frase nem para conferir o estilo de um texto.
---

# Avaliar skill

Uma skill parece boa quando é lida, mas só o resultado diz se ela muda o que o agente faz. Assim, o método trata a skill como código: a rubrica vem primeiro, as execuções rodam isoladas, a nota sai de checagem e o texto só muda depois de uma rodada medida.

Quem dispara os subagentes é o orquestrador (ver [[skills/orquestrar-frente/SKILL|orquestrar-frente]]). O tipo de cada subagente se escolhe pela tarefa, como manda aquela skill, e a tabela não se copia aqui.

## 1. Rubrica primeiro

Antes de rodar qualquer coisa, escreva de 5 a 10 itens verificáveis, no modelo de [[skills/avaliar-skill/rubrica-modelo|rubrica-modelo]]. Cada item afirma algo que uma boa execução faz ou não faz, e uma segunda pessoa chegaria à mesma nota ao ler a saída. Dê a cada item o tipo de checagem: determinística (arquivo existe, teste passa, texto contém) ou de juízo. Item vago ("ficou bom") não entra.

Calibre a régua antes de a primeira nota contar: rode a checagem sobre uma saída que se sabe boa e outra que se sabe ruim, e confirme que ela as separa. A primeira rodada de um teste de memória reprovou por defeito da régua, e não da memória.

## 2. Tarefas e pastas

Prepare de 2 a 4 tarefas realistas, que a skill pretende cobrir de verdade, com pelo menos uma de borda. Cada execução recebe uma pasta própria e limpa, copiada de um repo de exemplo ou de uma fixture, para que uma não veja o que a outra deixou. Nomeie as pastas por rodada, tarefa e braço (`r1-t1-com`, `r1-t1-sem`), e guarde o mapa braço-pasta fora do alcance do avaliador.

## 3. Executar nos dois braços

Para cada tarefa, um subagente por execução, em contexto limpo:

- **braço com:** recebe a tarefa e a skill;
- **braço sem (linha de base):** recebe a mesma tarefa, com o mesmo texto, sem a skill.

O prompt da tarefa é idêntico nos dois braços, salvo a menção à skill. O executor devolve a pasta e a saída final, nunca a explicação do que pensou.

## 4. Dar a nota

A checagem determinística vem primeiro e roda por script sobre a pasta de cada execução. Depois, os itens de juízo vão a um avaliador de contexto limpo, um por execução, que recebe só a rubrica e a saída (a pasta e o relato final). O avaliador não recebe o raciocínio do executor, o texto da skill nem qualquer pista de braço, e as saídas chegam com nome neutro (`exec-07`). Se a saída citar a skill pelo nome, tire a citação antes de entregar. A nota de cada item é 1 ou 0.

## 5. Registrar no placar

Cada execução vira uma linha do placar em JSON Lines, no formato de [[skills/avaliar-skill/placar-formato|placar-formato]]: rodada, versão da skill (hash do arquivo, por `placar.py hash`), tarefa, braço, nota por item e custo, se houver. Depois de cada rodada, rode `python skills/avaliar-skill/scripts/placar.py <placar.jsonl> --alvo 1.0`, que imprime a tabela por rodada e por item.

## 6. Ler o placar

- **Item que nunca falha**, nem sem a skill, não mede nada e sai da rubrica. O script o marca.
- **Item que falha nos dois braços** é defeito da skill, da rubrica ou da tarefa: leia a saída antes de mexer no texto.
- **Diferença contra a linha de base** é o que a skill vale. O script mostra a nota do braço com, a do braço sem e a diferença, por item e por rodada.

## 7. Mudar o texto e repetir

Mude a skill por causa de um item que falhou, e só dele, para a rodada seguinte dizer se a mudança funcionou. A rodada nova roda os dois braços de novo (a linha de base também varia). Trocar a rubrica no meio invalida a comparação com as rodadas anteriores: se precisar, abra uma rodada nova e diga no placar.

## Quando parar

- **Nota-alvo:** o braço com chega à nota-alvo (por padrão, todos os itens em todas as tarefas) numa rodada.
- **Estagnação:** duas rodadas seguidas sem melhora do braço com sobre a melhor nota anterior. Mais texto não resolve, então o problema está na rubrica, nas tarefas ou na ideia da skill.
- **Não vale o custo:** a diferença contra a linha de base é nula ou desprezível nos itens que medem algo. Nesse caso, a skill sai ou encolhe, e o relato diz isso.

## Relato final

Entregue o placar, o hash da versão final, a nota por braço, os itens que saíram da rubrica e a decisão: manter, encolher ou remover.
