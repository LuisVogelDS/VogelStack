# Placar: formato

O placar é um arquivo JSON Lines (`placar.jsonl`), com uma linha por execução. Só se acrescentam linhas, nunca se editam as antigas.

| Campo | Tipo | Significado |
| --- | --- | --- |
| `rodada` | inteiro | número da rodada, a partir de 1 |
| `skill_hash` | texto | hash curto do `SKILL.md` na rodada (`placar.py hash <arquivo>`) |
| `tarefa` | texto | id da tarefa |
| `braco` | `"com"` ou `"sem"` | com a skill ou linha de base |
| `execucao` | texto | nome da execução (`r1-t1-com`) |
| `notas` | objeto | id do item para 1 ou 0 |
| `custo_usd` | número, opcional | custo da execução e da avaliação, se houver |

O avaliador nunca lê este arquivo: o campo `braco` é justamente o que ele não pode ver.

## Exemplo

Skill genérica `resumir-ata`, rubrica de três itens, duas tarefas, duas rodadas:

```jsonl
{"rodada":1,"skill_hash":"a1b2c3d","tarefa":"t1","braco":"com","execucao":"r1-t1-com","notas":{"i1":1,"i2":0,"i3":1},"custo_usd":0.21}
{"rodada":1,"skill_hash":"a1b2c3d","tarefa":"t1","braco":"sem","execucao":"r1-t1-sem","notas":{"i1":1,"i2":0,"i3":0},"custo_usd":0.17}
{"rodada":1,"skill_hash":"a1b2c3d","tarefa":"t2","braco":"com","execucao":"r1-t2-com","notas":{"i1":1,"i2":0,"i3":1},"custo_usd":0.25}
{"rodada":1,"skill_hash":"a1b2c3d","tarefa":"t2","braco":"sem","execucao":"r1-t2-sem","notas":{"i1":1,"i2":1,"i3":0},"custo_usd":0.19}
{"rodada":2,"skill_hash":"e4f5a6b","tarefa":"t1","braco":"com","execucao":"r2-t1-com","notas":{"i1":1,"i2":1,"i3":1},"custo_usd":0.22}
{"rodada":2,"skill_hash":"e4f5a6b","tarefa":"t1","braco":"sem","execucao":"r2-t1-sem","notas":{"i1":1,"i2":0,"i3":0},"custo_usd":0.17}
{"rodada":2,"skill_hash":"e4f5a6b","tarefa":"t2","braco":"com","execucao":"r2-t2-com","notas":{"i1":1,"i2":1,"i3":1},"custo_usd":0.24}
{"rodada":2,"skill_hash":"e4f5a6b","tarefa":"t2","braco":"sem","execucao":"r2-t2-sem","notas":{"i1":1,"i2":1,"i3":0},"custo_usd":0.18}
```

Nesse exemplo, `i1` passa em todas as execuções e o script o marca como item que nunca falha, e `i3` é o que a skill de fato move.
