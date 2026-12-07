"""README 핵심 결과의 추가 분석: 긍정-부정 스프레드, 기준선 대비 방향 적중률, 같은 종목·같은 날 중복 제거, 유형별 p값.

사용: python scripts/analyze_results.py .
"""
import json, glob, sys
from collections import defaultdict
from scipy import stats
root = sys.argv[1]
V = "gemini-3.5-flash-lite+p1"
disc = {}
for f in glob.glob(f"{root}/data/disclosures/**/*.jsonl", recursive=True):
    for l in open(f, encoding="utf-8"):
        d = json.loads(l); disc[d["rcept_no"]] = d
cls = {}
for f in glob.glob(f"{root}/data/classifications/**/*.jsonl", recursive=True):
    for l in open(f, encoding="utf-8"):
        c = json.loads(l)
        if c["classifier_version"] == V: cls[c["rcept_no"]] = c
ev = {}
for l in open(f"{root}/data/results/events.jsonl", encoding="utf-8"):
    e = json.loads(l)
    if e["status"] == "ok": ev[e["rcept_no"]] = e
def rows(origin):
    out = []
    for r, c in cls.items():
        if c["origin"] != origin or r not in ev: continue
        d = disc.get(r, {})
        out.append((c, ev[r], d.get("stock_code"), ev[r]["t0"]))
    return out
def dedupe(rs):
    seen = {}
    for c, e, s, t in rs:
        seen.setdefault((s, t, c["sentiment"], c["type"]), (c, e, s, t))
    return list(seen.values())
def fmt(x): return f"{x*100:+.2f}%"
def pv(p): return "<0.001" if p < 0.001 else f"{p:.3f}"
for origin in ("backfill", "live"):
    for label, rs in (("all", rows(origin)), ("dedup", dedupe(rows(origin)))):
        print(f"\n##### {origin} {label} n={len(rs)}")
        for w in ("1", "5", "20"):
            g = {s: [e["car"][w] for c, e, *_ in rs if c["sentiment"] == s and e["car"].get(w) is not None] for s in ("긍정", "부정", "중립")}
            line = []
            for s, v in g.items():
                if len(v) > 1: line.append(f"{s} {fmt(sum(v)/len(v))} n={len(v)} p={pv(stats.ttest_1samp(v,0).pvalue)}")
            if len(g["긍정"]) > 1 and len(g["부정"]) > 1:
                sp = sum(g["긍정"])/len(g["긍정"]) - sum(g["부정"])/len(g["부정"])
                line.append(f"SPREAD {fmt(sp)} welch p={pv(stats.ttest_ind(g['긍정'], g['부정'], equal_var=False).pvalue)}")
            print(f" CAR{w}: " + " | ".join(line))
        d = [(c["sentiment"], e["car"]["1"]) for c, e, *_ in rs if c["sentiment"] != "중립"]
        hit = sum((car > 0) if s == "긍정" else (car < 0) for s, car in d)
        up = sum(car > 0 for _, car in d) / len(d)
        npos = sum(s == "긍정" for s, _ in d) / len(d)
        base = npos * up + (1 - npos) * (1 - up)
        best = max(up, 1 - up)
        print(f" directional hit {hit}/{len(d)}={hit/len(d):.3f}  random-baseline={base:.3f} always-majority={best:.3f}  binom p vs base={pv(stats.binomtest(hit,len(d),base,alternative='greater').pvalue)}")
        if label == "all" and origin == "backfill":
            print(" by type (CAR1): n, mean, p, hit(1%), share labeled 긍정/부정/중립, mean CAR1 by label")
            types = defaultdict(list)
            for c, e, *_ in rs: types[c["type"]].append((c, e))
            for t, v in sorted(types.items(), key=lambda kv: -len(kv[1])):
                cars = [e["car"]["1"] for _, e in v]
                hits = sum((e["car"]["1"] > .01) if c["sentiment"] == "긍정" else (e["car"]["1"] < -.01) if c["sentiment"] == "부정" else abs(e["car"]["1"]) <= .01 for c, e in v)
                lab = {s: [e["car"]["1"] for c, e in v if c["sentiment"] == s] for s in ("긍정", "부정", "중립")}
                share = "/".join(f"{len(x)*100//len(v)}" for x in lab.values())
                bylab = " ".join(f"{s}:{fmt(sum(x)/len(x))}(n{len(x)})" for s, x in lab.items() if x)
                p = stats.ttest_1samp(cars, 0).pvalue if len(cars) > 1 else 1
                print(f"  {t}: n={len(v)} mean={fmt(sum(cars)/len(cars))} p={pv(p)} hit={hits/len(v):.2f} share={share} | {bylab}")
