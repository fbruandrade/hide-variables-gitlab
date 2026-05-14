# Configuração e Uso

## Pré-requisitos

| Requisito | Detalhe |
|---|---|
| Python | 3.9 ou superior (3.13 recomendado) |
| GitLab | 17.4 ou superior (suporte ao atributo `masked_and_hidden`) |
| Personal Access Token | Scope `api`, papel **Maintainer** ou superior no grupo raiz |

## Instalação

```bash
# Com conda
conda create -n gitlab-migrator python=3.13
conda activate gitlab-migrator

# Ou com venv
python -m venv venv
source venv/bin/activate   # Linux/macOS
venv\Scripts\activate      # Windows

# Instalar dependências
pip install python-gitlab requests urllib3
```

## Configuração

A ferramenta aceita configuração via **variáveis de ambiente** ou **argumentos CLI**. Argumentos CLI têm precedência.

### Variáveis de Ambiente

```bash
export GITLAB_URL="https://gitlab.empresa.com"
export GITLAB_TOKEN="glpat-xxxxxxxxxxxxxxxxxxxx"
export GITLAB_GROUP_ID="10"
export GITLAB_VERIFY_SSL="False"   # Apenas se usar certificado auto-assinado
```

### Arquivo `.env` (opcional)

Crie um arquivo `.env` na raiz do projeto:

```env
GITLAB_URL=https://gitlab.empresa.com
GITLAB_TOKEN=glpat-xxxxxxxxxxxxxxxxxxxx
GITLAB_GROUP_ID=10
GITLAB_VERIFY_SSL=False
```

> O script não carrega `.env` automaticamente. Use `export $(cat .env | xargs)` antes de executar, ou passe via argumentos CLI.

## Execução

### Migração principal

```bash
python main.py \
  --group-id 10 \
  --url https://gitlab.empresa.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --ssl-verify False
```

### Com variáveis de ambiente

```bash
export GITLAB_URL="https://gitlab.empresa.com"
export GITLAB_TOKEN="glpat-xxxxxxxxxxxxxxxxxxxx"
export GITLAB_GROUP_ID="10"
python main.py --ssl-verify False
```

### Recuperação de variáveis com falha

Após uma migração com falhas registradas em `failed_variables.json`:

```bash
python recover.py \
  --url https://gitlab.empresa.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --ssl-verify False \
  --file failed_variables.json
```

### Diagnóstico de validação da API

Para testar se um projeto aceita valores problemáticos antes da migração:

```bash
python debug_api.py \
  --url https://gitlab.empresa.com \
  --token glpat-xxxxxxxxxxxxxxxxxxxx \
  --project-id 42
```

## Saída Esperada

Durante a execução, o console exibe logs como:

```
2025-05-13 10:00:00 - INFO - Iniciando processo de migração para o grupo ID: 10
2025-05-13 10:00:01 - INFO - Iniciando migração no grupo: empresa/backend
2025-05-13 10:00:02 - INFO - Processando variáveis de: empresa/backend
2025-05-13 10:00:02 - INFO -   Migrando variável: DB_PASSWORD
2025-05-13 10:00:03 - INFO -   ✓ Variável DB_PASSWORD migrada com sucesso.
2025-05-13 10:00:03 - WARNING -   ⚠ Pulando variável MONGO_URL: Valor contém caracteres possivelmente inválidos
2025-05-13 10:00:04 - INFO - Processo de migração concluído.
```

O mesmo log é gravado em `migration.log`.

## Verificação Pós-Migração

No GitLab, navegue até **Settings → CI/CD → Variables** em um projeto ou grupo migrado. Variáveis migradas com sucesso aparecem com o ícone de cadeado fechado e o valor não é exibível mesmo para administradores.
