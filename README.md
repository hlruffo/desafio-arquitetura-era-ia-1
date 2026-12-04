# Helpdesk com gateway local de IA

## Visão geral

A branch `main` evolui a aplicação Python original sem alterar o provider fake, a borda nginx ou os dados. `app/` conhece somente capacidades lógicas; `gateway/` traduz essas capacidades para os formatos OpenAI e Anthropic e guarda as credenciais de provider. Em falha transitória, o gateway faz até duas tentativas por destino e tenta o modelo `large` equivalente do outro provider. F1, F2 e F3 podem usar `mini` quando os dois `large` falham; F3 e F4 falham explicitamente se nenhum destino configurado responder.

F1 e F4 respondem JSON de forma síncrona com limite de tempo. F2 transmite SSE pela borda. F3 aceita o pedido rapidamente e processa os 5.000 tickets em uma thread da própria app, sem fila ou banco externo. A governança demonstrativa usa cabeçalhos e estado em memória no gateway.

## Diagnóstico da v1

Reproduzi a tag `v1-coupled` em um Compose isolado, com a borda em `localhost:18000` e o provider em `localhost:18090` para não conflitar com a `main`. O serviço da aplicação continuou usando os mesmos nomes internos do Compose.

| Dor | Comando e observação registrados | Causa na v1 |
|---|---|---|
| Relatório do mês não chega | `curl -sS -w '\nHTTP %{http_code} em %{time_total}s\n' -X POST localhost:18000/reports/topics -H 'Content-Type: application/json' -d '{"start":"2026-08-01","end":"2026-08-31"}'` respondeu `504` em 30,033 s. `/admin/calls?last=5000` mostrou 4 chamadas por volta de 31 s e 10 chamadas cerca de 20 s depois; uma ainda estava ativa (`duration_ms: null`), provando que o processamento seguiu após o 504. | `app/helpdesk/report.py` processa sequencialmente os lotes de 150 na mesma requisição. `edge/nginx.conf` encerra uma conexão sem bytes após 30 s. |
| Sugestão deixa a tela parada | `curl -sS -w '\nHTTP %{http_code} em %{time_total}s\n' -X POST localhost:18000/tickets/reply-suggestion -H 'Content-Type: application/json' -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'` respondeu `200` em 16,017 s com corpo de 2.606 bytes; o JSON chegou completo no fim, sem primeiro chunk progressivo. | `app/helpdesk/main.py` responde JSON depois que `suggestion.suggest` conclui; `app/helpdesk/suggestion.py` acumula a resposta do SDK. |
| Falha de um provider derruba features | `curl -sS -X POST localhost:18090/admin/failures -H 'Content-Type: application/json' -d '{"provider":"openai","mode":"error_500"}'`, seguido de `curl -sS -w '\nHTTP %{http_code} em %{time_total}s\n' -X POST localhost:18000/tickets/classification -H 'Content-Type: application/json' -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'`: respondeu `500` em 1,401 s. `curl -s localhost:18090/admin/calls?last=10` mostra as tentativas OpenAI. A sugestão usa Anthropic conforme `config.py` e não compartilha esse destino. | `app/helpdesk/config.py` escolhe providers distintos e `app/helpdesk/llm.py` os chama sem fallback entre eles. Os retries padrão do SDK não trocam o provider. |
| Trocar modelo pede alteração e rebuild | `git show v1-coupled:app/helpdesk/config.py` exibe os quatro nomes físicos como constantes; `git show v1-coupled:app/helpdesk/classification.py` mostra o uso dessa configuração. Um modelo diferente na app exige alterar o fonte e reconstruir a imagem `app`. | Os nomes físicos vivem em `app/helpdesk/config.py` e são consumidos pelas features por meio de `app/helpdesk/llm.py`. |

Os quatro itens foram executados ou inspecionados na tag em uma worktree isolada. Os três primeiros têm status e tempos observados na tabela; a troca de modelo foi confirmada na configuração versionada e no fluxo de build da imagem. Os comandos usam as portas 18000/18090 da reprodução isolada; no Compose normal são 8000/8090.

## Como rodar

```sh
cp .env.example .env
docker compose up -d --build --wait
curl -i localhost:8000/health
python -m unittest discover -s tests/final -v
```

O teste final é black-box e acessa a borda, o gateway publicado na porta 8091 e os endpoints administrativos do provider fake. A caracterização histórica em `tests/characterization/` permanece intocada e corresponde ao contrato das tags `v1-coupled` e `v2-decoupled`; a `main` usa `tests/final/` porque F2 e F3 evoluíram seus contratos.

Para medir qualquer revisão da app, instale `metrics/requirements.txt` e execute o mesmo script:

```sh
pip install -r metrics/requirements.txt
python metrics/measure.py app/helpdesk main
git worktree add --detach /tmp/origin-v1-coupled v1-coupled
python metrics/measure.py /tmp/origin-v1-coupled/app/helpdesk v1-coupled
git worktree add --detach /tmp/origin-v2-decoupled v2-decoupled
python metrics/measure.py /tmp/origin-v2-decoupled/app/helpdesk v2-decoupled
```

Cada chamada grava `metrics/results/<nome>.csv` e `.png`. O CSV usa o cabeçalho exato `component,ca,ce,i,a,d`.

## Métrica

O script conta imports entre módulos da aplicação, classes que herdam de `Protocol`/`ABC`, e aplica `I = Ce/(Ce+Ca)` e `D = |A+I-1|`. O gráfico posiciona I no eixo horizontal e A no vertical, com a Main Sequence `A + I = 1`.

Na v1, `llm` fica na zona de dor (Ca=4, Ce=1, I=0,20, A=0, D=0,80), enquanto as features importam a implementação concreta. Na v2 e na `main`, `llm` desaparece e a chamada fica concentrada em `adapters.gateway` (Ca=1, Ce=1, I=0,50, A=0, D=0,50); as features passam a depender de `ports.Gateway` (Ca=4, Ce=0, I=0, A=1, D=0). A `main` compõe um fluxo assíncrono e outro de streaming sem espalhar o cliente HTTP.

As únicas exceções da `main` na zona de dor são `config` e `schemas`: são valores de configuração e tipos de contrato concretos, sem comportamento variável de provider. A regra não é aplicada a `adapters.gateway`, `classification`, `suggestion`, `extraction` ou `report`. As exceções e a interpretação da heurística estão em [ADR 0003](docs/adr/0003-medicao-main-sequence.md).

## Tabela de capacidades

Cada destino recebe no máximo duas tentativas, com timeout de 2 s por chamada ao provider e backoff de 100 ms. Para lotes `topics`, o timeout do provider é 12 s para cobrir a geração do resumo. O cliente app faz uma chamada ao gateway com timeout de 14 s; a política de retry e fallback fica no gateway.

| Capacidade lógica | Feature | Primário | Fallback técnico equivalente | Mini após os dois large | Tentativas máximas por destino |
|---|---|---|---|---|---:|
| `ticket-classification` | F1 | OpenAI `gpt-fake-large` | Anthropic `claude-fake-large` | OpenAI `gpt-fake-mini` | 2 |
| `reply-suggestion` | F2 | Anthropic `claude-fake-large` | OpenAI `gpt-fake-large` | Anthropic `claude-fake-mini` | 2 |
| `topic-report` | F3 | Anthropic `claude-fake-large` | OpenAI `gpt-fake-large` | Anthropic `claude-fake-mini` | 2 |
| `order-extraction` | F4 | OpenAI `gpt-fake-large` | Anthropic `claude-fake-large` | Não permitido | 2 |

Trocar modelo físico significa alterar somente `gateway/capabilities.json` e reiniciar `gateway`; nenhum módulo de `app/` contém nome físico de modelo ou chave de provider.

## Tabela de fallback final

Aplica-se quando ambos os modelos `large` configurados falham. Uma falha de provider inteira também pode indisponibilizar o `mini` hospedado pelo mesmo provider.

| Feature | Resposta final se mini estiver disponível | Se todos os destinos também falharem |
|---|---|---|
| F1 | `200` com classificação mini; a tarefa é curta e o fake produz os mesmos campos e valores de classificação | Erro explícito `502` |
| F2 | SSE com texto mini e evento `end` | SSE com evento `error`; se a falha ocorrer após chunks, não troca de destino no meio da resposta |
| F3 | Mini permitido, com os mesmos agrupamentos/contagens no simulador; status do job termina em `done` e responde 303 para o resultado com 5.000 tickets | Status do job `failed` com motivo quando também não há mini disponível, em até 60 s |
| F4 | Não usa mini; não inicia automação com extração degradada | Erro explícito `502` |

## Fluxos e comandos pela borda

### F1 — síncrona, classificação

```sh
curl -i -X POST localhost:8000/tickets/classification -H 'Content-Type: application/json' \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

Com provider normal, recebe JSON completo em até 3 s. Timeout do provider e fallback são limitados; a borda não recebe chamada sem resposta por 30 s.

### F2 — SSE, sugestão

```sh
curl -N -X POST localhost:8000/tickets/reply-suggestion -H 'Content-Type: application/json' \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

O fluxo contém `data: {"chunk": ...}` até `event: end` e `data: {"ticket_id": ...}`. Se o provider enviar `midstream_error`, a rota termina em `event: error` com a mensagem de interrupção; o status já é 200 por ser SSE.

### F3 — Async Request-Reply, relatório

```sh
curl -i -X POST localhost:8000/reports/topics -H 'Content-Type: application/json' \
  -d '{"start":"2026-08-01","end":"2026-08-31"}'
```

O `202` traz `Location` e `Retry-After`. Consulte a URL de `Location` até o status redirecionar com `303` para o resultado, ou retornar `{"state":"failed","reason":"..."}`. Por exemplo:

```sh
curl -i localhost:8000/reports/topics/status/<job_id>
curl -i localhost:8000/reports/topics/<job_id>
```

O resultado final deve ter `total_tickets: 5000`. O estado é local à app e desaparece se o processo reiniciar.

### F4 — síncrona, extração

```sh
curl -i -X POST localhost:8000/tickets/extraction -H 'Content-Type: application/json' \
  -d '{"ticket_id":"TK-00042","text":"Quero trocar o pedido #605065, fone de ouvido bluetooth"}'
```

A resposta completa alimenta o consumidor. Sem destino `large`, retorna erro explícito em vez de usar a qualidade inferior de extração `mini`.

## Troca de modelo

Edite somente `gateway/capabilities.json`, mantendo a chave lógica e informando o par provider/model, e reinicie apenas o gateway:

```sh
docker compose restart gateway
curl -s -X POST localhost:8000/tickets/classification -H 'Content-Type: application/json' \
  -d '{"ticket_id":"TK-00042","text":"Meu pedido atrasou"}'
curl -s 'localhost:8090/admin/calls?last=1'
```

O registro administrativo mostra o novo modelo físico. A app não precisa ser reconstruída nem reiniciada.

## Roteiro de governança

As políticas demonstrativas são determinísticas e vivem no gateway em memória. Use `GATEWAY_API_KEY` do `.env`; as identidades de teste são `budget-exhausted`, `budget-demo` e qualquer chave iniciada por `rate-limit-demo`.

```sh
curl -s -X POST localhost:8090/admin/reset -H 'Content-Type: application/json' -d '{}'
curl -s 'localhost:8090/admin/calls?last=10'
set -a; . ./.env; set +a
curl -i -X POST localhost:8091/v1/generate -H "Authorization: Bearer $GATEWAY_API_KEY" \
  -H 'x-gateway-budget-key: budget-exhausted' -H 'x-gateway-rate-key: rate-demo' \
  -H 'Content-Type: application/json' -d '{"capability":"ticket-classification","task":"classify","content":"entrega atrasada"}'
curl -s 'localhost:8090/admin/calls?last=10'
```

Essa chamada retorna 402; consulte `/admin/calls` e confirme que continua vazio. Para comprovar o rate limit, execute duas vezes a chamada abaixo em menos de 60 s; a terceira retorna 429:

```sh
RATE_KEY="rate-limit-demo-$(date +%s)"
set -a; . ./.env; set +a
curl -i -X POST localhost:8091/v1/generate -H "Authorization: Bearer $GATEWAY_API_KEY" \
  -H 'x-gateway-budget-key: budget-demo' -H "x-gateway-rate-key: $RATE_KEY" \
  -H 'Content-Type: application/json' -d '{"capability":"ticket-classification","task":"classify","content":"entrega atrasada"}'
curl -i -X POST localhost:8091/v1/generate -H "Authorization: Bearer $GATEWAY_API_KEY" \
  -H 'x-gateway-budget-key: budget-demo' -H "x-gateway-rate-key: $RATE_KEY" \
  -H 'Content-Type: application/json' -d '{"capability":"ticket-classification","task":"classify","content":"entrega atrasada"}'
curl -i -X POST localhost:8091/v1/generate -H "Authorization: Bearer $GATEWAY_API_KEY" \
  -H 'x-gateway-budget-key: budget-demo' -H "x-gateway-rate-key: $RATE_KEY" \
  -H 'Content-Type: application/json' -d '{"capability":"ticket-classification","task":"classify","content":"entrega atrasada"}'
curl -s 'localhost:8090/admin/calls?last=10'
```

Compare o total de registros de `/admin/calls` antes e depois da tentativa recusada: rejeições por budget/rate acontecem no gateway antes do provider. O estado do rate limit é por identidade e expira em 60 s; `POST /admin/reset` só limpa o provider fake, não o rate limit. Use um novo sufixo em `RATE_KEY` ao repetir o roteiro.

## Evidências da execução final

`docker compose up -d --build --wait` terminou com `app`, `gateway`, `provider-fake` e `edge` saudáveis. `python -m unittest discover -s tests/final -v` passou os 8 testes em 106,032 s. A suíte confirma F1 normal <3 s e timeout primário com fallback <15 s; com ambos os modelos `large` em erro, F1, F2 e F3 usam mini e F4 retorna 502. F3 aceitou em <1 s, chegou ao 303 e entregou `total_tickets: 5000`; `/admin/calls` registrou 34 chamadas `topics`. Com os dois providers inteiros em erro, o job chegou a `failed` antes de 60 s. O teste de governança observou 402 e 429 sem incremento de `/admin/calls` para as solicitações recusadas.

Smoke adicional pela borda mediu F1 em 1,141 s, F4 em 1,260 s e o primeiro chunk da F2 em 0,839 s (`text/event-stream`). A troca temporária de F1 para `gpt-fake-mini`, seguida apenas por `docker compose restart gateway`, apareceu com esse modelo em `/admin/calls`; o ID do container `app` permaneceu igual. A configuração foi restaurada e somente o gateway reiniciado.

`sha256sum -c` sobre os arquivos protegidos registrados antes do trabalho retornou `OK` para `provider-fake/`, `edge/`, `data/` e `tests/characterization/`. Os três CSVs e PNGs foram gerados com `metrics/measure.py` sobre as tags e a `main`.

## Mapa de decisões

| ADR | Nível | Decisão |
|---|---|---|
| [0001](docs/adr/0001-inverter-chamadas-de-modelo.md) | corporativa | Centralizar acesso aos providers atrás de capacidades lógicas |
| [0002](docs/adr/0002-inverter-a-fronteira-http.md) | solução | Isolar o cliente HTTP em um adaptador e compor na app |
| [0003](docs/adr/0003-medicao-main-sequence.md) | software | Usar régua fixa e interpretar exceções estáveis |
| [0004](docs/adr/0004-handoff-do-piloto.md) | solução | Registrar o piloto de classificação e handoff |
| [0005](docs/adr/0005-execucao-por-feature.md) | solução | Escolher síncrono, SSE ou assíncrono por feature |
| [0006](docs/adr/0006-fallback-e-governanca.md) | software | Implementar retry, fallback técnico/mini e políticas de acesso |
| [0007](docs/adr/0007-limites-de-uso-de-ia.md) | corporativa | Priorizar privacidade e integridade da automação |
