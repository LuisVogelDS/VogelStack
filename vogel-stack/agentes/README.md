# Modelos de subagente

Oito definições de subagente do Claude Code, prontas para copiar. Cada arquivo vai para `~/.claude/agents/` (vale em todo projeto da máquina) ou para `.claude/agents/` do repositório (vale só nele). A regra de quando usar cada tipo, com o porquê, está na [[operacao-agentes|Operação de Agentes]] (§2.3, "Tipo de trabalho define modelo e esforço") e a skill `orquestrar-frente` a aplica no plano. Aqui ficam só os moldes, para a regra não se afastar do que roda.

| Tipo | Para quê | Modelo e esforço |
|---|---|---|
| `executor` | implementar o que já tem plano ou padrão a seguir (feature, tela, módulo, teste) | sonnet, médio |
| `corretor` | corrigir na raiz uma falha que já está à mão (bateria, teste ou build reprovado) | sonnet, alto |
| `leitor` | levantamento só de leitura, com conclusão curta e `arquivo:linha` | haiku, médio, sem edição |
| `mecanico` | trabalho mecânico sem decisão (changelog, quadro, renomear, conferir lista) | haiku, baixo |
| `especialista` | domínio difícil ou depuração que já falhou (física, câmera, concorrência) | opus, médio |
| `arquiteto` | planejar antes de mudança que atravessa camadas, devolvendo o plano e não o código | opus, alto, sem edição |
| `validador` | conferir uma lista de validações pronta e devolver um laudo curto | haiku, médio, sem edição |
| `revisor` | ler o diff contra o pedido, com contexto limpo, e procurar defeito de correção antes de integrar | opus, alto, sem edição, porque nenhum teste prova o julgamento dele |

O roteamento de modelo mora na definição do agente (campos `model` e `effort` do cabeçalho), e não num hook nem no prompt de quem delega. Trocar o modelo de um tipo é editar o arquivo dele, e o plano ainda pode discordar do padrão de um item, com o motivo na descrição. Os campos `tools` e `disallowedTools` fecham o que cada tipo pode fazer: leitor, arquiteto, validador e revisor não editam, o validador não passa de 30 turnos e o revisor, de 40.

Os três que antecedem ou conferem uma entrega se distinguem pelo que recebem. O arquiteto vem antes de implementar e devolve o plano. O revisor vem depois, em mudança que não é trivial, e lê o pedido e o diff sem a conclusão de quem fez, atrás de defeito de correção. Já o validador só confere uma lista pronta, quando o risco justifica, e devolve um laudo.

Todos os tipos fecham o relato nas mesmas seções (`## Resolveu`, `## Falhou`, `## Falta`, `## Fora da máquina`, `## Pergunta ao dono` e `## Prova`), que a skill `orquestrar-frente` descreve no §5 e confere contra o bloco `<contrato>` do disparo. Os que só leem registram `Commit: nenhum` na prova.

Todos os tipos levam a mesma regra de busca: arquivo e texto se procuram com Glob e Grep ou `git grep`, sempre com o caminho do projeto, e nunca com `find /`, `grep -r` ou `dir /s` a partir da raiz do disco, nem em segundo plano, porque uma busca assim já travou a máquina por meia hora.

Os modelos não trazem ferramenta específica de um ambiente (um MCP de navegador, por exemplo). Quem precisar dela acrescenta o nome à linha `tools` da sua cópia. Depois de copiar, vale ajustar a `description`, porque é ela que o Claude lê para decidir quando delegar a cada tipo.
