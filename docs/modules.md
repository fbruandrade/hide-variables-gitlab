# Referência de Módulos

## `main.py`

Ponto de entrada da aplicação. Responsável por:

- Configurar o logger (stdout + arquivo `migration.log`).
- Parsear argumentos de linha de comando.
- Resolver configuração (CLI > variável de ambiente).
- Instanciar `GitLabClient` e `Migrator`.
- Chamar `Migrator.migrate_group_variables()`.

### Argumentos CLI

| Argumento | Env var equivalente | Descrição |
|---|---|---|
| `--group-id` | `GITLAB_GROUP_ID` | ID numérico do grupo raiz |
| `--url` | `GITLAB_URL` | URL base do GitLab (ex.: `https://gitlab.empresa.com`) |
| `--token` | `GITLAB_TOKEN` | Personal Access Token com scope `api` |
| `--ssl-verify` | `GITLAB_VERIFY_SSL` | `True` ou `False` — padrão `True` |

Argumentos CLI têm precedência sobre variáveis de ambiente.

---

## `gitlab_client.py` — `GitLabClient`

Wrapper sobre a biblioteca `python-gitlab`. Centraliza autenticação e supressão de warnings de SSL.

### `__init__(url, token, ssl_verify=True)`

- Aceita `ssl_verify` como string `"false"` ou como booleano.
- Se SSL estiver desabilitado, chama `urllib3.disable_warnings()` para suprimir alertas de certificado inválido.
- Inicializa `self.gl` (instância `gitlab.Gitlab`).

### `get_group(group_id) → Group`

Retorna o objeto de grupo do GitLab pelo ID.

### `list_subgroups(group) → list`

Lista todos os subgrupos diretos de um grupo (paginação completa via `all=True`).

### `list_projects(group) → list`

Lista todos os projetos de um grupo, incluindo subgrupos (`include_subgroups=True`).

> **Nota:** `list_projects` com `include_subgroups=True` retorna projetos de toda a árvore. O `Migrator` usa `group.projects.list(all=True)` (sem `include_subgroups`) para processar apenas projetos diretos do nível atual, evitando duplicação com a travessia recursiva.

---

## `migrator.py` — `Migrator`

Contém toda a lógica de negócio da migração.

### `__init__(client)`

Recebe um `GitLabClient`. Define `self.failed_vars_file = "failed_variables.json"`.

### `is_valid_masked_value(value) → (bool, str)`

Valida se o valor de uma variável pode ser usado no modo `masked_and_hidden` da API GitLab.

Regras:
- Mínimo 8 caracteres.
- Sem espaços, `\n` ou `\r`.
- Apenas caracteres: `[a-zA-Z0-9@_\-:\+\'\{\}\"\,]`

Retorna `(True, "")` se válido ou `(False, "motivo")` se inválido.

> A regex é permissiva com alguns caracteres especiais (`{`, `}`, `'`) porque a UI do GitLab aceita esses valores em variáveis `masked`. Porém, a API pode rejeitar os mesmos para o modo `hidden`. A validação local é uma pré-triagem; a API GitLab dá a palavra final.

### `migrate_group_variables(group_id)`

Ponto de entrada da migração. Fluxo:

1. Busca o grupo pelo ID.
2. Chama `_process_variables(group)`.
3. Lista subgrupos e chama `migrate_group_variables()` recursivamente para cada um.
4. Lista projetos diretos e chama `_process_variables(project)` para cada um.

### `_process_variables(entity)`

Processa variáveis de um grupo ou projeto. Para cada variável:

- Verifica se é `masked=True` e `masked_and_hidden=False`.
- Valida o valor via `is_valid_masked_value()`.
- Captura todos os atributos originais: `key`, `value`, `protected`, `masked`, `variable_type`, `environment_scope`, `description`.
- Deleta a variável original.
- Tenta criar nova com `masked_and_hidden=True`.
- Em caso de falha na criação: tenta rollback (recriar original).
- Se rollback falhar: chama `_save_failed_variable()`.

### `_save_failed_variable(entity, var_data)`

Persiste dados de uma variável irrecuperável em `failed_variables.json`. Cada entrada contém:

```json
{
  "entity_type": "group" | "project",
  "entity_id": 123,
  "entity_path": "grupo/subgrupo/projeto",
  "variable_data": { ... dados completos da variável ... }
}
```

---

## `recover.py`

Utilitário standalone para recuperar variáveis que falharam na migração e estão salvas em `failed_variables.json`.

### `recover_variables(url, token, ssl_verify, failed_file)`

Para cada entrada no arquivo de falhas:

1. Localiza a entidade (grupo ou projeto) pelo ID.
2. Tenta criar a variável com os dados originais (incluindo `masked=True`).
3. Se falhar com "value is invalid" e a variável era `masked`:
   - Tenta criar **sem mascaramento** (`masked=False`) para preservar o valor.
4. Se todo esforço falhar: mantém a entrada no arquivo para nova tentativa manual.

Ao final, atualiza `failed_variables.json` apenas com as falhas restantes. Se todas forem recuperadas, remove o arquivo.

### Uso

```bash
python recover.py \
  --url https://gitlab.empresa.com \
  --token <SEU_TOKEN> \
  --ssl-verify False \
  --file failed_variables.json
```

---

## `debug_api.py`

Ferramenta de diagnóstico para testar a diferença de comportamento da API GitLab ao criar variáveis `masked` versus `masked_and_hidden` com valores problemáticos.

### `test_api_validation(url, token, project_id, ssl_verify)`

Tenta criar uma variável de teste com valor JSON-like (`{'key': 'value123'}`) em dois modos:

1. Apenas `masked=True`
2. `masked=True` + `masked_and_hidden=True`

Registra sucesso ou falha em cada caso. Útil para confirmar se a API aceita um determinado valor antes de executar a migração em produção.

### Uso

```bash
python debug_api.py \
  --url https://gitlab.empresa.com \
  --token <SEU_TOKEN> \
  --project-id 42
```
