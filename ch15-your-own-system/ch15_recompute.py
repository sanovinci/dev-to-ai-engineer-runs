import json, re
from collections import defaultdict

def doc(label):
    m = re.match(r"[A-Z]{3}-\d+", label)
    return m.group(0) if m else None

chars, foreign = defaultdict(list), defaultdict(list)

for line in open("ch4-retrieval-2026-08-29.jsonl"):
    rec = json.loads(line)
    if "top5" not in rec or not rec["scored"]:
        continue
    top3 = rec["top5"][:3]
    cfg = rec["config"]
    chars[cfg].append(sum(c["end"] - c["start"] for c in top3))
    gold_doc = doc(rec["gold"]["label"])
    if any(c["gold"] and doc(c["label"]) not in (None, gold_doc)
           for c in top3):
        foreign[cfg].append(rec["question_number"])

for cfg in chars:
    print(cfg, sorted(set(chars[cfg])), len(foreign[cfg]), foreign[cfg])
