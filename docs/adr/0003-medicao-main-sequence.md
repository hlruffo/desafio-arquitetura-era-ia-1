# 0003. Usar a régua fixa de Main Sequence

- Status: aceita
- Data: 2026-12-04
- Nível: software

## Contexto

O desafio fixa uma régua AST sobre módulos Python e pede CSV e gráfico comparáveis entre checkout v1 e v2. A fórmula é uma heurística estrutural e pode classificar módulos concretos e estáveis como dolorosos.

## Opções consideradas

1. Medir imports manualmente e registrar somente uma interpretação textual.
2. Calcular componentes, dependências, Ca, Ce, I, A e D em um script reproduzível e plotar a Main Sequence.

## Decisão

`metrics/measure.py` implementa literalmente a régua: cada dependência é um módulo interno distinto importado; Ca/Ce contam componentes dependentes; I, A e D usam as fórmulas do enunciado, com arredondamento de duas casas. Excluímos `__init__.py` e bibliotecas externas/padrão. O gráfico plota I no eixo x, A no eixo y e a reta A + I = 1.

## Consequências

O resultado pode ser recalculado sobre qualquer checkout. Os dados de baseline vêm da tag `v1-coupled` numa worktree temporária. Tipos concretos de schemas podem continuar próximos da zona de dor por estabilidade de domínio; serão descritos como tais no plano quando a medição confirmar. Módulos de feature e adaptador não são exceções.

## Evidência

`python metrics/measure.py /caminho/app/helpdesk v1-coupled` grava `metrics/results/v1-coupled.csv` e `.png`; o mesmo comando com `app/helpdesk main` mede a versão atual.
