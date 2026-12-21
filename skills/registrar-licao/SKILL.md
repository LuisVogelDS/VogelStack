---
name: registrar-licao
description: Transforma um erro repetido em melhoria permanente do sistema, e não só em correção do caso. Use quando o usuário corrigir o agente pela segunda vez na mesma coisa, quando um teste, hook ou build falhar pelo mesmo motivo de antes, ou quando o usuário disser "anota isso", "isso de novo" ou "não esquece".
---

# Registrar lição

Corrigir o caso não basta: a mesma falha volta na próxima sessão, na outra máquina ou na mão de outra pessoa do time. Conserte o caso e depois conserte o sistema, com a menor mudança que pegue a falha.

## Passos

1. **Uma frase.** Escreva a lição como regra verificável ("nunca envolver a fila Unity em timeout"), e não como história.
2. **Já está registrada?** Procure em `CLAUDE.md`/`AGENTS.md` do repo, skills do plugin e do repo, hooks e memória. Se estava, descubra por que não pegou: no lugar errado (só em outro repo), longe do ponto de uso, vaga, ou instrução onde precisava de garantia.
3. **Isto vira estrutura?** É a primeira pergunta, antes de escrever qualquer texto: script, hook, teste, lint ou campo no sistema pegam a falha sem depender de alguém ler a regra. Só se a resposta for não, escolha o mecanismo de texto pela tabela de `vogel-stack/mecanismos.md`: fato do repo vai para o `CLAUDE.md`/`AGENTS.md`; procedimento que se repete vira passo de skill; "toda vez, sem exceção" vira hook; regra sobre o conteúdo do repo (texto, arquivo, link) vira checador no CI, provado com o defeito plantado.
4. **Aplique a mudança mínima.** Uma linha no `CLAUDE.md` do repo, um passo numa skill existente, ou um arquivo novo. **Hook e skill nova são propostos ao usuário antes de criar**: diga o gatilho, o mecanismo e o motivo em poucas linhas e espere o sim. Linha de regra, passo em skill existente e checador com a sua prova podem ir direto. Com o dono ausente (rodada noturna), a proposta vai ao quadro do repo como item que aguarda o dono, com gatilho, mecanismo e motivo, e a sessão segue sem criar e sem esperar.
5. **Registre no repo certo.** Fato de um projeto fica no repo dele; o que serve a vários repos fica no plugin `vogel-stack`. Commite segundo a regra do `CLAUDE.md` global do usuário, se houver, que diz quando o commit pode ser sozinho (repo pessoal) e quando só sob pedido (repo de terceiros, com código de ticket na mensagem).
6. **Grave no registro de lições da instalação, se houver um.** Acrescente uma linha `{data, repo, licao, mecanismo, caminho}`, em que `mecanismo` diz o que passou a pegar a falha e `caminho` aponta o arquivo que mudou. O registro mora na instalação do usuário, e não neste plugin, e serve de insumo à revisão periódica (`vogel-stack/mecanismos.md`). Sem registro, o passo se pula.
7. **Nunca só na auto-memória.** Ela é local da máquina; a outra máquina e os colegas não a veem. Memória fica para preferência pessoal que não afeta o repo. Antes de gravar qualquer memória, o teste de durabilidade: "eu poria isto no prompt de outra tarefa?" Se não, o texto vai para o plano, a skill, os pedidos ou o backlog, e não para a memória. Numa pasta de memória com índice gerado (`ferramentas/memoria/indice_memoria.py`), grave o título e o gancho no próprio arquivo, em `metadata.titulo` e `metadata.gancho`, e o `MEMORY.md` se regenera sozinho; as cópias do estado anterior ficam em `memory-arquivo/AAAA-MM-DD/`, ao lado da pasta de memória.

## Exemplo

A regra "nunca envolver a fila Unity em timeout" existia só no `CLAUDE.md` de um jogo Unity, e foi violada 130 vezes em outros jogos, que não carregam aquele arquivo. Era regra mecânica, de "toda vez, sem exceção", e por isso virou hook de plugin, que vale em todo repo.

Referência: `vogel-stack/mecanismos.md`.
