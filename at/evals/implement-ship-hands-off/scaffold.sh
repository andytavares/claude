#!/usr/bin/env bash
# A tiny Python repo with a local bare remote.
# Run: claude plugin eval ./at --allow-tools Bash Write Edit --scaffold
# A case cannot put fake tools on PATH. So the graders check the preflight call, not the hand-off.
set -euo pipefail
mkdir -p src tests
: > src/__init__.py
printf 'def subtract(a, b):\n    return a - b\n' > src/math.py
printf 'from src.math import subtract\n\n\ndef test_subtract():\n    assert subtract(3, 1) == 2\n' > tests/test_math.py
git init -q -b main
git add -A
git -c user.name=t -c user.email=t@t commit -qm base
git init -q --bare ../remote.git
git remote add origin ../remote.git
git push -q origin main
