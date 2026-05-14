# Visão Geral

## O que é

Ferramenta CLI em Python que migra variáveis de CI/CD do GitLab do estado `masked` para `masked_and_hidden` em toda a hierarquia de um grupo raiz (grupos, subgrupos e projetos).

## Por que existe

A partir do GitLab 17.4, o atributo `hidden` foi introduzido para variáveis mascaradas. Ele impede que o valor seja exibido na interface, mesmo para administradores. Contudo, o atributo é **imutável via API**: variáveis existentes não podem ser simplesmente atualizadas — precisam ser **deletadas e recriadas** com `masked_and_hidden=True`.

Este script automatiza esse processo de forma segura, com validação prévia, rollback automático e persistência de falhas para recuperação manual.

## O que o script faz

1. Autentica no GitLab via Personal Access Token.
2. Percorre recursivamente o grupo raiz → subgrupos → projetos.
3. Para cada variável `masked` que ainda **não** é `masked_and_hidden`:
   - Valida se o valor é compatível com as regras de masking da API.
   - Se válido: deleta e recria com `masked_and_hidden=True`.
   - Se a recriação falhar: tenta rollback para o estado original.
   - Se o rollback também falhar: persiste os dados no arquivo `failed_variables.json`.
4. Gera log detalhado em `migration.log` e no stdout.

## O que o script **não** faz

- Não altera variáveis que já são `masked_and_hidden`.
- Não toca em variáveis que não são `masked`.
- Não migra variáveis cujos valores contêm caracteres rejeitados pela API do GitLab para o modo `hidden` (ex.: valores com `{`, `}`, aspas simples em estruturas JSON-like).
