#!/bin/bash
# Põe o código de conexão num ramo separado (repositório privado) pra Claude ler na hora e passar pra Lella.
cd "$(dirname "$0")/.." || exit 0
blob=$(git hash-object -w wa_codigo.txt)
tree=$(printf '100644 blob %s\tcodigo.txt\n' "$blob" | git mktree)
c=$(git commit-tree "$tree" -m "código de conexão do WhatsApp")
git push -qf origin "$c:refs/heads/wa-codigo"
