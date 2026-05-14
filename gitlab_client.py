import re
import html as html_lib
import json
import gitlab
import requests
import urllib3


class GitLabClient:
    def __init__(self, url, token, ssl_verify=True, username=None, password=None):
        if isinstance(ssl_verify, str):
            ssl_verify = ssl_verify.lower() != 'false'

        if not ssl_verify:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        self.url = url.rstrip('/')
        self.api_base = f'{self.url}/api/v4'
        self.ssl_verify = ssl_verify
        self.token = token

        self.gl = gitlab.Gitlab(url=self.url, private_token=token, ssl_verify=ssl_verify)

        self.session = requests.Session()
        self.session.headers['PRIVATE-TOKEN'] = token
        self.session.verify = ssl_verify

        self._browser_session = None
        self._csrf_cache = {}        # entity_path → csrf_token
        self._vars_cache = {}        # entity_path → {key: var_dict_with_id}

        if username and password:
            self._browser_session = self._login(username, password)

    @property
    def has_browser_session(self):
        return self._browser_session is not None

    # ── Login ──────────────────────────────────────────────────────────────

    def _login(self, username, password):
        s = requests.Session()
        s.verify = self.ssl_verify
        s.headers.update({
            'Accept': 'application/json, text/plain, */*',
            'X-Requested-With': 'XMLHttpRequest',
        })

        login_page = s.get(f'{self.url}/users/sign_in')
        csrf = self._extract_csrf(login_page.text)
        if not csrf:
            raise ValueError('Não foi possível extrair CSRF token da página de login.')

        resp = s.post(
            f'{self.url}/users/sign_in',
            data={
                'user[login]': username,
                'user[password]': password,
                'authenticity_token': csrf,
            },
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
            allow_redirects=True,
        )

        if '/users/sign_in' in resp.url or 'Invalid login' in resp.text:
            raise ValueError('Login falhou: credenciais inválidas.')

        return s

    # ── Helpers internos ───────────────────────────────────────────────────

    def _extract_csrf(self, html):
        match = re.search(r'<meta\s+name=["\']csrf-token["\']\s+content=["\']([^"\']+)["\']', html)
        return match.group(1) if match else None

    def _internal_url(self, entity_type, entity_path):
        if entity_type == 'group':
            return f'{self.url}/groups/{entity_path}/-/variables'
        return f'{self.url}/{entity_path}/-/variables'

    def _get_csrf(self, entity_type, entity_path):
        """Retorna CSRF token para o entity_path, com cache."""
        if entity_path in self._csrf_cache:
            return self._csrf_cache[entity_path]

        if entity_type == 'group':
            page_url = f'{self.url}/groups/{entity_path}/-/variables'
        else:
            page_url = f'{self.url}/{entity_path}/-/settings/ci_cd'

        resp = self._browser_session.get(page_url)
        csrf = self._extract_csrf(resp.text)
        if csrf:
            self._csrf_cache[entity_path] = csrf
        return csrf

    def _invalidate_csrf(self, entity_path):
        self._csrf_cache.pop(entity_path, None)
        self._vars_cache.pop(entity_path, None)

    # ── Travessia ──────────────────────────────────────────────────────────

    def get_group(self, group_id):
        return self.gl.groups.get(group_id)

    def list_subgroups(self, group):
        return group.subgroups.list(all=True)

    def list_direct_projects(self, group):
        return group.projects.list(all=True)

    # ── REST API — variáveis ───────────────────────────────────────────────

    def list_variables(self, entity_type, entity_id):
        url = f'{self.api_base}/{entity_type}s/{entity_id}/variables'
        variables, page = [], 1
        while True:
            resp = self.session.get(url, params={'page': page, 'per_page': 100})
            resp.raise_for_status()
            batch = resp.json()
            if not batch:
                break
            variables.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        return variables

    def create_variable_rest(self, entity_type, entity_id, data):
        url = f'{self.api_base}/{entity_type}s/{entity_id}/variables'
        resp = self.session.post(url, json=data)
        resp.raise_for_status()
        return resp.json()

    def update_variable_rest(self, entity_type, entity_id, key, data, env_scope='*'):
        url = f'{self.api_base}/{entity_type}s/{entity_id}/variables/{key}'
        params = {'filter[environment_scope]': env_scope} if env_scope != '*' else {}
        resp = self.session.put(url, json=data, params=params)
        resp.raise_for_status()
        return resp.json()

    def delete_variable(self, entity_type, entity_id, key, env_scope='*'):
        url = f'{self.api_base}/{entity_type}s/{entity_id}/variables/{key}'
        params = {'filter[environment_scope]': env_scope} if env_scope != '*' else {}
        resp = self.session.delete(url, params=params)
        resp.raise_for_status()

    # ── Endpoint interno — obter IDs ───────────────────────────────────────

    def list_variables_internal(self, entity_type, entity_path):
        """
        Tenta obter variáveis com IDs internos de banco de dados.
        Necessário para update in-place de variáveis masked (sem precisar do valor).
        Retorna dict {key: {id, key, masked, hidden, ...}} ou None.
        """
        if not self._browser_session:
            return None

        if entity_path in self._vars_cache:
            return self._vars_cache[entity_path]

        endpoint = self._internal_url(entity_type, entity_path)

        # Tentativa 1: JSON direto
        resp = self._browser_session.get(
            endpoint,
            headers={'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest'},
        )
        if resp.status_code == 200:
            content_type = resp.headers.get('Content-Type', '')
            if 'json' in content_type:
                try:
                    data = resp.json()
                    result = self._parse_vars_list(data)
                    if result:
                        self._vars_cache[entity_path] = result
                        return result
                except Exception:
                    pass

            # Tentativa 2: extrair do HTML da página
            result = self._extract_vars_from_html(resp.text)
            if result:
                self._vars_cache[entity_path] = result
                return result

        return None

    def _parse_vars_list(self, data):
        """Converte lista de variáveis em dict {key: var}."""
        if isinstance(data, list):
            return {v['key']: v for v in data if 'key' in v and 'id' in v}
        if isinstance(data, dict):
            for field in ('variables', 'data', 'items'):
                if field in data and isinstance(data[field], list):
                    return self._parse_vars_list(data[field])
        return None

    def _extract_vars_from_html(self, html):
        """Extrai variáveis com IDs de atributos data-* no HTML da página de settings."""
        patterns = [
            r'data-variables=[\'"](.*?)[\'"](?:\s|>)',
            r'data-initial-variables=[\'"](.*?)[\'"](?:\s|>)',
            r'"variables"\s*:\s*(\[[^\]]*\])',
        ]
        for pattern in patterns:
            match = re.search(pattern, html, re.DOTALL)
            if match:
                try:
                    raw = html_lib.unescape(match.group(1))
                    data = json.loads(raw)
                    result = self._parse_vars_list(data)
                    if result:
                        return result
                except Exception:
                    pass
        return None

    # ── Endpoint interno — criar e atualizar ───────────────────────────────

    def _patch_internal(self, entity_type, entity_path, variables_attributes):
        """Executa PATCH no endpoint interno com CSRF."""
        endpoint = self._internal_url(entity_type, entity_path)
        csrf = self._get_csrf(entity_type, entity_path)

        resp = self._browser_session.patch(
            endpoint,
            json={'variables_attributes': variables_attributes},
            headers={'X-CSRF-Token': csrf, 'Content-Type': 'application/json'},
        )

        self._invalidate_csrf(entity_path)

        if resp.status_code == 200:
            return resp
        raise RuntimeError(f'HTTP {resp.status_code}: {resp.text[:300]}')

    def update_variable_internal(self, entity_type, entity_path, var_id, attrs):
        """
        Atualiza variável in-place via ID interno.
        Não requer o valor atual — ideal para variáveis masked.
        """
        if not self._browser_session:
            raise RuntimeError('Sessão de browser não disponível.')

        return self._patch_internal(entity_type, entity_path, [{
            'id': var_id,
            '_destroy': False,
            **attrs,
        }])

    def create_variable_internal(self, entity_type, entity_id, entity_path, data):
        """
        Cria variável via endpoint interno.
        Aceita qualquer valor (sem restrição de charset).
        Requer o valor — use apenas quando o valor está disponível.
        """
        if not self._browser_session:
            raise RuntimeError('Sessão de browser não disponível.')

        return self._patch_internal(entity_type, entity_path, [{
            'description': data.get('description'),
            'environment_scope': data.get('environment_scope', '*'),
            'key': data['key'],
            'masked': data.get('masked', True),
            'hidden': data.get('hidden', True),
            'protected': data.get('protected', True),
            'raw': data.get('raw', False),
            'value': data['value'],
            'variable_type': data.get('variable_type', 'env_var'),
            'id': None,
            '_destroy': False,
        }])
