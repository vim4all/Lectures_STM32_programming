#!/bin/sh
# Генерація і виконання зошитів: tools/build/run.sh L05 [L06 …]  (Lab1 … Lab4 — лабораторні роботи)
cd "$(dirname "$0")" || exit 1
R=$(cd ../../.. && pwd)
export LD_LIBRARY_PATH="$R/lib" PYTHONWARNINGS=ignore MPLBACKEND=module://matplotlib_inline.backend_inline
for n in "$@"; do IPYTHONDIR="${TMPDIR:-/tmp}/ipy_$n" "$R/.venv/bin/python" "$n.py" || exit 1; done
