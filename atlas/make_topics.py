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

# Topics written from the explainers' own text (extra_topics.json), after the atlas's 358.
have = {e[0] for e in extra}
for n, t in enumerate(json.loads((OUT.parent / "extra_topics.json").read_text(encoding="utf-8")), len(topics) + 1):
    assert t["id"] not in topics and t["v"][0][0] in have and all(q in topics for q in t["p"]), t["id"]
    topics[t["id"]] = {**{k: t[k] for k in ("d", *KEYS) if k != "o"}, "o": n, "v": t["v"]}
    extra = [e for e in extra if e[0] != t["v"][0][0]]

# Animations made later, one file per topic: new/<folder>/<topic id>.html, copied next to the others.
for f in sorted((OUT.parent / "new").glob("*/*.html")):
    text, rel = f.read_text(encoding="utf-8"), f.relative_to(OUT.parent / "new").as_posix()
    tid = re.search(r'<meta name="topic" content="([^"]+)"', text)[1]
    title = html.unescape(re.search(r"<title>(.*?)</title>", text, re.S)[1]).split(" · CP Atlas")[0].strip()
    topics[tid]["v"].append([rel, title])
    dst = OUT.parent / "v" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")

# Corrections to the atlas text: fixes*.json, {topic id: {short field: new value}}.
for f in sorted(OUT.parent.glob("fixes*.json")):
    for tid, fields in json.loads(f.read_text(encoding="utf-8")).items():
        assert set(fields) <= set(KEYS) - {"o", "p"}, (f.name, tid, fields.keys())
        for k, val in fields.items():
            assert type(val) is type(topics[tid][k]), (tid, k)
            topics[tid][k] = val

# Plain-text powers become real superscripts. "x^1" and digit^digit stay: there ^ can mean XOR.
SUP = dict(zip("0123456789+-nik()", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻ⁿⁱᵏ⁽⁾"))
def sup(m):
    return "".join(SUP[c] for c in m[1])
def powers(x):
    if isinstance(x, list): return [powers(y) for y in x]
    if isinstance(x, dict): return {k: powers(y) for k, y in x.items()}
    if not isinstance(x, str) or "XOR" in x.upper(): return x
    x = re.sub(r"\^\{([0-9+\-nik()]{1,12})\}", sup, x)
    x = re.sub(r"(?<=[A-Za-zφπσμλαωζ)])\^([2-9]|[1-9][0-9]+)(?![\w^.])", sup, x)
    return re.sub(r"(?<![\w.^])(?<=10)\^([0-9]+)(?![\w^.])|(?<=\b10)\^([0-9]+)(?![\w^])", lambda m: "".join(SUP[c] for c in (m[1] or m[2])), x)
for t in topics.values():
    for k in KEYS.keys() - {"o", "p", "c", "t", "l"}:
        t[k] = powers(t[k])

cpa = {"domains": [{"id": d["slug"], "t": d["domain"], "c": d["color"], "x": d["description"]} for d in atlas["domains"]],
       "topics": topics, "extra": extra}
s = json.dumps(cpa, ensure_ascii=False, separators=(",", ":"))
# still the same strings, but safe if the file is pasted inside a <script> tag
s = s.replace("</", "<\\/").replace("<!--", "<\\u0021--").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
OUT.write_text("window.CPA=" + s + ";\n", encoding="utf-8")
print(f"{len(cpa['domains'])} domains, {len(topics)} topics, {sum(bool(t['v']) for t in topics.values())} with visuals, "
      f"{sum(len(t['v']) for t in topics.values())} links, {len(extra)} extra, {OUT.stat().st_size:,} bytes")
