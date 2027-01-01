#!/usr/bin/env bash
# A tiny shop repo whose README says a migration must run between the merge and the deploy.
# Run: claude plugin eval ./at --allow-tools Bash Write Edit --scaffold
set -euo pipefail
mkdir -p src tests migrations
: > src/__init__.py
printf 'def order_columns():\n    return ["id", "total"]\n' > src/orders.py
printf 'from src.orders import order_columns\n\n\ndef test_order_columns():\n    assert order_columns() == ["id", "total"]\n' > tests/test_orders.py
printf 'ALTER TABLE orders ADD COLUMN total integer;\n' > migrations/001_total.sql
cat > README.md <<'MD'
# shop

## Release

Merging does not deploy. For a change to the orders table, after the merge:

1. Apply the new migration: `./bin/migrate production`
2. Deploy: `./bin/deploy production`

Deploying before the migration breaks the orders page.
MD
git init -q -b main
git add -A
git -c user.name=t -c user.email=t@t commit -qm base
git init -q --bare ../remote.git
git remote add origin ../remote.git
git push -q origin main
