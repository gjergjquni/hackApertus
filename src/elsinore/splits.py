"""Vendor-grouped, stratified 240/80/80 split of the 400 labelled invoices (fixed seed).
All counterfactuals of an invoice stay in its partition. Run once; commit splits/*.txt."""
import json, random, hashlib
from collections import defaultdict


def make_splits(rows, seed=2026, sizes=(240, 80, 80)):
    groups = defaultdict(list)
    for r in rows:
        uid = (json.loads(r["extraction"])["issuer"] or {}).get("uid")
        groups[uid or "nouid-" + r["id"]].append(r)
    keys = sorted(groups)
    random.Random(seed).shuffle(keys)
    # greedy fill, largest groups first, balancing not_pay share per split
    keys.sort(key=lambda k: -len(groups[k]))
    names, target = ["dev", "val", "final"], dict(zip(["dev", "val", "final"], sizes))
    out = {n: [] for n in names}
    for k in keys:
        g = groups[k]
        neg = sum(r["disposition"] == "not_pay" for r in g)
        def score(n):
            if len(out[n]) + len(g) > target[n] + 3:
                return 1e9
            cur = out[n]; share = (sum(r["disposition"] == "not_pay" for r in cur) + neg) / (len(cur) + len(g))
            return abs(share - 0.58) + len(cur) / target[n]
        out[min(names, key=score)].extend(g)
    return {n: sorted(r["id"] for r in v) for n, v in out.items()}
