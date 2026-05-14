# Tratamento de Falhas

## Visão Geral dos Cenários

```
Variável masked encontrada
        │
        ▼
Validação local do valor
        │
   ┌────┴────┐
   │         │
Inválido   Válido
   │         │
Pulada       ▼
          var.delete()
               │
               ▼
          entity.variables.create(masked_and_hidden=True)
               │
        ┌──────┴──────┐
        │             │
      Sucesso       Falha
        │             │
      Log ✓           ▼
                entity.variables.create(original_data)  ← Rollback
                       │
                ┌──────┴──────┐
                │             │
              Sucesso       Falha
                │             │
           Restaurado    _save_failed_variable()
                              │
                              ▼
                     failed_variables.json
```

## Arquivo `failed_variables.json`

Criado (ou atualizado) quando uma variável não pôde ser recriada E o rollback também falhou. Isso representa uma **perda temporária** da variável no GitLab — o valor está salvo localmente.

### Estrutura

```json
[
  {
    "entity_type": "project",
    "entity_id": 31,
    "entity_path": "dev/areacorp-jks",
    "variable_data": {
      "key": "MONGO_URL",
      "value": "{'host': 'mongo.interna', 'port': 27017}",
      "protected": true,
      "masked": true,
      "variable_type": "env_var",
      "environment_scope": "*",
      "description": ""
    }
  }
]
```

### Quando ocorre

A principal causa observada é a **API do GitLab rejeitar valores JSON-like** (com `{`, `}`, `:`, `'`) para o modo `masked_and_hidden`, mesmo que esses valores funcionem como `masked` simples via UI.

## Recuperação com `recover.py`

O script `recover.py` lê o `failed_variables.json` e tenta restaurar cada variável:

1. **Tentativa 1:** Recriar com os dados originais (incluindo `masked=True`).
2. **Tentativa 2** (se falhar com "value is invalid"): Recriar **sem mascaramento** (`masked=False`) para preservar o valor e evitar perda de dados.
3. **Falha total:** Mantém a entrada no arquivo.

```bash
python recover.py \
  --url https://gitlab.empresa.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --ssl-verify False
```

Após execução bem-sucedida, o arquivo `failed_variables.json` é removido automaticamente.

## Ação Manual

Se `recover.py` também falhar, os dados estão preservados em `failed_variables.json`. Para restaurar manualmente via GitLab UI:

1. Acesse **Settings → CI/CD → Variables** na entidade indicada em `entity_path`.
2. Adicione a variável com o `key` e `value` do JSON.
3. Marque `Masked` (e `Protected` se aplicável).
4. Salve.
5. Remova a entrada do `failed_variables.json` após restaurar.

## Prevenção

Para reduzir falhas antes da migração:

1. Execute `debug_api.py` em um projeto de teste com valores problemáticos.
2. Identifique quais variáveis têm valores JSON-like ou com caracteres especiais.
3. Converta esses valores para Base64 ou JSON escapado antes de migrar.
4. Execute a migração principal.
