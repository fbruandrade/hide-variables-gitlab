# GitLab CI/CD Variables Migrator (Masked and Hidden)

Este projeto automatiza a migração de variáveis de CI/CD do GitLab para o estado **'Masked and Hidden'**. Devido à imutabilidade do atributo `hidden` no GitLab, a ferramenta captura os dados da variável original, remove-a e a recria com as novas propriedades.

## 🚀 Funcionalidades

- Varredura recursiva de grupos, subgrupos e projetos.
- Migração automática de variáveis `masked` para `masked_and_hidden`.
- Suporte a ambientes com certificados SSL auto-assinados.
- Configuração flexível via argumentos de linha de comando ou variáveis de ambiente.
- Geração de logs detalhados em `migration.log`.

## 📋 Pré-requisitos

- **Python**: 3.9 ou superior.
- **GitLab**: Versão 17.4 ou superior (necessária para suporte a variáveis *hidden*).
- **Acesso**: Personal Access Token (PAT) com escopo `api` e privilégios de `Maintainer` no grupo/projeto alvo.

## 🛠️ Instalação

Recomenda-se o uso de um ambiente virtual (Conda ou venv):

```bash
# Criar e ativar ambiente conda
conda create -n hide-variables-gitlab python=3.13
conda activate hide-variables-gitlab

# Instalar dependências
pip install python-gitlab requests
```

## ⚙️ Configuração

A ferramenta pode ser configurada de duas formas:

### 1. Variáveis de Ambiente
Crie um arquivo `.env` (opcional) ou exporte as variáveis:
- `GITLAB_URL`: URL da sua instância GitLab.
- `GITLAB_TOKEN`: Seu Personal Access Token.
- `GITLAB_GROUP_ID`: ID do grupo raiz onde a migração deve começar.
- `GITLAB_VERIFY_SSL`: `True` ou `False` (padrão `True`).

### 2. Argumentos de Linha de Comando
Os argumentos passados via CLI têm precedência sobre as variáveis de ambiente.

## 🚀 Como Executar

Execute o script `main.py` passando os parâmetros necessários:

```bash
python main.py --url https://gitlab.exemplo.com --token SEU_TOKEN --group-id 123
```

Para ignorar a verificação SSL (útil em ambientes internos):

```bash
python main.py --url https://gitlab.exemplo.com --token SEU_TOKEN --group-id 123 --ssl-verify False
```

## 📂 Estrutura do Projeto

- `main.py`: Ponto de entrada da aplicação, gerencia argumentos e inicialização.
- `gitlab_client.py`: Wrapper para a API do GitLab (utilizando `python-gitlab`).
- `migrator.py`: Contém a lógica de negócio para recursividade e transformação das variáveis.
- `docs/plan.md`: Plano de ação detalhado do projeto.

## ⚠️ Avisos Importantes

1. **Ação Destrutiva**: Este script **deleta** as variáveis existentes para recriá-las. Recomenda-se testar em um grupo de teste antes de executar em produção.
2. **Backup**: Embora o script capture todos os dados antes de deletar, certifique-se de ter um backup ou documentação das variáveis críticas.
3. **Escopo**: Variáveis que não são `masked` serão ignoradas, pois o GitLab exige que uma variável seja `masked` para ser `hidden`.

## 📝 Logs e Segurança

- **migration.log**: Log detalhado de todas as operações.
- **failed_variables.json**: Se uma variável for deletada mas não puder ser recriada (ex: erro de validação), seus dados são salvos aqui para evitar perda de informação.

## 🔄 Recuperação em caso de erro

Caso o script falhe ao recriar uma variável e o rollback automático também falhe, os dados estarão em `failed_variables.json`. Você pode tentar restaurá-los usando o script de recuperação:

```bash
python recover.py --url https://gitlab.exemplo.com --token SEU_TOKEN
```
