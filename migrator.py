import re
import json
import os
import logging
import base64

_VALID_MASKED = re.compile(r'^[a-zA-Z0-9@_\-:\+\.\/\=]+$')
FAILED_FILE = 'failed_variables.json'


class Migrator:
    def __init__(self, client, base64_fallback=False, dry_run=False):
        self.client = client
        self.base64_fallback = base64_fallback
        self.dry_run = dry_run
        self.logger = logging.getLogger(__name__)

        mode = 'interno (user/senha)' if client.has_browser_session else \
               ('REST + Base64 fallback' if base64_fallback else 'REST (charset estrito)')
        self.logger.info(f'Modo de migração: {mode}')

        self.stats = {
            'already_done': 0,
            'migrated': 0,
            'migrated_base64': 0,
            'skipped_invalid': 0,
            'failed': 0,
        }

    def run(self, group_id):
        group = self.client.get_group(group_id)
        self.logger.info(f'Grupo raiz: {group.full_path} (ID: {group_id})')
        self._traverse(group)

    # --- Travessia ---

    def _traverse(self, group, depth=0):
        prefix = '  ' * depth
        self.logger.info(f'{prefix}[Grupo] {group.full_path}')
        self._process_entity('group', group.id, group.full_path)

        for proj_stub in self.client.list_direct_projects(group):
            self.logger.info(f'{prefix}  [Projeto] {proj_stub.path_with_namespace}')
            self._process_entity('project', proj_stub.id, proj_stub.path_with_namespace)

        for sub_stub in self.client.list_subgroups(group):
            subgroup = self.client.get_group(sub_stub.id)
            self._traverse(subgroup, depth + 1)

    # --- Processamento ---

    def _process_entity(self, entity_type, entity_id, entity_path):
        try:
            variables = self.client.list_variables(entity_type, entity_id)
        except Exception as e:
            self.logger.error(f'    Erro ao listar variáveis de {entity_path}: {e}')
            return

        for var in variables:
            self._handle_variable(entity_type, entity_id, entity_path, var)

    def _handle_variable(self, entity_type, entity_id, entity_path, var):
        key = var['key']
        is_protected = var.get('protected', False)
        is_hidden = var.get('masked_and_hidden', False)
        env_scope = var.get('environment_scope', '*')

        # Caso 1: já é hidden — não fazer nada
        if is_hidden:
            self.logger.debug(f'    [✓] {key} — já hidden, ignorando')
            self.stats['already_done'] += 1
            return

        # Caso 3: precisa virar protected + masked + hidden
        self._migrate(entity_type, entity_id, entity_path, var)

    def _migrate(self, entity_type, entity_id, entity_path, var):
        key = var['key']
        value = var.get('value', '')
        env_scope = var.get('environment_scope', '*')

        original = {
            'key': key,
            'value': value,
            'variable_type': var.get('variable_type', 'env_var'),
            'environment_scope': env_scope,
            'description': var.get('description') or '',
            'protected': var.get('protected', False),
            'masked': var.get('masked', False),
            'raw': var.get('raw', False),
        }

        # --- Estratégia 1: endpoint interno (suporta qualquer valor) ---
        if self.client.has_browser_session:
            self._migrate_via_internal(entity_type, entity_id, entity_path, original)
            return

        # --- Estratégia 2: REST API (charset estrito) ---
        is_valid, reason = self._is_valid_for_masking(value)

        if not is_valid:
            if self.base64_fallback and value:
                encoded = base64.b64encode(value.encode('utf-8')).decode('ascii')
                self.logger.info(f'    [→] {key} — valor incompatível, convertendo para Base64...')
                self.logger.warning(
                    f'    [⚠] {key} — valor Base64. Pipeline: $(echo ${key} | base64 -d)'
                )
                original_b64 = {**original, 'value': encoded}
                self._migrate_via_rest(entity_type, entity_id, entity_path, original_b64,
                                       is_base64=True)
            else:
                hint = ' (use --base64-fallback ou --username/--password)' if value else ''
                self.logger.warning(f'    [⚠] {key} — pulando: {reason}{hint}')
                self.stats['skipped_invalid'] += 1
            return

        self._migrate_via_rest(entity_type, entity_id, entity_path, original)

    def _log_variable_diff(self, key, original, target):
        """Loga em DEBUG o valor original e o valor que será armazenado."""
        self.logger.debug(f'    [DEBUG] {key}:')
        self.logger.debug(f'      valor original : {original.get("value")!r}')
        self.logger.debug(f'      valor alvo     : {target.get("value")!r}')
        self.logger.debug(f'      attrs originais: masked={original.get("masked")} | '
                          f'hidden={original.get("masked_and_hidden", False)} | '
                          f'protected={original.get("protected")} | '
                          f'raw={original.get("raw")}')
        self.logger.debug(f'      attrs alvo     : masked=True | hidden=True | '
                          f'protected=True | raw={target.get("raw")}')

    def _migrate_via_internal(self, entity_type, entity_id, entity_path, original):
        """Usa endpoint interno do GitLab (mesmo da UI) — aceita qualquer valor."""
        key = original['key']
        value = original.get('value')
        env_scope = original.get('environment_scope', '*')

        target = {**original, 'masked': True, 'hidden': True, 'protected': True}
        self._log_variable_diff(key, original, target)

        if self.dry_run:
            self.logger.info(f'    [DRY-RUN] {key} — seria migrada via endpoint interno.')
            self.stats['migrated'] += 1
            return

        # Estratégia A: atualização in-place via ID interno (não precisa do valor)
        internal_vars = self.client.list_variables_internal(entity_type, entity_path)
        if internal_vars and key in internal_vars:
            var_info = internal_vars[key]
            var_id = var_info.get('id')
            if var_id:
                try:
                    self.client.update_variable_internal(entity_type, entity_path, var_id, {
                        'masked': True,
                        'hidden': True,
                        'protected': True,
                        'raw': original.get('raw', False),
                        'description': original.get('description') or '',
                        'environment_scope': env_scope,
                        'variable_type': original.get('variable_type', 'env_var'),
                    })
                    self.logger.info(f'    [✓] {key} — atualizada in-place (ID {var_id}): protected + masked + hidden.')
                    self.stats['migrated'] += 1
                    return
                except Exception as e:
                    self.logger.warning(f'    [⚠] {key} — atualização in-place falhou ({e}), tentando delete+create...')

        # Estratégia B: delete + create (requer valor disponível)
        if not value:
            self.logger.warning(
                f'    [⚠] {key} — valor não disponível via API (variável já mascarada) '
                f'e ID interno não encontrado. Migre manualmente via UI do GitLab.'
            )
            self.stats['skipped_invalid'] += 1
            return

        try:
            self.client.delete_variable(entity_type, entity_id, key, env_scope)
        except Exception as e:
            self.logger.error(f'    [✗] {key} — falha ao deletar: {e}')
            self.stats['failed'] += 1
            return

        try:
            self.client.create_variable_internal(entity_type, entity_id, entity_path, target)
            self.logger.info(f'    [✓] {key} — migrada via endpoint interno: protected + masked + hidden.')
            self.stats['migrated'] += 1
        except Exception as create_err:
            self.logger.error(f'    [✗] {key} — endpoint interno falhou: {create_err}')
            self._rollback(entity_type, entity_id, entity_path, key, original, env_scope)

    def _migrate_via_rest(self, entity_type, entity_id, entity_path, original, is_base64=False):
        """Usa REST API pública — requer charset estrito para masked."""
        key = original['key']
        env_scope = original.get('environment_scope', '*')

        target = {**original, 'protected': True, 'masked': True, 'masked_and_hidden': True}
        self._log_variable_diff(key, original, target)

        if self.dry_run:
            label = ' (Base64)' if is_base64 else ''
            self.logger.info(f'    [DRY-RUN] {key} — seria migrada via REST{label}.')
            if is_base64:
                self.stats['migrated_base64'] += 1
            else:
                self.stats['migrated'] += 1
            return

        try:
            self.client.delete_variable(entity_type, entity_id, key, env_scope)
        except Exception as e:
            self.logger.error(f'    [✗] {key} — falha ao deletar: {e}')
            self.stats['failed'] += 1
            return

        try:
            self.client.create_variable_rest(entity_type, entity_id, target)
            if is_base64:
                self.logger.info(f'    [✓] {key} — migrada (Base64): protected + masked + hidden.')
                self.stats['migrated_base64'] += 1
            else:
                self.logger.info(f'    [✓] {key} — migrada: protected + masked + hidden.')
                self.stats['migrated'] += 1
        except Exception as create_err:
            self.logger.error(f'    [✗] {key} — REST rejeitou: {create_err}')
            self._rollback(entity_type, entity_id, entity_path, key, original, env_scope)

    # --- Rollback ---

    def _rollback(self, entity_type, entity_id, entity_path, key, original, env_scope):
        self.logger.info(f'    [↩] {key} — tentando rollback...')

        value = original.get('value')
        if not value:
            self.logger.critical(
                f'    [!!!] {key} — rollback impossível: valor não disponível (variável era masked). '
                f'Recrie manualmente via UI do GitLab com os dados salvos em {FAILED_FILE}.'
            )
            self._save_failed(entity_type, entity_id, entity_path, original)
            self.stats['failed'] += 1
            return

        try:
            self.client.create_variable_rest(entity_type, entity_id, original)
            self.logger.info(f'    [✓] {key} — restaurada com dados originais.')
            self.stats['failed'] += 1
            return
        except Exception as e1:
            self.logger.warning(f'    [⚠] {key} — rollback original falhou: {e1}')

        try:
            unmasked = {**original, 'masked': False}
            self.client.create_variable_rest(entity_type, entity_id, unmasked)
            self.logger.warning(f'    [⚠] {key} — restaurada SEM mascaramento. Revisar: {entity_path}')
            self.stats['failed'] += 1
        except Exception as e2:
            self.logger.critical(f'    [!!!] {key} — impossível restaurar: {e2}')
            self._save_failed(entity_type, entity_id, entity_path, original)
            self.stats['failed'] += 1

    # --- Validação ---

    def _is_valid_for_masking(self, value):
        if not value:
            return False, 'valor vazio'
        if len(value) < 8:
            return False, f'muito curto ({len(value)} chars, mínimo 8)'
        if any(c in value for c in ('\n', '\r', ' ', '\t')):
            return False, 'contém espaço ou quebra de linha'
        if not _VALID_MASKED.match(value):
            return False, (
                'contém caracteres inválidos para masking — '
                'use --username/--password para migrar via endpoint interno, '
                'ou --base64-fallback'
            )
        return True, ''

    # --- Persistência de falhas ---

    def _save_failed(self, entity_type, entity_id, entity_path, var_data):
        entry = {
            'entity_type': entity_type,
            'entity_id': entity_id,
            'entity_path': entity_path,
            'variable_data': var_data,
        }
        records = []
        if os.path.exists(FAILED_FILE):
            with open(FAILED_FILE, 'r', encoding='utf-8') as f:
                try:
                    records = json.load(f)
                except json.JSONDecodeError:
                    records = []

        key = var_data['key']
        env = var_data.get('environment_scope', '*')
        duplicate = any(
            r['entity_id'] == entity_id
            and r['variable_data']['key'] == key
            and r['variable_data'].get('environment_scope', '*') == env
            for r in records
        )
        if not duplicate:
            records.append(entry)
            with open(FAILED_FILE, 'w', encoding='utf-8') as f:
                json.dump(records, f, indent=2, ensure_ascii=False)
            self.logger.warning(f'    [💾] {key} — salvo em {FAILED_FILE}')

    # --- Sumário ---

    def print_summary(self):
        s = self.stats
        self.logger.info('=' * 60)
        self.logger.info('RESUMO DA MIGRAÇÃO')
        self.logger.info(f'  ✓  Já hidden (ignoradas):              {s["already_done"]}')
        self.logger.info(f'  ✓  Migradas com sucesso:              {s["migrated"]}')
        if s['migrated_base64'] > 0:
            self.logger.info(f'  ✓  Migradas com valor Base64:         {s["migrated_base64"]}')
        self.logger.info(f'  ⚠  Puladas (valor incompatível):      {s["skipped_invalid"]}')
        self.logger.info(f'  ✗  Falhas:                            {s["failed"]}')
        if s['migrated_base64'] > 0:
            self.logger.warning(f'  ⚠  {s["migrated_base64"]} variável(is) com Base64 — ajuste as pipelines')
        if s['failed'] > 0 or s['skipped_invalid'] > 0:
            self.logger.info(f'  📋 Verifique {FAILED_FILE} para itens não migrados')
        self.logger.info('=' * 60)
