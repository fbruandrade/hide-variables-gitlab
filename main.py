import os
import logging
import argparse
from gitlab_client import GitLabClient
from migrator import Migrator


def setup_logging(debug=False):
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('migration.log', encoding='utf-8'),
            logging.StreamHandler(),
        ],
    )


def main():
    parser = argparse.ArgumentParser(
        description='Migra variáveis CI/CD do GitLab para protected + masked + hidden',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Modos de operação:

  Modo 1 — Endpoint interno (suporta qualquer valor, incluindo JSON):
    python main.py --url URL --token TOKEN --group-id ID \\
                   --username USER --password PASS

  Modo 2 — REST API + Base64 para valores incompatíveis:
    python main.py --url URL --token TOKEN --group-id ID --base64-fallback

  Modo 3 — REST API somente (pula valores com charset inválido):
    python main.py --url URL --token TOKEN --group-id ID
        """,
    )
    parser.add_argument('--group-id', type=int, help='ID do grupo raiz')
    parser.add_argument('--url', type=str, help='URL base do GitLab')
    parser.add_argument('--token', type=str, help='Personal Access Token (scope: api)')
    parser.add_argument('--ssl-verify', type=str, default='True',
                        help='Verificar certificado SSL (True/False)')
    parser.add_argument('--username', type=str,
                        help='Usuário GitLab — habilita endpoint interno (suporta JSON sem restrição)')
    parser.add_argument('--password', type=str,
                        help='Senha GitLab — usada junto com --username')
    parser.add_argument('--base64-fallback', action='store_true', default=False,
                        help='Converte para Base64 valores incompatíveis com masking')
    parser.add_argument('--dry-run', action='store_true', default=False,
                        help='Simula a migração sem aplicar nenhuma alteração')
    parser.add_argument('--debug', action='store_true', default=False,
                        help='Ativa log DEBUG — exibe valores originais e valores alvo das variáveis')
    args = parser.parse_args()

    setup_logging(debug=args.debug)
    logger = logging.getLogger(__name__)

    url = args.url or os.getenv('GITLAB_URL')
    token = args.token or os.getenv('GITLAB_TOKEN')
    group_id = args.group_id or os.getenv('GITLAB_GROUP_ID')
    username = args.username or os.getenv('GITLAB_USERNAME')
    password = args.password or os.getenv('GITLAB_PASSWORD')

    if not url or not token or not group_id:
        logger.error('URL, Token e Group ID são obrigatórios.')
        return

    if bool(username) != bool(password):
        logger.error('--username e --password devem ser fornecidos juntos.')
        return

    migrator = None
    try:
        logger.info(f'GitLab: {url}')
        logger.info(f'Grupo raiz ID: {group_id}')

        client = GitLabClient(
            url=url,
            token=token,
            ssl_verify=args.ssl_verify,
            username=username,
            password=password,
        )

        migrator = Migrator(client, base64_fallback=args.base64_fallback,
                            dry_run=args.dry_run)

        if args.dry_run:
            logger.warning('MODO DRY-RUN: nenhuma alteração será aplicada.')
        logger.info('-' * 60)
        migrator.run(int(group_id))

    except KeyboardInterrupt:
        logger.warning('Interrompido pelo usuário.')
    except Exception as e:
        logger.error(f'Erro fatal: {e}', exc_info=True)
    finally:
        if migrator:
            migrator.print_summary()


if __name__ == '__main__':
    main()
