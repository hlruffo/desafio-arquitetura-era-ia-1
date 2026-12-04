# 0001. Inverter as chamadas de modelo por capacidade

- Status: aceita; a política final de resiliência e governança está detalhada em [0006](0006-fallback-e-governanca.md)
- Data: 2026-12-04
- Nível: corporativa

## Contexto

Na v1, os módulos das features importam `llm` e `config`, e `llm` instancia SDKs de dois fornecedores com nomes físicos e chaves. Trocar fornecedor ou modelo exige alterar e reconstruir a aplicação. A tag v2 preservou as quatro respostas síncronas; a `main` depois escolheu os fluxos por feature no ADR 0005.

## Opções consideradas

1. Manter SDKs de fornecedor dentro das features.
2. Colocar um serviço gateway local e expor capacidades lógicas à aplicação.

## Decisão

A aplicação solicita `ticket-classification`, `order-extraction`, `reply-suggestion` ou `topic-report` por HTTP ao gateway. Só o gateway mapeia capacidades para modelos físicos e formatos OpenAI Chat Completions ou Anthropic Messages. A chave da aplicação autentica somente no gateway; as chaves `FAKE_*` são injetadas apenas no gateway e no provider fake.

| Capacidade lógica | Destino primário | Fallback técnico |
|---|---|---|
| `ticket-classification` | OpenAI `gpt-fake-large` | Anthropic `claude-fake-large` |
| `order-extraction` | OpenAI `gpt-fake-large` | Anthropic `claude-fake-large` |
| `reply-suggestion` | Anthropic `claude-fake-large` | OpenAI `gpt-fake-large` |
| `topic-report` | Anthropic `claude-fake-large` | OpenAI `gpt-fake-large` |

## Consequências

A troca de modelo fica em `gateway/capabilities.json` e requer reiniciar somente `gateway`. O gateway passa a ser um serviço operacional adicional. Na evolução final, retries, destinos equivalentes, política de mini e limites demonstrativos são aplicados no gateway; a decisão e os limites ficam em ADR 0006.

## Evidência

`docker compose config` mostra `FAKE_*` somente em `provider-fake` e `gateway`; `grep -R -E 'gpt-fake|claude-fake|FAKE_OPENAI_KEY|FAKE_ANTHROPIC_KEY' app/` não encontra ocorrências. `GET /admin/calls` mostra os modelos `large` configurados após as quatro rotas.
