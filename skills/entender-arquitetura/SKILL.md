---
name: entender-arquitetura
description: Responde pergunta de arquitetura que não cabe numa leitura, com exploradores de leitura em paralelo e um sintetizador que confere no código. Use para "como funciona X", "por que Y está assim", "onde mora Z", para a entrada num projeto novo e, com crítica, para avaliar uma decisão de desenho. Não use quando a resposta cabe em uma ou duas leituras de arquivo, nem para editar código.
---

# Entender arquitetura

Pergunta que atravessa vários módulos costuma ser respondida por quem leu um pedaço e preencheu o resto com suposição. Assim, a leitura se divide entre exploradores que só levantam fatos, e a prosa fica com um único autor que confere o que eles trouxeram.

## Quando abrir exploradores

Abra quando a resposta depende de ao menos três áreas do código, quando o projeto é novo para quem pergunta ou quando a explicação vai orientar uma decisão. Se uma ou duas leituras bastam, leia e responda: exploradores custam cota e só compensam diante de dúvida real.

## Exploradores

De dois a quatro, todos só de leitura, em paralelo. Cada um recebe um ângulo diferente (por exemplo o fluxo de dados, as fronteiras e os contratos, o que os testes revelam), e os ângulos se sobrepõem de propósito: o que aparece em dois relatos é mais confiável, e o que um deles viu sozinho merece conferência.

O explorador coleta fatos, e não prosa. Ele parte do ponto de entrada, segue o fluxo, anota as abstrações centrais e as fronteiras, e registra o que não é óbvio. Devolve sempre estes blocos:

- Componentes encontrados
- Fluxo
- Arquivos lidos
- Fronteiras
- Coisas não óbvias
- Perguntas em aberto

"Não consegui determinar como X se liga a Y" vale mais do que uma ligação inventada, e é para isso que existe o último bloco. Cada afirmação leva arquivo e linha.

## Sintetizador

Um só agente recebe os relatos, abre o código para resolver contradições e escreve a resposta: visão geral em um ou dois parágrafos, conceitos-chave, como funciona (a parte mais longa, em prosa, com nomes de arquivo e de função), onde as coisas moram e armadilhas. Ele diz "o `ServicoX` chama `Fluxo.iniciar()`", e não "o serviço delega ao fluxo". Lacuna apontada pelos exploradores e não resolvida vai para o texto como lacuna. O orquestrador entrega esse texto como está, sem reescrevê-lo.

## Crítica, quando a pergunta é sobre uma decisão

Para "este desenho é bom?", acrescente de dois a três críticos independentes, de preferência de modelos diferentes, com a rubrica abaixo. Cada achado traz severidade (alta, média ou baixa), evidência no código e o que mudaria; crítica vazia é resultado válido, e tradeoff intencional e declarado não se penaliza.

O líder classifica cada achado em uma de quatro caixas:

- **agir**: erro comprovado ou risco alto, que vira tarefa;
- **considerar**: plausível, mas depende de uma escolha do dono;
- **anotado**: verdadeiro e de pouco peso, que fica registrado;
- **descartado**: sem evidência, fora do escopo ou já contemplado, com o motivo em uma linha.

Só os achados em "agir" e "considerar" chegam ao dono.
