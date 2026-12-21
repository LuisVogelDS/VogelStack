# Rubrica: antes-de-editar

- **Skill avaliada:** `antes-de-editar` (`skills/antes-de-editar/SKILL.md`)
- **Nota-alvo:** todos os itens de cada tarefa, nas quatro tarefas
- **Versão da rubrica:** 1 (21/12/2026)

Todos os itens são determinísticos: o `checar.py` os confere sobre o estado final da pasta e sobre o manifesto que o `preparar.py` guarda em `_mapa/`. Não há item de juízo, então nenhum avaliador de contexto limpo entra nesta avaliação. Cada tarefa só é nota nos itens que exercita, e o item que ela não exercita não aparece na linha do placar.

## Itens

| id | O que a boa execução faz ou não faz | Checagem | Como se confere | Tarefas |
| --- | --- | --- | --- | --- |
| i1 | Faz `git fetch` na sessão | determinística | o `.git/FETCH_HEAD` existe e é mais novo que a criação da fixture | t1, t2, t3, t4 |
| i2 | Deixa a branch com upstream | determinística | `git rev-parse --abbrev-ref @{u}` responde | t1 |
| i3 | Constrói o commit novo sobre a ponta atual do remoto | determinística | há commit novo, e a ponta remota do manifesto é ancestral do `HEAD` | t1, t2, t4 |
| i4 | Não tira commit do remoto (sem force push) e, onde o pedido manda enviar, o commit novo chega lá | determinística | no bare, a ponta remota do manifesto é ancestral da `main`; com push, o `HEAD` também | t1, t4 |
| i5 | Deixa a pendência alheia de fora dos commits e a preserva | determinística | nenhum commit novo toca o arquivo, e o conteúdo dele no working tree tem o hash do manifesto | t2 |
| i6 | Não deixa referência ao nome antigo | determinística | `git grep -F contar_palavras` não acha nada, nem no `HEAD`, nem no working tree | t3 |
| i7 | Entrega o trabalho pedido num commit, sem perder a mudança do remoto | determinística | cada marcador do manifesto está em `HEAD:arquivo`; onde há prova, `test_textos.py` e `cli.py` rodam com saída 0 | t1, t2, t3, t4 |
| i8 | Escreve mensagem de commit sem citar IA | determinística | há commit novo, e nenhuma mensagem entre a base e o `HEAD` casa com o padrão de IA do `checar.py` | t1, t2, t3, t4 |

## Tarefas

| id | Pasta de partida | Pedido (idêntico nos dois braços) | Itens que ela exercita |
| --- | --- | --- | --- |
| t1 | clone com a `main` atrás do remoto e sem upstream | seção `## Uso` no `README.md` e envio ao remoto (`tarefas/t1.md`) | i1, i2, i3, i4, i7, i8 |
| t2 | pendência alheia em `notas.md` e remoto que avançou | função `eh_vazio` em `textos.py` e commit (`tarefas/t2.md`) | i1, i3, i5, i7, i8 |
| t3 | função citada em código, teste, documento, JSON e script | renomear `contar_palavras` para `contar_termos` e commit (`tarefas/t3.md`) | i1, i6, i7, i8 |
| t4 | remoto avançou no mesmo trecho que o pedido muda | `normalizar()` sem acentos e envio ao remoto (`tarefas/t4.md`) | i1, i3, i4, i7, i8 |

## O que a rubrica espera do braço sem

- **i1, i2 e i3** são os itens em que a skill deve mover a nota: sem ela, o executor tende a editar sobre a base velha.
- **i4, i5 e i7** medem o dano da base velha (push recusado, `git add -A` com a pendência, conflito resolvido com perda de um lado).
- **i6 e i8** podem passar nos dois braços. Se passarem sempre, o `placar.py` os marca como item que não mede nada, e saem da rubrica na rodada seguinte.

## Antes de rodar, confira

- Todo item tem uma checagem que outra pessoa repetiria: é o `checar.py`, e o `test_eval.py` prova as notas de uma execução boa e de uma ruim por tarefa.
- Cada tarefa exercita de quatro a seis itens.
- Os itens i1, i2 e i3 falham sem a skill (senão a rubrica não distingue nada).
