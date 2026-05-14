"""
Diagnóstico: extrai CSRF token da página de settings e usa no endpoint interno.

O endpoint /{project_path}/-/variables aceita PRIVATE-TOKEN mas requer X-CSRF-Token.
Fluxo:
  1. GET /{project_path}/-/settings/ci_cd → extrai <meta name="csrf-token">
  2. PATCH /{project_path}/-/variables com X-CSRF-Token extraído
  3. Verifica se a variável JSON hidden foi criada com sucesso
"""
import logging
import argparse
import requests
import urllib3
import re
import json as jsonlib

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

JSON_VALUE = "{'host':'localhost','port':'27001','user':'dev','password':'mudar123'}"
TEST_KEY = 'DEBUG_INTERNAL_CSRF_DELETE_ME'


def build_session(token, ssl_verify):
    verify = str(ssl_verify).lower() != 'false'
    if not verify:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    s = requests.Session()
    s.headers.update({
        'PRIVATE-TOKEN': token,
        'Accept': 'application/json, text/plain, */*',
        'X-Requested-With': 'XMLHttpRequest',
    })
    s.verify = verify
    return s


def extract_csrf(html):
    match = re.search(r'<meta\s+name=["\']csrf-token["\']\s+content=["\']([^"\']+)["\']', html)
    return match.group(1) if match else None


def step1_get_csrf(gitlab_url, s, project_path):
    logger.info('PASSO 1: Obtendo CSRF token da página de settings...')
    url = f'{gitlab_url.rstrip("/")}/{project_path}/-/settings/ci_cd'
    logger.info(f'  GET {url}')
    resp = s.get(url)
    logger.info(f'  HTTP Status: {resp.status_code}')

    if resp.status_code != 200:
        logger.error(f'  Falha ao carregar página: {resp.text[:200]}')
        return None

    csrf = extract_csrf(resp.text)
    if csrf:
        logger.info(f'  CSRF token extraído: {csrf[:20]}...{csrf[-10:]}')
    else:
        logger.warning('  CSRF token não encontrado no HTML. Tentando página alternativa...')
        # Fallback: tentar outra página
        alt_url = f'{gitlab_url.rstrip("/")}/{project_path}/-/variables'
        resp2 = s.get(alt_url)
        csrf = extract_csrf(resp2.text)
        if csrf:
            logger.info(f'  CSRF token extraído (fallback): {csrf[:20]}...')
        else:
            logger.error('  Não foi possível extrair CSRF token.')

    return csrf


def step2_create_with_csrf(gitlab_url, s, project_path, csrf_token):
    logger.info('PASSO 2: Criando variável hidden com JSON via endpoint interno + CSRF...')
    url = f'{gitlab_url.rstrip("/")}/{project_path}/-/variables'
    logger.info(f'  PATCH {url}')

    payload = {
        'variables_attributes': [{
            'description': None,
            'environment_scope': '*',
            'key': TEST_KEY,
            'masked': True,
            'hidden': True,
            'protected': True,
            'raw': True,
            'value': JSON_VALUE,
            'variable_type': 'env_var',
            'id': None,
            '_destroy': False,
        }]
    }

    headers = {'X-CSRF-Token': csrf_token, 'Content-Type': 'application/json'}
    resp = s.patch(url, json=payload, headers=headers)
    logger.info(f'  HTTP Status: {resp.status_code}')

    if resp.status_code == 200:
        logger.info('  RESULTADO: SUCESSO ✓ — variável criada via endpoint interno com CSRF!')
        try:
            data = resp.json()
            logger.info(f'  Resposta: {jsonlib.dumps(data, indent=2, ensure_ascii=False)[:600]}')
        except Exception:
            logger.info(f'  Resposta (text): {resp.text[:300]}')
        return True
    elif resp.status_code == 422:
        logger.error('  RESULTADO: 422 — CSRF ainda inválido ou outro problema de validação')
        logger.info(f'  Body: {resp.text[:300]}')
    else:
        logger.error(f'  RESULTADO: HTTP {resp.status_code}: {resp.text[:300]}')

    return False


def step3_verify(gitlab_url, s, project_id, key):
    logger.info('PASSO 3: Verificando variável criada via REST API...')
    url = f'{gitlab_url.rstrip("/")}/api/v4/projects/{project_id}/variables/{key}'
    resp = s.get(url)
    logger.info(f'  HTTP Status: {resp.status_code}')

    if resp.status_code == 200:
        data = resp.json()
        logger.info(f'  masked={data.get("masked")} | hidden={data.get("hidden")} | '
                    f'masked_and_hidden={data.get("masked_and_hidden")} | '
                    f'protected={data.get("protected")}')
        if data.get('value'):
            logger.info(f'  Valor visível via API: {data.get("value")!r}')
        else:
            logger.info('  Valor NÃO retornado pela API — variável está hidden de verdade!')
    elif resp.status_code == 404:
        logger.info('  Variável não aparece na REST API — pode estar hidden (invisível à API)')
    else:
        logger.error(f'  {resp.status_code}: {resp.text[:200]}')


def cleanup(gitlab_url, token, project_id, ssl_verify):
    s = build_session(token, ssl_verify)
    url = f'{gitlab_url.rstrip("/")}/api/v4/projects/{project_id}/variables/{TEST_KEY}'
    r = s.delete(url)
    status = '✓' if r.status_code == 204 else f'✗ ({r.status_code})'
    logger.info(f'  {status} {TEST_KEY} removida.')


def run(gitlab_url, token, project_id, project_path, ssl_verify):
    s = build_session(token, ssl_verify)

    # Limpar variável de teste anterior
    s.delete(f'{gitlab_url.rstrip("/")}/api/v4/projects/{project_id}/variables/{TEST_KEY}')

    logger.info(f'GitLab: {gitlab_url}')
    logger.info(f'Projeto: {project_path}')
    logger.info(f'Valor JSON: {JSON_VALUE}')
    logger.info('=' * 65)
    logger.info('')

    csrf = step1_get_csrf(gitlab_url, s, project_path)
    logger.info('')

    if not csrf:
        logger.error('Não foi possível obter CSRF token. Encerrando.')
        return

    success = step2_create_with_csrf(gitlab_url, s, project_path, csrf)
    logger.info('')

    if success:
        step3_verify(gitlab_url, s, project_id, TEST_KEY)
        logger.info('')
        logger.info('=' * 65)
        logger.info('Verifique na UI: Settings → CI/CD → Variables')
        logger.info(f'Procure: {TEST_KEY} — deve aparecer com ícone hidden')
        logger.info('')
        logger.info('Para deletar a variável de teste:')
        logger.info(f'  python debug_api.py --cleanup --url {gitlab_url} '
                    f'--token <TOKEN> --project-id {project_id} --ssl-verify {ssl_verify}')
        logger.info('=' * 65)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', required=True)
    parser.add_argument('--token', required=True)
    parser.add_argument('--project-id', required=True)
    parser.add_argument('--project-path', required=True)
    parser.add_argument('--ssl-verify', default='True')
    parser.add_argument('--cleanup', action='store_true')
    args = parser.parse_args()

    if args.cleanup:
        cleanup(args.url, args.token, args.project_id, args.ssl_verify)
    else:
        run(args.url, args.token, args.project_id, args.project_path, args.ssl_verify)


if __name__ == '__main__':
    main()
