# 0006. Tentar destino equivalente e limitar acesso no gateway

- Status: aceita
- Data: 2026-12-04
- Nível: software

## Contexto

O gateway precisa absorver falhas transitórias e indisponibilidade de um provider, rejeitar chaves sem budget e chamadas além do rate permitido antes de acessar o provider. Não se adiciona banco ou serviço auxiliar.

## Opções consideradas

1. Retentar apenas o provider primário e devolver seu erro.
2. Fazer retry limitado no destino primário, tentar um `large` equivalente no outro provider e, em algumas features, tentar `mini` após os dois `large` falharem.
3. Deixar retry e fallback em cada módulo de feature.

## Decisão

`gateway/gateway/main.py` concentra timeout de 2 s por chamada ao provider para tarefas curtas e 12 s para cada lote `topics`, duas tentativas por destino e backoff de 100 ms (200 ms na segunda tentativa). A ordem e os modelos estão em `gateway/capabilities.json`: primário `large`, equivalente `large` do outro provider e, quando permitido, `mini`. O máximo por destino é duas tentativas; um caminho com primário, fallback técnico e mini pode fazer seis chamadas. O cliente app faz uma tentativa HTTP com timeout de 14 s, sem multiplicar retries. Os lotes de F3 são processados por oito workers dentro do processo da app.

### Política de modelo fraco

| Feature | Mini após falha dos dois large | Evidência do simulador |
|---|---|---|
| F1 classificação | Permitido; resposta 200 se o destino mini estiver disponível, senão 502 | `tasks.classify` retorna os mesmos rótulos em large e mini para texto idêntico |
| F2 sugestão | Permitido; a resposta continua SSE e termina com `end`, senão evento `error` | `tasks.suggest` entrega a mesma categoria, com texto menor no mini (~1.000 vs ~2.400 caracteres) |
| F3 tópicos | Permitido; se o mini responder, job termina em `done` e status aponta com 303 | `tasks.topics` ignora o tamanho do modelo e produz os mesmos agrupamentos, contagens e exemplos em large e mini; mantém todos os lotes e 5.000 tickets |
| F4 extração | Proibido; resposta 502 explícita | `tasks.extract` no mini pode tomar qualquer número de seis dígitos como pedido e perde `product`; a saída alimenta operação automática sem revisão |

### Governança local

Toda chamada recebe `x-gateway-budget-key` e `x-gateway-rate-key`. A identidade `budget-exhausted` representa chave com saldo zero e recebe 402. Uma identidade iniciada por `rate-limit-demo` aceita duas chamadas por janela deslizante de 60 s e rejeita a terceira com 429. A política é determinística e em memória, roda antes do provider e não exige banco. As requisições da app usam `budget-app` e `rate-app`.

No streaming, uma falha HTTP antes do primeiro conteúdo pode seguir para retry/fallback. Depois que bytes foram enviados, não é seguro trocar de destino sem concatenar respostas; um erro midstream é propagado como evento SSE `error`.

## Consequências

Uma falha no provider primário não interrompe features enquanto o outro `large` responde. Estado de rate limit reinicia junto ao gateway e não coordena réplicas; este desafio roda uma instância local. Os identificadores demonstrativos não são uma solução de identidade de produção.

## Evidência

O roteiro de governança documentado no README confirma que o número de `/admin/calls` não muda em respostas 402 e 429. `tests/final/test_final.py` também valida o fallback de F1 e a resposta visível do streaming interrompido.
