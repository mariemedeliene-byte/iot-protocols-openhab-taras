"""Останні записи журналу openHAB, створені правилами емулятора (для знімка вікна).
Використання: python tests/showlog.py [кількість]"""
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
n = int(sys.argv[1]) if len(sys.argv) > 1 else 28
lines = [l.rstrip("\n") for l in open("D:/tools/oh_pr3/userdata/logs/openhab.log", encoding="utf-8", errors="replace") if "model.script" in l]
for l in lines[-n:]:
    l = re.sub(r"\[[\w.]*model\.script\.(\w+)\s*\]", r"[\1]", l)
    print(l[:168])
