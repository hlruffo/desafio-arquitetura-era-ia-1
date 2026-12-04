# 0002. Isolar a fronteira HTTP do gateway

- Status: aceita
- Data: 2026-12-04
- Nível: solução

## Contexto

As features fazem trabalho síncrono e precisam manter o contrato já caracterizado. Na v1, chamadas e parsing estavam espalhados entre módulos de feature e `llm.py`. Um único adaptador HTTP permite trocar a implementação sem levar HTTP para as features.

## Opções consideradas

1. Features importarem diretamente o cliente HTTP.
2. Features dependerem de um `Protocol`, com a composição concreta em `main.py`.

## Decisão

As features recebem o contrato `Gateway` definido em `helpdesk/ports.py`. `main.py` compõe as rotas com `GatewayHTTPClient`, definido em `helpdesk/adapters/gateway.py`. Na versão final, o cliente da app usa timeout explícito de 14 segundos e uma tentativa HTTP. O gateway concentra timeout de 2 segundos por chamada ao provider, duas tentativas por destino e backoff exponencial de 100 ms. Isso evita multiplicar tentativas em camadas e deixa tempo para fallback antes do limite síncrono de 15 segundos.

## Consequências

O ponto de composição conhece o adaptador concreto, mas as features não. A dependência da aplicação é explícita nos parâmetros das operações. O mesmo adaptador implementa geração HTTP e SSE; a app transmite SSE pela borda e o gateway traduz os dois formatos do provider.

## Evidência

`classification.py`, `suggestion.py`, `extraction.py` e `report.py` importam `Gateway` e não importam o adaptador. `main.py` é o único módulo da aplicação que importa `GatewayHTTPClient`.
