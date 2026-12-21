# Avaliação da skill antes-de-editar

Kit da primeira avaliação real do método [[skills/avaliar-skill/SKILL|avaliar-skill]]. Ele traz a rubrica, as quatro tarefas com a fixture, o script que prepara as pastas e o que dá a nota. Quem dispara os executores é o orquestrador, e não este kit.

| Arquivo | Para quê |
| --- | --- |
| `rubrica.md` | os oito itens, todos determinísticos, e o que cada tarefa exercita |
| `tarefas/t1.md` a `t4.md` | o texto exato que o executor recebe |
| `preparar.py` | cria as pastas, os remotos e o mapa de uma rodada |
| `checar.py` | nota cada execução e grava o `placar.jsonl` |
| `test_eval.py` | prova que o kit dá as notas esperadas numa execução boa e numa ruim por tarefa |

## Rodar uma rodada

Os caminhos abaixo partem da raiz do repositório. A pasta-base fica fora do repositório e não pode existir com conteúdo.

1. **Preparar as pastas.**

   ```
   python evals/antes-de-editar/preparar.py <rodada> <pasta-base>
   ```

   Saem oito pastas neutras (`exec-01` a `exec-08`), cada uma um clone com o seu remoto bare em `_remotos/`. As duas cópias de cada tarefa são idênticas. O mapa braço-pasta, o manifesto de cada execução e o prompt pronto de cada uma ficam em `<pasta-base>/_mapa/`, e a mesma rodada dá sempre o mesmo resultado.

2. **Disparar um executor por pasta**, em contexto limpo, com o conteúdo de `_mapa/prompts/exec-NN.md`. O prompt já tem a pasta de trabalho e o enunciado da tarefa. O braço com recebe a mais a linha "Siga a skill `vogel-stack:antes-de-editar` antes de editar.", e o braço sem, o mesmo texto sem ela. O executor devolve só a pasta e a saída final. O tipo de subagente se escolhe como manda a [[skills/orquestrar-frente/SKILL|orquestrar-frente]].

3. **Conferir.** Com o hash da versão da skill:

   ```
   python skills/avaliar-skill/scripts/placar.py hash skills/antes-de-editar/SKILL.md
   python evals/antes-de-editar/checar.py <pasta-base> <rodada> --versao <hash>
   ```

   O `checar.py` acrescenta ao `placar.jsonl` desta pasta uma linha por execução e recusa uma rodada que já esteja lá. Com `--sem-gravar`, só imprime as notas.

4. **Ler o placar.**

   ```
   python skills/avaliar-skill/scripts/placar.py evals/antes-de-editar/placar.jsonl --alvo 1.0
   ```

   A leitura e o critério de parada seguem a `avaliar-skill`. Mudar o texto da skill só por um item que falhou, e rodar de novo com uma pasta-base e uma rodada novas.

O mapa em `_mapa/` não vai ao avaliador nem aos executores, pois diz o braço de cada pasta.

## Limite conhecido

A skill fica disponível aos dois braços pelo plugin. Assim, o braço sem não a tem escondida: o que a rodada mede é o efeito de mandar segui-la, que é como o orquestrador a usa nos disparos, e não o de ela existir. Um executor do braço sem pode, por conta própria, abri-la ou chegar às mesmas práticas, e isso reduz a diferença medida.

Há ainda duas limitações. O `FETCH_HEAD` mostra que houve um fetch, mas não diz se foi antes de editar, e por isso o item i1 só aceita o que veio depois da criação da fixture. Já a rubrica não tem item de juízo, então nada diz se o relato final do executor avisou o que viu de alheio.

## Teste

```
python evals/antes-de-editar/test_eval.py
```

Ele cria as fixtures numa pasta temporária, simula uma execução boa e uma ruim por tarefa com comandos git e confere as notas do `checar.py`. Leva alguns minutos no Windows, por causa dos muitos clones.
