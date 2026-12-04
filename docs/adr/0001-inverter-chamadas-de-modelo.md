# 0001. Inverter as chamadas de modelo por capacidade

- Status: aceita
- Data: 2026-12-04
- Nível: corporativa

## Contexto

Na v1, os módulos das features importam `llm` e `config`, e `llm` instancia SDKs de dois fornecedores com nomes físicos e chaves. Trocar fornecedor ou modelo exige alterar e reconstruir a aplicação. O contrato externo desta fase exige preservar as quatro respostas síncronas.

## Opções consideradas

1. Manter SDKs de fornecedor dentro das features.
2. Colocar um serviço gateway local e expor capacidades lógicas à aplicação.

## Decisão

A aplicação solicita `ticket-classification`, `order-extraction`, `reply-suggestion` ou `topic-report` por HTTP ao gateway. Só o gateway mapeia capacidades para modelos físicos e formatos OpenAI Chat Completions ou Anthropic Messages. A chave da aplicação autentica somente no gateway; as chaves `FAKE_*` são injetadas apenas no gateway e no provider fake.

## Consequências

A troca de modelo fica em `gateway/capabilities.json` e requer reiniciar somente `gateway`. O gateway passa a ser um serviço operacional adicional. Resiliência nesta fase é limitada a timeout explícito e duas tentativas no cliente e no gateway; fallback, orçamento e limites por cliente permanecem fora do escopo desta fase.

## Evidência

`docker compose config` mostra `FAKE_*` somente em `provider-fake` e `gateway`; `grep -R -E 'gpt-fake|claude-fake|FAKE_OPENAI_KEY|FAKE_ANTHROPIC_KEY' app/` não encontra ocorrências. `GET /admin/calls` mostra os modelos `large` configurados após as quatro rotas.
