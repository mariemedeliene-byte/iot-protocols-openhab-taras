"""Друкує таблицю результатів тестів з JSON (скорочені докази)."""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8")
rows = []
for p in sys.argv[1:]:
    rows += json.load(open(p, encoding="utf-8"))
rows.sort(key=lambda r: (r["id"][0], r["id"]))
for r in rows:
    print("%-4s %-5s %s" % (r["id"], r["result"], r["title"][:100]))
print("Усього: %d, PASS: %d, FAIL: %d" % (len(rows), sum(r["result"] == "PASS" for r in rows), sum(r["result"] == "FAIL" for r in rows)))
