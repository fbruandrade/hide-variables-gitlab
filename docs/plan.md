### Plano de Ação: Migração de Variáveis de CI/CD para 'Masked and Hidden'

Este documento descreve o plano para desenvolver uma ferramenta que automatiza a conversão de variáveis de CI/CD do GitLab (em grupos e projetos) de "Protected e Masked" para "Protected, Masked e Hidden".

#### 1. Pré-requisitos e Dependências
- **Ambiente**: Python 3.9+
- **Biblioteca**: `python-gitlab` (recomendado) ou `requests`.
- **Acesso**: Personal Access Token (PAT) com escopo `api` e privilégios de `Maintainer` no grupo alvo.
- **GitLab**: Versão 17.4 ou superior (necessária para suporte a variáveis hidden).

#### 2. Desafios Técnicos
- **Certificado Auto-assinado**: O script deve suportar a desativação da verificação SSL ou o fornecimento do caminho para o certificado CA.
- **Imutabilidade do Estado 'Hidden'**: Variáveis existentes não podem ser alteradas para 'hidden'. Devem ser recriadas.
- **Recursividade**: O script deve percorrer toda a árvore de subgrupos e projetos.

#### 3. Etapas de Desenvolvimento

##### Etapa 1: Preparação do Ambiente
- Configurar autenticação com o GitLab local.
- Lidar com o certificado auto-assinado (ex: `GITLAB_VERIFY_SSL=false`).

##### Etapa 2: Implementação da Navegação
- Desenvolver função para listar recursivamente todos os projetos de um grupo.
- Desenvolver função para listar variáveis de grupos e variáveis de projetos.

##### Etapa 3: Lógica de Transformação
- Para cada variável encontrada:
  1. Verificar se ela já é `masked` e se suporta ser `hidden`.
  2. Capturar: `key`, `value`, `protected`, `masked`, `variable_type`, `environment_scope`, `description`.
  3. Deletar a variável original.
  4. Criar uma nova variável com os mesmos dados, adicionando o parâmetro `masked_and_hidden=True`.

##### Etapa 4: Validação e Logs
- Garantir que erros de deleção/criação não interrompam o fluxo total.
- Gerar log de quais variáveis foram processadas com sucesso.

#### 4. Estrutura do Código Sugerida
- `main.py`: Ponto de entrada, lê configurações e inicia a varredura.
- `gitlab_client.py`: Wrapper para conexões e operações de API.
- `migrator.py`: Lógica de negócio (leitura -> deleção -> recriação).

#### 5. Cronograma Estimado
- **Diferenciação e Estudo de API**: 0.5 dia
- **Desenvolvimento do Core (Recursividade + CRUD)**: 1 dia
- **Testes e Tratamento de Erros**: 0.5 dia
