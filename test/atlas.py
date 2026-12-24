"""CP Atlas checks. Usage: atlas.py [folder with index.html and atlas/]
Without a folder it builds /home/claude/attest from ui/index.src.html and small stubs."""
import json, os, re, sys, traceback
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
STUB_TOPICS = """window.CPA={domains:[{id:"alpha",t:"Alpha",c:"#3b82f6",x:"First area"},{id:"beta",t:"Beta",c:"#1f6f54",x:"Second area"}],topics:{
"alpha-one":{t:"One",d:"alpha",o:1,p:[],v:[["a/one.html","One moving"]]},
"alpha-two":{t:"Two",d:"alpha",o:2,p:["alpha-one"],v:[["a/one.html","Two A"],["a/two.html","Two B"]]},
"alpha-three":{t:"Three",d:"alpha",o:3,p:["alpha-one","alpha-two"],v:[]},
"beta-one":{t:"Beta one",d:"beta",o:1,p:["alpha-two"],v:[["a/two.html","Beta moving"]]},
"beta-two":{t:"Beta two",d:"beta",o:2,p:["beta-one"],v:[]}}};"""
STUB_STUDY = """(()=>{const T=i=>CPA.topics[i],B=(t,f)=>{const b=document.createElement("button");b.textContent=t;b.onclick=f;return b};
window.Study={brief:i=>"Brief of "+T(i).t,textOf:i=>"Idea\\nFull text of "+T(i).t,
search:q=>Object.keys(CPA.topics).filter(i=>T(i).t.toLowerCase().includes(q.toLowerCase())).map(i=>({id:i,title:T(i).t,domain:T(i).d})),
render(b,i,o){const d=document.createElement("div");d.className="st-body";d.textContent="Full text of "+T(i).t;d.style.height="1600px";const c=document.createElement("div");c.className="st-chips";c.append(...T(i).p.map(p=>B(T(p).t,()=>o.onTopic(p))));
const w=document.createElement("div");w.className="st-watch";w.append(...T(i).v.map(v=>B("Watch "+v[1],()=>o.onVisual(...v))));b.replaceChildren(w,d,c);b.dataset.study=i}}})();"""

def build_stub():
    out = Path("/home/claude/attest")
    (out / "atlas/v/a").mkdir(parents=True, exist_ok=True)
    page = (ROOT / "ui/index.src.html").read_text().replace("/*CLOUD*/", "").replace("/*FONTS*/", "")
    (out / "index.html").write_text(page)
    (out / "atlas/topics.js").write_text(STUB_TOPICS)
    (out / "atlas/study.js").write_text(STUB_STUDY)
    (out / "atlas/study.css").write_text(".st-chips button{padding:8px}")
    for n in ("one", "two"):
        (out / f"atlas/v/a/{n}.html").write_text(f"<!doctype html><title>{n}</title><p id=ok>{n}</p><button>Play</button><script>addEventListener('keydown',e=>e.key==='Escape'&&parent.postMessage({{type:'om-close'}},'*'))</script>")
    return out

DIR = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else build_stub()
URL = (DIR / "index.html").as_uri()
NATIVE = """if(window===top)window.Native={load:()=>localStorage.getItem('F')||'',save:j=>{localStorage.setItem('F',j);return true},bars(){},export(){},device:()=>'t',sync(){}};"""
CSP = "addEventListener('securitypolicyviolation',e=>console.error('CSP '+e.violatedDirective+' '+e.blockedURI));"
fails, count = [], 0

def run(browser, phone):
    who = "phone" if phone else "desktop"
    def ok(name, cond, info=""):
        global count
        count += 1
        if not cond: fails.append(f"{who}: {name}")
        print(("PASS " if cond else "FAIL ") + who + ": " + name + (f"  [{info}]" if info != "" and not cond else ""))
    ctx = browser.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True, device_scale_factor=2) if phone \
        else browser.new_context(viewport={"width": 1180, "height": 720})
    ctx.set_default_timeout(5000)
    if phone: ctx.add_init_script(NATIVE)
    ctx.add_init_script(CSP)
    ctx.add_init_script("try{localStorage.setItem('om.noauto','1')}catch{}")
    p, errs = ctx.new_page(), []
    p.on("pageerror", lambda e: errs.append("page: " + str(e)))
    p.on("console", lambda m: errs.append("console: " + m.text) if m.type in ("error", "warning") else None)
    p.on("requestfailed", lambda r: errs.append("request: " + r.url[:160]) if "ERR_ABORTED" not in (r.failure or "") else None)
    js, wait = p.evaluate, p.wait_for_timeout
    def until(expr):   # the page's CSP forbids wait_for_function
        for _ in range(100):
            if js(expr): return
            wait(50)
        raise TimeoutError(expr)
    press = lambda l: l.tap() if phone else l.click()
    btn = lambda name, scope="#panel": press(p.locator(scope).get_by_role("button", name=name, exact=True).first)
    def section(name, fn):
        try: fn()
        except Exception as e:
            ok(name + " (stopped)", False, str(e).split("\n")[0]); traceback.print_exc(limit=-1)
            try: js("closeFilm();closePanel();select(null)")
            except Exception: pass
    def load(first=False):
        p.goto(URL) if first else p.reload()
        until("typeof roots!=='undefined'&&roots.length>0"); wait(200)
    def visit(i):
        """Unfold, centre and really press a node."""
        js("i=>{if(film)closeFilm();if(panelKind)closePanel();cancelAnimationFrame(glide.f);V.z=1;jump(i);select(null)}", i); wait(700)
        b = js("i=>{const r=nodes[i].e.getBoundingClientRect();return[r.x+r.width/2,r.y+r.height/2]}", i)
        p.touchscreen.tap(*b) if phone else p.mouse.click(*b)
        wait(550)
    def add(name):
        js("select(null)"); press(p.locator("#bSet")); btn_tab = p.get_by_role("tab", name="Atlas"); press(btn_tab)
        p.get_by_role("button", name="Bring back all topics").wait_for(); btn(name); wait(500)
    alive = lambda: js("Object.keys(par).length")
    snap = lambda: js("JSON.stringify(Object.keys(par).sort().map(i=>[i,G(i,'t'),G(i,'p'),G(i,'b'),G(i,'r')]))")
    text = lambda s: p.locator(s).text_content()

    load(True)
    ok("nothing loads until it is needed", js("!window.CPA"))
    ok("starter node has no topic buttons", js("select('root');document.querySelector('#read .go').childElementCount===0"))
    js("needAtlas()"); until("atlasReady()")
    js("select(null)")
    dom = js("CPA.domains[0]"); N = js("Object.keys(CPA.topics).length"); ND = js("CPA.domains.length")
    n0 = js("Object.values(CPA.topics).filter(t=>t.d===CPA.domains[0].id).length")
    pick = js("""()=>{const T=CPA.topics,k=Object.keys(T),d=CPA.domains[0].id;return{
      one:k.find(i=>T[i].v.length===1),many:k.find(i=>T[i].v.length>1),none:k.find(i=>!T[i].v.length),
      pre:k.find(i=>T[i].p.some(q=>T[q]&&T[q].d===T[i].d)),leaf:k.filter(i=>T[i].d===d).sort((a,b)=>T[a].o-T[b].o).pop()}}""")
    nid = lambda t: js("t=>aid(t)", t)

    def adding():
        base = alive(); before = snap()
        add(dom["t"]); ok("one area adds root, area and its topics", alive() == base + 2 + n0, alive() - base)
        ok("closes the panel and says what it added", js("!panelKind") and str(n0 + 2) in text("#toast span"))
        s = snap(); add(dom["t"]); ok("same area twice adds nothing", snap() == s and "Already" in text("#toast span"))
        press(p.locator("#bUndo")); wait(300); ok("undo removes the area", snap() == before)
        press(p.locator("#bRedo")); wait(300); ok("redo brings it back", snap() == s); press(p.locator("#bUndo")); wait(300)
        add(dom["t"]); ok("area can be added again after undo", snap() == s, alive() - base)
        if snap() != s: js("redo()")
        add("Bring back all topics"); ok("all topics", alive() == base + 1 + ND + N, alive() - base)
        a = snap(); add("Bring back all topics"); ok("all topics twice adds nothing", snap() == a)
        press(p.locator("#bUndo")); wait(300); ok("undo removes only the last add", snap() == s)
        add("Bring back all topics"); ok("all topics again after undo", snap() == a, alive() - base)
        if snap() != a: js("redo()")
        ok("each topic is there once and sits in its own area", js("""()=>{const r=Object.keys(par).map(i=>G(i,'r')).filter(Boolean);
          const top=i=>{while(par[i]&&par[i]!==aid('root'))i=par[i];return i};
          return new Set(r).size===r.length&&r.length===Object.keys(CPA.topics).length&&Object.keys(CPA.topics).every(t=>top(aid(t))===aid('d:'+CPA.topics[t].d))}"""))
        ok("areas start folded", js("CPA.domains.every(d=>G(aid('d:'+d.id),'c')===true)"))
    section("adding", adding)

    def ids():
        bad = js("""()=>{const a=['root',...CPA.domains.map(d=>'d:'+d.id),...Object.keys(CPA.topics)].map(aid);
          return{dup:a.length-new Set(a).size,bad:[...a,...Object.keys(D)].filter(i=>i!=='@'&&!/^[A-Za-z0-9]{1,32}$/.test(i))}}""")
        ok("node ids: no collisions", bad["dup"] == 0, bad["dup"]); ok("node ids: 1 to 32 letters or digits", not bad["bad"], bad["bad"][:3])
        v = js("Object.values(CPA.topics).flatMap(t=>t.v.map(v=>v[0]))")
        lost = [x for x in v if not re.fullmatch(r"[\w.\-]+/[\w.\-]+\.html", x) or not (DIR / "atlas/v" / x).is_file()]
        ok("every animation path opens a real file", not lost, lost[:3])
        ok("prerequisites all exist", js("Object.values(CPA.topics).every(t=>t.p.every(q=>CPA.topics[q]))"))
        ok("every topic has text", js("Object.keys(CPA.topics).every(t=>Study.brief(t).trim()&&Study.textOf(t).trim())"))
    section("ids", ids)

    def deleting():
        i, n = nid(pick["leaf"]), alive()
        gone = js("i=>under(i).length", i); visit(i)
        press(p.locator("#bar").get_by_role("button", name="Delete")); wait(350)
        ok("delete a topic", alive() == n - gone)
        add(dom["t"]); ok("a deleted topic can be added again", alive() == n and js("i=>G(i,'r')", i) == pick["leaf"] and js("i=>!!par[i]", i))
    section("deleting", deleting)

    film_open = lambda: p.locator("#film").is_visible() and js("!!film")
    def reading():
        for kind in ("one", "many", "none"):
            t = pick[kind]
            if not t: continue
            visit(nid(t)); names = p.locator("#read .go button").all_text_contents()
            ok(f"reader shows atlas text ({kind})", js("t=>document.querySelector('#rt').textContent===Study.brief(t)", t) and p.locator("#read").is_visible())
            ok(f"reader buttons ({kind})", names == (["Proof and code"] if kind == "none" else ["Full animation", "Proof and code"]), names)
        t = pick["one"] or pick["many"]; way = 0
        for how in ("Escape", "close button", "omBack", "Escape inside the animation"):
            if phone and how.startswith("Escape i"): continue
            visit(nid(t)); btn("Full animation", "#read"); 
            if not pick["one"]: press(p.locator("#panel .st-watch button").first)
            wait(500)
            f = p.locator("#film iframe").element_handle().content_frame()
            ok(f"Watch opens the animation (before {how})", film_open() and "/atlas/v/" in f.url and len(f.locator("body").inner_text()) > 0)
            if how == "Escape": p.keyboard.press("Escape")
            elif how == "close button": press(p.locator("#film header button"))
            elif how == "omBack": ok("omBack reports it was used", js("omBack()") is True)
            else: f.locator("body").click(position={"x": 5, "y": 5}); p.keyboard.press("Escape")
            wait(300); ok(f"{how} closes the animation", not film_open() and js("!document.querySelector('#film iframe').getAttribute('src')"))
            if film_open(): js("closeFilm()")
            ok(f"node still selected after {how}", js("sel") == nid(t))
        visit(nid(t)); btn("Proof and code", "#read"); wait(200)
        ok("Proof and code opens the topic", js("panelKind") == "study" and len(text("#pb")) > 20)
        if pick["many"]:
            visit(nid(pick["many"])); btn("Full animation", "#read"); wait(200); press(p.locator("#panel .st-watch button").nth(1)); wait(400)
            ok("second animation opens from the topic", film_open()); js("omBack()"); ok("back returns to the topic", not film_open() and js("panelKind") == "study")
            js("omBack()"); ok("back again closes the topic", js("!panelKind"))
    section("reading", reading)

    def prerequisites():
        t = pick["pre"]; visit(nid(t)); btn("Proof and code", "#read"); wait(200)
        q = js("t=>CPA.topics[t].p[0]", t); chip = p.locator("#panel .st-chips button").first; chip.scroll_into_view_if_needed(); press(chip); wait(500)
        ok("prerequisite jumps to its node", js("sel") == nid(q) and js("i=>!!T[i]", nid(q)))
        ok("the panel shows the prerequisite", js("panelKind") == "study" and js("q=>document.querySelector('#ph h2').textContent===CPA.topics[q].t", q))
        ok("the prerequisite opens at its top", js("document.querySelector('#pb').scrollTop") == 0, js("document.querySelector('#pb').scrollTop"))
    section("prerequisites", prerequisites)

    def writing():
        t = pick["one"] or pick["many"]; i = nid(t); full = js("t=>Study.textOf(t)", t); D0 = js("JSON.stringify(D)")
        visit(i); press(p.locator("#bar").get_by_role("button", name="Write")); wait(200); box = p.locator("#wb")
        ok("Write shows the atlas text", box.input_value() == full)
        ok("opening Write saves nothing", js("JSON.stringify(D)") == D0)
        box.evaluate("e=>{e.focus();e.setSelectionRange(0,0)}"); p.keyboard.type("Mine. "); wait(250)
        other = js("([a,i])=>{const b=JSON.parse(a);return Object.keys(D).filter(k=>k!==i&&JSON.stringify(D[k])!==JSON.stringify(b[k]))}", [D0, i])
        ok("typing saves only this node's text", js("i=>G(i,'b')", i) == "Mine. " + full and not other and js("t=>Study.textOf(t)", t) == full)
        ok("Use atlas text appears once you type", p.get_by_role("button", name="Use atlas text").count() == 1)
        ok("typing keeps the focus", js("document.activeElement.id") == "wb")
        js("omBack()"); wait(150); ok("reader shows your version", text("#rt").startswith("Mine. "))
        press(p.locator("#bar").get_by_role("button", name="Write")); btn("Use atlas text"); wait(200)
        ok("Use atlas text restores", js("i=>G(i,'b')==null", i) and p.locator("#wb").input_value() == full)
        p.locator("#wb").evaluate("e=>{e.focus();e.setSelectionRange(0,0)}"); p.keyboard.type("Oops "); wait(100)
        js("document.activeElement.blur();undo()"); wait(200)
        ok("undo shows the atlas text again", p.locator("#wb").input_value() == js("([i,t])=>G(i,'b')||Study.textOf(t)", [i, t]))
        js("closePanel()"); js("i=>act(()=>put(i,'b',null))", i)
    section("writing", writing)

    own = js("()=>{const id=uid();act(()=>{put(id,'t','My node');put(id,'p',null);put(id,'o',99)});return id}")
    two = js("()=>{const id=uid();act(()=>{put(id,'t','Other node');put(id,'p',null);put(id,'o',100)});return id}")
    def linking():
        t = pick["one"] or pick["many"]; title = js("t=>CPA.topics[t].t", t)
        visit(own); ok("plain node: no topic buttons, usual hint", p.locator("#read .go button").count() == 0 and "No text yet" in text("#rt"))
        press(p.locator("#bar").get_by_role("button", name="Write")); wait(150)
        ok("plain node: empty Write, only Link and Add HTML offered", p.locator("#wb").input_value() == "" and p.locator("#pb .btns button").all_text_contents() == ["Link a CP topic", "Add HTML"])
        p.locator("#wb").fill("my words"); wait(100); ok("plain node: typing works", js("i=>G(i,'b')", own) == "my words"); p.locator("#wb").fill("")
        btn("Link a CP topic"); q = p.locator("#pb input"); q.fill("zzqqxx"); ok("search says when nothing matches", "Nothing found" in text("#pb"))
        q.fill(title); press(p.locator("#pb .res").first); wait(300)
        ok("linking keeps the name and shows the topic", js("i=>[G(i,'r'),G(i,'t')]", own) == [t, "My node"] and js("t=>document.querySelector('#rt').textContent===Study.brief(t)", t))
        press(p.locator("#bar").get_by_role("button", name="Write")); btn("Unlink"); wait(200)
        ok("unlinking leaves a plain node", js("i=>G(i,'r')==null&&G(i,'t')==='My node'", own) and p.locator("#wb").input_value() == "")
        js("closePanel()"); wait(200); ok("topic buttons go away", p.locator("#read .go button").count() == 0)
        if not phone:   # on a phone the panel covers the graph
            press(p.locator("#bar").get_by_role("button", name="Write")); btn("Link a CP topic"); js("i=>select(i)", two); wait(200)
            p.locator("#pb input").fill(title); press(p.locator("#pb .res").first); wait(200)
            ok("picking a topic links the selected node", js("i=>G(i,'r')", two) == t and js("i=>G(i,'r')==null", own))
        js("([a,b,t])=>{if(panelKind)closePanel();act(()=>{put(a,'r',t);put(b,'r',null)})}", [own, two, t])
    section("linking", linking)

    def reloading():
        a = snap(); js("select(null)"); wait(400); load()
        ok("reload keeps everything", snap() == a); ok("no undo left over", js("undoS.length") == 0)
        visit(own); until("atlasReady()"); wait(200)
        ok("a linked node shows its topic after reload", p.locator("#read .go button").count() > 0 and js("i=>document.querySelector('#rt').textContent===Study.brief(G(i,'r'))", own))
        load(); js("i=>{select(i);openPanel('write')}", own); until("atlasReady()"); wait(300)
        ok("Write opened before the atlas is ready fills in", js("i=>document.querySelector('#wb').value===Study.textOf(G(i,'r'))", own))
        js("closePanel()"); add("Bring back all topics"); ok("adding after reload adds nothing", snap() == a)
    section("reloading", reloading)
    ok("no page, CSP or loading errors", not errs, errs[:4])
    ctx.close()

with sync_playwright() as pw:
    b = pw.chromium.launch()
    for phone in (True, False): run(b, phone)
    b.close()
print(f"{count - len(fails)}/{count} passed"); [print("  FAILED", f) for f in fails]
sys.exit(bool(fails))
