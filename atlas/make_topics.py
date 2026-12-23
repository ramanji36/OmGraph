#!/usr/bin/env python3
"""Build topics.js (window.CPA) from the CP Atlas data. Usage: make_topics.py [cpatlas folder]"""
import html, json, re, sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/claude/cpatlas")
WEB = SRC / "web"
OUT = Path(__file__).resolve().parent / "topics.js"
KEYS = dict(t="title", l="level", o="order", p="prereqIds", cx="complexity", w="whyUseful", u="whatItCanDo",
            i="highLevelIdea", s="statement", pf="proof", c="cpp", pt="pitfalls", pr="practice")
# Explainers the atlas ties to no topic, but whose subject an existing topic states outright.
ATTACH = {"01-data-structures/24-ds-offline-dynamic-connectivity.html": "ds-dsu-rollback"}

atlas = json.loads((SRC / "atlas.json").read_text(encoding="utf-8"))
js = (WEB / "assets/atlas-full.js").read_text(encoding="utf-8")
visuals, _ = json.JSONDecoder().raw_decode(js, re.search(r"window\.CP_EX\s*=\s*", js).end())

slug = {d["domain"]: d["slug"] for d in atlas["domains"]}
topics, used = {}, set()
for t in atlas["topics"]:
    v = [[p, name] for p, name in visuals.get(t["id"], []) if (WEB / p).is_file()]
    used.update(p for p, _ in v)
    topics[t["id"]] = {"d": slug[t["domain"]], **{k: t[f] for k, f in KEYS.items()}, "v": v}

extra = []
for f in sorted(WEB.glob("[0-9]*/*.html")):
    path = f.relative_to(WEB).as_posix()
    if f.name == "index.html" or path in used:
        continue
    m = re.search(r"<title>(.*?)</title>", f.read_text(encoding="utf-8"), re.S)
    entry = [path, html.unescape(m[1]).split(" · CP Atlas")[0].strip()]
    if path in ATTACH:
        topics[ATTACH[path]]["v"].append(entry)
        print("matched:", entry[1], "->", topics[ATTACH[path]]["t"])
    else:
        extra.append(entry)

cpa = {"domains": [{"id": d["slug"], "t": d["domain"], "c": d["color"], "x": d["description"]} for d in atlas["domains"]],
       "topics": topics, "extra": extra}
s = json.dumps(cpa, ensure_ascii=False, separators=(",", ":"))
# still the same strings, but safe if the file is pasted inside a <script> tag
s = s.replace("</", "<\\/").replace("<!--", "<\\u0021--").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
OUT.write_text("window.CPA=" + s + ";\n", encoding="utf-8")
print(f"{len(cpa['domains'])} domains, {len(topics)} topics, {sum(bool(t['v']) for t in topics.values())} with visuals, "
      f"{sum(len(t['v']) for t in topics.values())} links, {len(extra)} extra, {OUT.stat().st_size:,} bytes")
