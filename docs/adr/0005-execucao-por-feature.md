# 0005. Escolher o fluxo pelo contrato de cada feature

- Status: aceita
- Data: 2026-12-04
- Nível: solução

## Contexto

O contrato da classificação exige confirmação imediata; sugestão é texto longo que o atendente consome enquanto chega; o relatório mensal cobre 5.000 tickets e o solicitante não fica esperando; extração alimenta automação sem revisão humana. A borda encerra silêncio por 30 s.

## Opções consideradas

1. Manter as quatro respostas síncronas.
2. Adotar streaming e/ou Async Request-Reply conforme o consumidor e o tempo de geração.

## Decisão

Um único ADR registra as quatro escolhas:

### F1 — classificação: síncrona

Alguém está esperando agora? Sim, o cliente aguarda a abertura do ticket. Cabe no orçamento? O resultado é curto e o modelo large normal conclui abaixo de 3 s. É consumível aos poucos? Não, os dois campos formam a confirmação. A rota mantém resposta JSON completa e timeout explícito.

### F2 — sugestão: streaming SSE

Alguém está esperando agora? Sim, o atendente está na tela. Cabe a saída completa no orçamento? O texto large tem cerca de 2.400 caracteres e leva muitos segundos. É consumível aos poucos? Sim, o atendente lê e edita enquanto a resposta chega. A borda recebe o primeiro chunk e a rota emite `end` ou `error` dentro do SSE.

### F3 — relatório: Async Request-Reply

Alguém está esperando agora? Não. Cabe no orçamento? O mês requer 34 lotes de até 150 tickets e não deve prender a conexão. É consumível aos poucos? Não, o painel precisa do relatório completo. Um `ThreadPoolExecutor` dentro de `app` processa a tarefa; até oito lotes rodam em paralelo. O estado fica em memória, o POST responde 202 e o status aponta com 303 ao resultado completo.

### F4 — extração: síncrona

Alguém está esperando agora? O chamador precisa do resultado para automatizar uma troca. Cabe no orçamento? A saída é curta, mas deve ter limites explícitos. É consumível aos poucos? Não, campos parciais não podem iniciar uma automação. Mantém JSON síncrono, timeout explícito e fallback técnico; sem modelo large, falha visivelmente.

## Consequências

F2 mantém a conexão aberta durante a geração e F3 não sobrevive a reinício do processo, limitações aceitas no escopo. Nenhum serviço de fila ou banco foi adicionado.

## Evidência

`tests/final/test_final.py` mede F1, primeiro chunk de F2, evento de erro e aceitação/resultado/falha de F3 pela borda. O pedido do relatório retorna 202 com `Location` e `Retry-After`; a conclusão retorna 303 e o corpo final informa 5.000 tickets.
