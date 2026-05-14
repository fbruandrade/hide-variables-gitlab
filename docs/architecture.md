# Arquitetura

## Estrutura de Arquivos

```
hide-variables-gitlab/
├── main.py                  # Ponto de entrada — CLI e orquestração
├── gitlab_client.py         # Wrapper de autenticação e acesso à API GitLab
├── migrator.py              # Lógica central de migração e validação
├── recover.py               # Utilitário de recuperação de variáveis com falha
├── debug_api.py             # Ferramenta de diagnóstico de validação da API
├── migration.log            # Log de execuções (gerado em runtime)
├── failed_variables.json    # Variáveis que falharam e não foram restauradas
└── docs/                    # Esta documentação
```

## Diagrama de Fluxo

```
main.py
  └─► GitLabClient (autenticação)
  └─► Migrator.migrate_group_variables(group_id)
          │
          ├─► _process_variables(group)
          │       └─► Para cada var masked e não hidden:
          │               1. is_valid_masked_value(value)
          │               2. Captura dados originais
          │               3. var.delete()
          │               4. entity.variables.create(new_data com masked_and_hidden=True)
          │                   ├── Sucesso → log ✓
          │                   └── Falha → rollback → se rollback falhar → _save_failed_variable()
          │
          ├─► Para cada subgrupo → migrate_group_variables(subgroup_id)  [recursivo]
          │
          └─► Para cada projeto → _process_variables(project)
```

## Dependências entre Módulos

```
main.py
  ├── gitlab_client.py   (GitLabClient)
  └── migrator.py        (Migrator)
        └── gitlab_client.py  (via client.gl para acesso a projetos)

recover.py
  └── gitlab_client.py   (GitLabClient)

debug_api.py
  └── gitlab_client.py   (GitLabClient)
```

## Decisões de Design

| Decisão | Motivo |
|---|---|
| Deletar + Recriar em vez de Update | O atributo `hidden` é imutável via API GitLab — não há endpoint de PATCH que o altere |
| Validação antes da deleção | Evita deletar variáveis que a API vai rejeitar na recriação, causando perda de dados |
| Rollback automático em caso de falha na criação | Minimiza janela de tempo em que a variável fica ausente |
| `failed_variables.json` como fallback | Garante que dados não sejam perdidos mesmo quando rollback falha |
| Travessia recursiva de subgrupos | Permite migrar toda a hierarquia com um único comando |
| SSL verificável via flag | Necessário para ambientes com certificados auto-assinados (como redes corporativas) |
