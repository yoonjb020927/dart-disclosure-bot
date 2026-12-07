"""현재 프롬프트로 지난 1년 유상증자·CB 공시 무작위 80건(seed 7)을 분류해 p1과 비교합니다.

사용: python scripts/compare_prompt_sample.py . out.jsonl   (Gemini 8회 호출)
"""
import json, glob, random, sys
from pathlib import Path
from dotenv import load_dotenv
root = Path(sys.argv[1]); load_dotenv(root / ".env")
from dartbot import config, storage
from dartbot.dart_client import DartClient
from dartbot.llm.gemini import GeminiClassifier
from dartbot.classify_runner import _prepare
P1 = "gemini-3.5-flash-lite+p1"
TYPES = ("유상증자", "전환사채·신주인수권부사채 발행")
cls = {c.rcept_no: c for c in storage.load_classifications(root / "data") if c.classifier_version == P1 and c.origin == "backfill"}
ev = {}
for l in open(root / "data/results/events.jsonl", encoding="utf-8"):
    e = json.loads(l)
    if e["status"] == "ok": ev[e["rcept_no"]] = e["car"]["1"]
disc = {d.rcept_no: d for d in storage.load_disclosures(root / "data")}
rng = random.Random(7)
sample = []
for t in TYPES:
    pool = sorted(r for r, c in cls.items() if c.type == t and r in ev and r in disc)
    sample += rng.sample(pool, 40)
dart, clf = DartClient(), GeminiClassifier()
out = []
for i in range(0, len(sample), 10):
    prepared = {r: _prepare(disc[r], dart) for r in sample[i:i+10]}
    prepared = {r: p for r, p in prepared.items() if p}
    res, failed = clf.classify_batch([p[0] for p in prepared.values()])
    for o in res: out.append({"rcept_no": o.rcept_no, "type": cls[o.rcept_no].type, "p1": cls[o.rcept_no].sentiment, "p2": o.sentiment, "car1": ev[o.rcept_no], "why": o.rationale})
    print(f"batch {i//10+1}: ok={len(res)} failed={len(failed)}", flush=True)
Path(sys.argv[2]).write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in out), encoding="utf-8")
for t in TYPES:
    rs = [x for x in out if x["type"] == t]
    print(f"\n== {t} n={len(rs)} mean CAR1 {sum(x['car1'] for x in rs)/len(rs)*100:+.2f}%")
    for v in ("p1", "p2"):
        line = []
        for s in ("긍정", "부정", "중립"):
            c = [x["car1"] for x in rs if x[v] == s]
            line.append(f"{s} {len(c)}건" + (f" {sum(c)/len(c)*100:+.2f}%" if c else ""))
        d = [x for x in rs if x[v] != "중립"]
        hit = sum((x["car1"] > 0) == (x[v] == "긍정") for x in d)
        print(f"  {v}: " + " | ".join(line) + f" | 방향적중 {hit}/{len(d)}")
