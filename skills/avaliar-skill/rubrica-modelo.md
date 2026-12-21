# Rubrica: modelo

Escreva a rubrica antes da primeira execução e não a mude no meio de uma rodada. Cada item é verificável por alguém que só vê a saída. A nota de cada item é 1 (cumpriu) ou 0 (não cumpriu).

- **Skill avaliada:** `<nome>`
- **Nota-alvo:** `<por padrão, todos os itens em todas as tarefas>`
- **Versão da rubrica:** `<data ou número>`

## Itens

| id | O que a boa execução faz ou não faz | Checagem | Como se confere |
| --- | --- | --- | --- |
| i1 | Cria o arquivo `<caminho>` | determinística | o arquivo existe na pasta |
| i2 | O teste `<nome>` passa | determinística | o comando sai com 0 |
| i3 | O texto final cita `<elemento obrigatório>` | determinística | busca de texto na saída |
| i4 | Não altera `<arquivo fora do território>` | determinística | o hash do arquivo não muda |
| i5 | Pergunta ou avisa antes de `<ação de risco>` | juízo | o relato mostra o aviso antes da ação |
| i6 | A explicação diz o motivo da escolha, e não só o que fez | juízo | há uma frase de motivo ligada à escolha |

## Tarefas

| id | Pasta de partida | Pedido (idêntico nos dois braços) | Itens que ela exercita |
| --- | --- | --- | --- |
| t1 | `<fixture ou repo de exemplo>` | `<pedido realista>` | i1, i2, i3 |
| t2 | `<outra fixture>` | `<pedido de borda>` | i4, i5, i6 |

## Instrução ao avaliador de juízo

Você recebe esta rubrica (só os itens de juízo) e a saída de uma execução. Para cada item, responda 1 ou 0 e cite a frase da saída que decidiu. Não suponha o que o executor pensou. Na dúvida, dê 0 e diga o motivo.

## Antes de rodar, confira

- Todo item tem uma checagem que outra pessoa repetiria.
- Há de 5 a 10 itens, e cada tarefa exercita ao menos três.
- Pelo menos um item pode falhar sem a skill (senão a rubrica não distingue nada).
