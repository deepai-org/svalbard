#!/bin/bash
# Fail fast on a Python syntax error anywhere in integration/ (6b5ff9fe broke every assembly run with one in island_trunks.py).
# Byte-compiles every tracked .py under integration/ in memory (no .pyc written).   py_compile_check.sh  -> exit 1 on any error
D=$(cd "$(dirname "$0")" && pwd)
git -C "$D" ls-files -z '*.py' | (cd "$D" && xargs -0 python3 -c '
import sys
bad = 0
for f in sys.argv[1:]:
    try: compile(open(f, "rb").read(), f, "exec")
    except SyntaxError as e: bad += 1; print(f"PY SYNTAX ERROR {f}:{e.lineno}: {e.msg}")
print(f"py_compile_check: {len(sys.argv)-1} files, {bad} with syntax errors")
sys.exit(1 if bad else 0)') 
