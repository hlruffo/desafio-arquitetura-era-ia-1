# 0004. Pilotar a inversão na classificação antes de escalar

- Status: aceita
- Data: 2026-12-04
- Nível: solução

## Contexto

Uma mudança simultânea em quatro features e em dois formatos de provider teria um raio de falha grande. A classificação tem resposta curta e determinística, então é um primeiro corte pequeno para experimentar o contrato lógico e a medição.

## Opções consideradas

1. Refatorar todas as features de uma só vez.
2. Pilotar a classificação, revisar a estrutura e então propagar o padrão às outras features.

## Decisão

O piloto substituiu a chamada direta de classificação pelo `Gateway` e pela capacidade lógica `ticket-classification`; a implementação foi então aplicada às outras três features. O agente recebeu os READMEs, o contrato das rotas, a restrição de preservar o teste de caracterização e os diretórios protegidos, a régua de métrica e o requisito de dois formatos no gateway. A avaliação usou a métrica, revisão dos imports e execução HTTP da caracterização. O teste original permaneceu byte a byte igual.

## Consequências

A separação foi verificada no grafo completo após o piloto. A revisão do plano removeu a proposta inicial de extrair uma porta por feature: a medição e o contrato uniforme mostraram que um único `Gateway` era suficiente e reduzia abstrações redundantes. A evolução foi mantida síncrona nesta fase.

## Evidência

`docs/refactoring-plan.md` registra o handoff e as medições do piloto antes/depois. Os CSVs de v1 e v2 foram produzidos pelo mesmo script; `tests/characterization/test_api.py` não foi alterado.
