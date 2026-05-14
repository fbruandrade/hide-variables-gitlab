import json
import os
import argparse
import logging
from gitlab_client import GitLabClient

def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

def recover_variables(url, token, ssl_verify, failed_file):
    logger = logging.getLogger(__name__)
    if not os.path.exists(failed_file):
        logger.error(f"Arquivo {failed_file} não encontrado.")
        return

    try:
        with open(failed_file, 'r') as f:
            failed_items = json.load(f)
    except Exception as e:
        logger.error(f"Erro ao ler arquivo de falhas: {e}")
        return

    client = GitLabClient(url=url, token=token, ssl_verify=ssl_verify)
    remaining_failures = []

    for item in failed_items:
        entity_type = item['entity_type']
        entity_id = item['entity_id']
        entity_path = item['entity_path']
        var_data = item['variable_data']
        # Normalizar description None para string vazia (API rejeita null)
        var_data['description'] = var_data.get('description') or ''
        
        logger.info(f"Tentando recuperar variável '{var_data['key']}' em {entity_path}...")
        
        try:
            if entity_type == 'group':
                entity = client.gl.groups.get(entity_id)
            else:
                entity = client.gl.projects.get(entity_id)
            
            try:
                # Tentar criar a variável como estava (masked=True provavelmente)
                entity.variables.create(var_data)
                logger.info(f"  ✓ Variável '{var_data['key']}' restaurada com sucesso em {entity_path}.")
            except Exception as create_err:
                if "value is invalid" in str(create_err).lower() and var_data.get('masked'):
                    logger.warning(f"  ⚠ Falha ao restaurar '{var_data['key']}' como MASKED: valor inválido para as regras do GitLab.")
                    logger.info(f"  ↪ Tentando restaurar '{var_data['key']}' SEM MASCARAMENTO para evitar perda de dados...")
                    
                    unmasked_data = var_data.copy()
                    unmasked_data['masked'] = False
                    if 'masked_and_hidden' in unmasked_data:
                        unmasked_data['masked_and_hidden'] = False
                        
                    entity.variables.create(unmasked_data)
                    logger.info(f"  ✓ Variável '{var_data['key']}' restaurada SEM MASCARAMENTO com sucesso.")
                else:
                    raise create_err
                    
        except Exception as e:
            logger.error(f"  ✗ Falha ao restaurar '{var_data['key']}' em {entity_path}: {e}")
            remaining_failures.append(item)

    # Atualizar o arquivo com o que ainda não foi recuperado
    if remaining_failures:
        with open(failed_file, 'w') as f:
            json.dump(remaining_failures, f, indent=4)
        logger.warning(f"{len(remaining_failures)} variáveis ainda não puderam ser restauradas. Veja {failed_file}")
    else:
        if os.path.exists(failed_file):
            os.remove(failed_file)
        logger.info("Todas as variáveis foram restauradas com sucesso. Arquivo de falhas removido.")

if __name__ == '__main__':
    setup_logging()
    parser = argparse.ArgumentParser(description='Recuperação de Variáveis do GitLab')
    parser.add_argument('--url', type=str, help='URL do GitLab')
    parser.add_argument('--token', type=str, help='Personal Access Token')
    parser.add_argument('--ssl-verify', type=str, default='True', help='Verificar SSL (True/False)')
    parser.add_argument('--file', type=str, default='failed_variables.json', help='Arquivo JSON com falhas')

    args = parser.parse_args()
    
    url = args.url or os.getenv('GITLAB_URL')
    token = args.token or os.getenv('GITLAB_TOKEN')
    
    if not url or not token:
        print("Erro: URL e Token devem ser fornecidos.")
    else:
        recover_variables(url, token, args.ssl_verify, args.file)
