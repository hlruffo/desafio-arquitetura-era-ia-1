# Plano de refatoração: v1-coupled para v2-decoupled

## Alvo e critério de pronto

Preservar as quatro rotas síncronas e seus corpos de resposta, retirar SDKs, nomes físicos e chaves de provider da aplicação, e fazer cada feature depender de um contrato lógico de gateway. O trabalho está pronto quando a caracterização original passa sem alteração, `app/` não contém referências a provider/modelo físico ou `FAKE_*`, só `main.py` conhece o adaptador HTTP, e o gateway traduz cada capacidade para o formato e modelo `large` configurados.

Componentes e estratégia:

| Componente | Estratégia | Critério observável |
|---|---|---|
| `classification`, `suggestion`, `extraction`, `report` | Inverter a dependência para `ports.Gateway`; receber a porta como parâmetro | Nenhum módulo de feature importa o adaptador; contrato e caracterização preservados |
| `ports` | Adicionar abstração estreita com `typing.Protocol` | A=1, features dependem da abstração |
| `adapters.gateway` | Compor o cliente HTTP concreto em uma única fronteira | Um único cliente em `app/`; timeout e tentativas limitadas explícitos |
| `main` | Compor as operações com o adaptador | Único ponto que importa `GatewayHTTPClient` |
| `config` | Remover mapeamentos físicos e credenciais; manter URL, chave e nomes lógicos | Sem ocorrência de chaves `FAKE_*` nem nomes de modelos físicos |
| `schemas`, `tickets` | Preservar objetos e leitura de dados concretos, sem herança artificial | Não adicionar abstrações por motivo exclusivo da métrica |

Critério quantitativo: comparar os mesmos componentes com a régua fixa de `metrics/measure.py`, inspecionar os componentes em zona de dor (A < 0,5, I < 0,5, D ≥ 0,5) e tratar módulos concretos e estáveis de domínio/configuração como exceção somente com justificativa. Features e cliente HTTP não são exceções.

## Piloto e revisão

O piloto foi feito primeiro em `classification`: substituí a chamada de SDK por `Gateway.generate("ticket-classification", ...)`, com a composição ainda fora da feature. Antes, a linha `classification` da medição v1 tinha Ca=1, Ce=3, I=0,75, A=0, D=0,25. Depois do piloto, a linha continuou Ca=1, Ce=3, I=0,75, A=0, D=0,25: a dependência foi invertida de `llm` concreto para `ports.Gateway`, mas o número de módulos internos importados permaneceu três. A métrica da feature, isoladamente, não premiou a direção arquitetural; a inspeção do grafo e a saída do adaptador mostraram a separação. A linha `llm` v1 (Ca=4, Ce=1, I=0,20, A=0, D=0,80) desapareceu ao remover essa fronteira acoplada.

Revisão após o piloto: o plano inicial considerava uma porta por operação de feature. Como as quatro operações precisam apenas da mesma chamada `generate(capability, task, content)`, a revisão adotou uma única `Gateway` Protocol. Evita quatro abstrações redundantes e ainda deixa o cliente concreto em um módulo isolado. Também ficou explícito que o resultado por feature pode permanecer na zona de dor matemática sem indicar acoplamento ao provider; `schemas` e `config` são tipos/valores concretos estáveis e estão declarados como exceções no ADR da métrica.

## Handoff e aceite

Handoff executado pelo agente Codex nesta sessão. Instruções fornecidas ao agente: ler `README.md` e `provider-fake/README.md`; preservar `provider-fake/`, `edge/`, `data/` e `tests/characterization/test_api.py`; refatorar a app Python existente; usar somente capacidades lógicas e `GATEWAY_API_KEY`; configurar formatos OpenAI e Anthropic no gateway; manter todos os modelos em `large`; medir v1 em checkout temporário e v2 com a mesma régua.

Aceite do resultado pelo próprio executor/revisor: (1) revisão de imports e busca por nomes físicos/segredos em `app/`; (2) `docker compose config` e inspeção de `docker compose exec app env`; (3) execução das quatro rotas de caracterização contra a borda; (4) conferência de `/admin/calls` para provider, modelo e tarefa; (5) comparação de CSVs v1/v2 gerados pelo mesmo script e `git diff --check`. Nenhuma mudança foi feita no teste de caracterização.

## Resultado medido

Baseline calculada pelo script desta branch sobre uma worktree temporária da tag `v1-coupled`; v2 calculada diretamente sobre `app/helpdesk/` atual:

| Componente | v1 (Ca, Ce, I, A, D) | v2 (Ca, Ce, I, A, D) |
|---|---|---|
| `llm` / `adapters.gateway` | `4, 1, 0.20, 0.00, 0.80` / removido | `1, 1, 0.50, 0.00, 0.50` |
| `ports` | — | `4, 0, 0.00, 1.00, 0.00` |
| `main` | `0, 5, 1.00, 0.00, 0.00` | `0, 6, 1.00, 0.00, 0.00` |
| `classification` | `1, 3, 0.75, 0.00, 0.25` | `1, 3, 0.75, 0.00, 0.25` |
| `suggestion` | `1, 3, 0.75, 0.00, 0.25` | `1, 3, 0.75, 0.00, 0.25` |
| `extraction` | `1, 3, 0.75, 0.00, 0.25` | `1, 3, 0.75, 0.00, 0.25` |
| `report` | `1, 4, 0.80, 0.00, 0.20` | `1, 4, 0.80, 0.00, 0.20` |

Os módulos `config` e `schemas` estão na zona de dor pela régua nos dois estados (`A=0`, `I=0`, `D=1`); são configuração e objetos de valor concretos, respectivamente, e mudam por razões de produto/configuração, não como abstrações voláteis de provider. `tickets` também é implementação concreta pequena; sua I=0,50 não entra na definição estrita da zona de dor. Nenhum componente de feature nem o adaptador é declarado exceção. A mudança principal visível no grafo é substituir a fronteira `llm` dependida pelas quatro features por uma porta abstrata dependida pelas features e um adaptador concreto usado pelo ponto de composição.

Arquivos de prova: `metrics/results/v1-coupled.csv`, `v1-coupled.png`, `v2-decoupled.csv` e `v2-decoupled.png`.
