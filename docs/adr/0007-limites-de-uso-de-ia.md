# 0007. Manter decisões de uso de IA dentro da fronteira privada

- Status: aceita
- Data: 2026-12-04
- Nível: corporativa

## Contexto

Este helpdesk processa conversas de clientes e automatiza troca/devolução. Uma resposta errada na F4 pode movimentar frete e estoque sem revisão humana. O desafio exige execução local reproduzível com provider fake e recusa visível quando não há destino confiável.

## Opções consideradas

1. Permitir que cada serviço escolha e credencie providers externos.
2. Concentrar o acesso a modelos numa fronteira privada, com capacidades aprovadas e falha explícita quando os destinos grandes não estão disponíveis.

## Decisão

Para este fluxo, dados de tickets só cruzam a fronteira do gateway local. O time aceita mini quando a saída mantém a semântica aprovada: classificação produz os mesmos rótulos (F1), sugestão mais curta pode ser revisada pelo atendente (F2), e o agregador de tópicos do fake produz os mesmos dados por lote (F3). A extração F4 não usa mini porque a saída alimenta automação sem revisão. Esta decisão dá prioridade à integridade operacional e privacidade sobre disponibilidade aparente.

## Consequências

O gateway vira um ponto operacional comum, e cada nova capacidade precisa declarar destino equivalente e se aceita qualidade mini. O fake permite executar a política sem credenciais pagas; orçamento/rate de produção exigiriam identidade e contabilização apropriadas.

## Evidência

`gateway/capabilities.json` define destinos por capacidade; ADR 0006 explicita a política mini por feature; os testes finais provocam falha dos providers e verificam resposta ou estado `failed`.
