#!/usr/bin/env python3
"""Comprueba que cada texto envuelto con t("…") tenga su traducción al inglés en src/en/*.ts.

Uso:  python3 scripts/check_i18n.py   (desde frontend/). Termina con error si falta alguna.
"""
import glob
import os
import re
import sys

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PAIR = re.compile(r'"((?:[^"\\]|\\.)*)"\s*:\s*"((?:[^"\\]|\\.)*)"')
en = {}
for f in glob.glob("src/en/*.ts"):
    for k, v in PAIR.findall(open(f, encoding="utf-8").read()):
        en[k] = v
missing = set()
for f in glob.glob("src/*.ts*"):
    if f.endswith("i18n.ts"):
        continue
    for m in re.finditer(r'\bt\(\s*"((?:[^"\\]|\\.)*)"', open(f, encoding="utf-8").read()):
        if m.group(1) not in en:
            missing.add((f, m.group(1)))
for f, k in sorted(missing):
    print(f"FALTA en inglés  {f}: {k[:90]}")
print(f"{len(en)} traducciones; {len(missing)} faltan")
sys.exit(1 if missing else 0)
