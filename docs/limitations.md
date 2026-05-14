# Limitações Conhecidas

## 1. Imutabilidade do Atributo `hidden`

**Causa:** A API REST do GitLab não permite atualizar o atributo `hidden`/`masked_and_hidden` de uma variável existente via PATCH.

**Impacto:** A migração exige delete + create, criando uma janela de indisponibilidade da variável (tipicamente < 1 segundo).

**Mitigação:** O script opera fora de horários de execução de pipelines críticos, e o rollback automático minimiza o tempo de ausência em caso de falha.

---

## 2. Restrições de Valor para `masked_and_hidden`

**Causa:** O GitLab impõe validações mais estritas no modo `masked_and_hidden` do que no modo `masked` simples. Valores aceitos pela UI como `masked` podem ser rejeitados pela API para `masked_and_hidden`.

**Caracteres problemáticos confirmados:**
- `{` e `}` (estruturas JSON ou dicionários Python)
- `'` (aspas simples)
- `:` em certas posições

**Exemplo de valor rejeitado:**
```
{'host': 'mongo.interna', 'port': 27017}
```

**Impacto:** Variáveis com esses valores são puladas (se detectadas pela validação local) ou falham após deleção (gerando entrada em `failed_variables.json`).

**Workaround:** Converter o valor para Base64 antes da migração:
```bash
echo -n "{'host': 'mongo.interna'}" | base64
```

---

## 3. Requisito de Versão do GitLab

**Causa:** O atributo `masked_and_hidden` foi introduzido no GitLab 17.4.

**Impacto:** Em versões anteriores, a API ignora ou rejeita o campo. A migração pode parecer bem-sucedida mas as variáveis não ficarão ocultas.

**Verificação:**
```bash
curl https://gitlab.empresa.com/api/v4/version \
  --header "PRIVATE-TOKEN: <token>"
```

---

## 4. Certificados SSL Auto-assinados

**Causa:** Ambientes corporativos frequentemente usam certificados internos não reconhecidos por padrão.

**Impacto:** Conexões falham com `SSLError` se `--ssl-verify` não for definido como `False`.

**Mitigação:** Use `--ssl-verify False` ou configure a variável `GITLAB_VERIFY_SSL=False`. Isso desabilita a verificação e suprime os warnings do urllib3.

---

## 5. Sem Suporte a `requirements.txt`

**Causa:** O projeto não tem arquivo `requirements.txt` com versões pinadas.

**Impacto:** Instalações em ambientes diferentes podem usar versões distintas de `python-gitlab`, potencialmente introduzindo comportamentos inesperados.

**Workaround:** Gerar um arquivo de dependências após instalar:
```bash
pip freeze > requirements.txt
```

---

## 6. `failed_variables.json` Não É Thread-Safe

**Causa:** A escrita no arquivo de falhas usa operações de leitura-modificação-escrita sem lock.

**Impacto:** Executar múltiplas instâncias do script em paralelo pode corromper o arquivo.

**Mitigação:** Execute o script sequencialmente, um grupo raiz por vez.

---

## 7. Travessia Recursiva Sem Limite de Profundidade

**Causa:** `migrate_group_variables()` chama a si mesma para cada subgrupo sem limite configurável.

**Impacto:** Hierarquias muito profundas ou com muitos subgrupos podem consumir muita memória (call stack Python) ou demorar horas.

**Mitigação:** Para hierarquias grandes, execute a migração por subgrupo em vez do grupo raiz completo.
