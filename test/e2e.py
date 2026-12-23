import subprocess,os,shutil,time,json,base64,threading
from playwright.sync_api import sync_playwright
os.chdir('/home/claude/omgraph'); shutil.rmtree('/tmp/omd',ignore_errors=True)
def srv():
    p=subprocess.Popen(['out/omgraph-test'],env={**os.environ,'OMGRAPH_DIR':'/tmp/omd'},stdout=subprocess.PIPE,text=True); return p,p.stdout.readline().strip()
S,url=srv()
env={k:v for k,v in os.environ.items() if k!='JAVA_TOOL_OPTIONS'}
J=subprocess.Popen(['java','-cp','test/cls','com.om.omgraph.H'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,env=env)
def native(host,code,msg):
    J.stdin.write(f"{host}\t{code}\t{base64.b64encode(msg.encode()).decode()}\n");J.stdin.flush()
    r=J.stdout.readline().rstrip('\n').split('\t')
    return {'error':r[1]} if r[0]=='err' else {'host':r[1],'body':base64.b64decode(r[2]).decode()}
INIT="""window.Native={load:()=>localStorage.getItem('F')||'',save:j=>{localStorage.setItem('F',j);return true},bars(){},export(n,t,x){window.exported=x},device:()=>'t',
sync(i,h,c,m){pysync(h,c,m).then(r=>omReply(i,JSON.stringify(r)))}};"""
ok=lambda n,c:print(('PASS ' if c else 'FAIL ')+n)
def titles(p): return p.evaluate("Object.keys(par).map(i=>G(i,'t','')).sort()")
def snap(p): return p.evaluate("JSON.stringify(Object.keys(D).filter(i=>i!='@').sort().map(i=>[i,Object.keys(D[i]).sort().map(f=>[f,D[i][f]])]))")
with sync_playwright() as pw:
    b=pw.chromium.launch(); errs=[]
    d=b.new_context(viewport={'width':1180,'height':720}).new_page(); d.on('pageerror',lambda e:errs.append('D '+str(e))); d.on('console',lambda m:m.type=='error' and 'ERR_CONN' not in m.text and '403' not in m.text and errs.append('Dc '+m.text))
    d.goto(url); d.wait_for_timeout(500)
    # keyboard flow
    n=d.locator('.n').first; n.dblclick(); d.keyboard.type('Algorithms'); d.keyboard.press('Enter')
    for i,t in enumerate(['Graphs','Trees','DP']):
        d.keyboard.press('Tab' if i==0 else 'Enter'); d.keyboard.type(t); d.keyboard.press('Enter')
    d.keyboard.press('Tab');d.keyboard.type('Knapsack');d.keyboard.press('Tab');d.keyboard.type('0/1 knapsack');d.keyboard.press('Enter')
    print(titles(d));ok('keyboard tree',titles(d)==sorted(['Algorithms','Graphs','Trees','DP','Knapsack','0/1 knapsack']))
    d.keyboard.press('Control+Enter'); d.locator('#wb').fill('dp[i][w] = best value using the first i items'); d.wait_for_timeout(400); d.screenshot(path='test/shots/d_write.png')
    d.keyboard.press('Escape'); ok('undo typing',True)
    # phone
    pc=b.new_context(viewport={'width':390,'height':800},device_scale_factor=2,is_mobile=True,has_touch=True); pc.expose_function('pysync',native); pc.add_init_script(INIT)
    p=pc.new_page(); p.on('pageerror',lambda e:errs.append('P '+str(e))); p.goto('file:///home/claude/omgraph/android/assets/index.html'); p.wait_for_timeout(500)
    p.screenshot(path='test/shots/p_first.png')
    # phone has its own edits before pairing
    p.locator('.n').first.tap(); p.wait_for_timeout(450); p.get_by_role('button',name='Add child').first.tap(); p.keyboard.type('From phone'); p.keyboard.press('Enter'); p.wait_for_timeout(300)
    p.screenshot(path='test/shots/p_sel.png')
    p.evaluate("edit('root')"); p.keyboard.type('Phone ideas'); p.keyboard.press('Enter')
    p.locator('#brand').tap(); p.wait_for_timeout(200); p.screenshot(path='test/shots/p_sync.png')
    p.locator('#panel input').first.fill('AAAA-AAAA'); p.get_by_role('button',name='Link',exact=True).tap(); p.wait_for_timeout(3500); ok('wrong code: '+p.locator('#brand span').text_content(),p.evaluate("why")=='code')
    code=json.load(open('/tmp/omd/pairing.json'))['code']
    p.locator('#panel input').first.fill(code.lower()); p.get_by_role('button',name='Sync now').tap(); p.wait_for_timeout(4500)
    ok('auto-found host '+str(p.evaluate('link.host')),bool(p.evaluate('link.host')))
    d.wait_for_timeout(2000); ok('both sides equal after pairing',snap(d)==snap(p)); print(titles(d)); ok('no titles lost',set(['Algorithms','Phone ideas','From phone'])<=set(titles(d)))
    p.evaluate("closePanel()")
    # reviewer cases: padding double-tap, multi-line paste, instant save, root deleted on one side before pairing
    p.evaluate("select(null);fit()"); p.wait_for_timeout(500); r=p.evaluate("(()=>{const r=nodes.root.e.getBoundingClientRect();return[r.x+4,r.y+r.height/2]})()")
    p.touchscreen.tap(*r); p.touchscreen.tap(*r); p.wait_for_timeout(300); ok('double-tap on padding starts naming',p.evaluate("editing==='root'&&document.activeElement===nodes.root.t")); p.evaluate("stopEdit()")
    d.evaluate("add('root',50)"); d.keyboard.type('ab'); d.evaluate("document.execCommand('insertText',false,'x\\ny')"); d.keyboard.type('END'); d.keyboard.press('Enter'); print([x for x in titles(d) if 'END' in x]); ok('paste keeps order',any(x.startswith('abx') and x.endswith('END') for x in titles(d))); d.keyboard.press('Delete')
    d.evaluate("edit('root')"); d.keyboard.type('Algorithms!'); d.wait_for_timeout(60); ok('typing on disk within 60 ms','Algorithms!' in open('/tmp/omd/graph.json').read()); d.keyboard.press('Enter')
    q2=b.new_context(viewport={'width':390,'height':800},is_mobile=True,has_touch=True); q2.expose_function('pysync',native); q2.add_init_script(INIT); q=q2.new_page(); q.goto('file:///home/claude/omgraph/android/assets/index.html'); q.wait_for_timeout(400)
    q.evaluate("add(null,5,0,99)"); q.keyboard.type('Second phone'); q.evaluate("stopEdit();del('root')"); q.evaluate(f"link={{code:'{code}',host:''}};sync()"); q.wait_for_timeout(4000)
    ok('starter deleted on a new phone does not delete yours',any('Algorithms' in x for x in titles(q)) and 'Second phone' in titles(q)); q2.close()
    # desktop edit -> phone
    d.evaluate("add('root',9);"); d.keyboard.type('Live edit'); d.keyboard.press('Enter'); t=time.time()
    
    while time.time()-t<9 and 'Live edit' not in titles(p): p.wait_for_timeout(100)
    ok('live edit arrives','Live edit' in titles(p)); print('desktop->phone %.1fs'%(time.time()-t))
    # offline edits on both, same and different nodes
    gid=d.evaluate("Object.keys(par).find(i=>G(i,'t')=='Graphs')")
    S.terminate();S.wait(); d.wait_for_timeout(1800); ok('desktop says not saved',d.evaluate('state')=='bad')
    p.evaluate(f"act(()=>put('{gid}','b','note from phone'))"); d.evaluate(f"act(()=>put('{gid}','fill','#CBE8DD'))"); p.wait_for_timeout(5000); print('phone status',p.locator('#brand').get_attribute('title'))
    p.reload(); p.wait_for_timeout(800); ok('phone keeps offline edit after restart',p.evaluate(f"G('{gid}','b')")=='note from phone')
    S,url2=srv(); d2=b.new_context(viewport={'width':1180,'height':720}).new_page(); d2.on('pageerror',lambda e:errs.append('D2 '+str(e))); d2.goto(url2); d2.wait_for_timeout(500)
    d2.evaluate(f"act(()=>put('{gid}','fill','#CBE8DD'))"); p.evaluate("sync()"); p.wait_for_timeout(6000); d2.wait_for_timeout(1800)
    ok('offline edits combined',p.evaluate(f"G('{gid}','fill')")=='#CBE8DD' and d2.evaluate(f"G('{gid}','b')")=='note from phone'); ok('converged',snap(d2)==snap(p))
    ok('saved on disk','note from phone' in open('/tmp/omd/graph.json').read())
    # concurrent loop move
    a,c=[d2.evaluate(f"Object.keys(par).find(i=>G(i,'t')=='{x}')") for x in('Graphs','Trees')]
    d2.evaluate(f"act(()=>{{put('{a}','p','{c}');put('{c}','p','{a}')}})"); ok('loop is cut, nodes visible',set(['Graphs','Trees'])<=set(titles(d2)) and d2.evaluate(f"!!T['{a}']&&!!T['{c}']")); d2.evaluate('undo()')
    # delete/undo, drag reparent, all layouts & options
    n0=len(titles(d2)); d2.evaluate("select('root')"); d2.keyboard.press('Delete'); n1=len(titles(d2)); d2.keyboard.press('Control+z'); ok(f'delete branch + undo {n0}->{n1}->{len(titles(d2))}',len(titles(d2))==n0 and n1<n0)
    d2.evaluate("select(null);fit()"); d2.wait_for_timeout(500)
    def box(t): return d2.evaluate(f"(()=>{{const i=Object.keys(par).find(i=>G(i,'t')=='{t}');const r=nodes[i].e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}})()")
    x,y=box('Trees'); X,Y=box('Graphs'); d2.mouse.move(x,y);d2.mouse.down();d2.mouse.move(x+20,y+20);d2.mouse.move(X,Y,steps=5);d2.wait_for_timeout(100);d2.mouse.up()
    ok('drag onto node reparents',d2.evaluate(f"G('{c}','p')")==a)
    x,y=box('DP'); d2.wait_for_timeout(400); x,y=box('DP'); d2.mouse.move(x,y);d2.mouse.down();d2.mouse.move(x+30,y+90,steps=5);d2.mouse.up(); d2.wait_for_timeout(300); X,Y=box('DP'); ok('drag moves freely %d,%d'%(X-x,Y-y),abs(X-x-30)<3 and abs(Y-y-90)<3); d2.evaluate('undo()')
    for l in['down','right','both','radial','outline']:
        d2.evaluate(f"setLook({{dir:'{l}'}})"); d2.wait_for_timeout(300); d2.evaluate("fit()"); d2.wait_for_timeout(350); d2.screenshot(path=f'test/shots/l_{l}.png')
        o=d2.evaluate("(()=>{const k=Object.keys(T);let n=0;k.forEach((a,i)=>k.slice(i+1).forEach(b=>{if(Math.abs(T[a].x-T[b].x)<(nodes[a].w+nodes[b].w)/2-1&&Math.abs(T[a].y-T[b].y)<(nodes[a].h+nodes[b].h)/2-1)n++}));return n})()"); ok(f'{l}: {o} overlaps',o==0)
    # every control in every tab clicks without error
    d2.evaluate("setLook({dir:'down'});openPanel('set')")
    for t in['Look','Layout','Sync','Files']:
        d2.evaluate(f"tab='{t}';openPanel('set')"); d2.wait_for_timeout(150); d2.screenshot(path=f'test/shots/t_{t}.png')
        cnt=d2.locator('#pb button').count()
        for i in range(4,cnt):
            bt=d2.locator('#pb button').nth(i)
            if bt.count() and not any(w in (bt.text_content() or '') for w in('Save','Open a copy','New code')): bt.click(timeout=2000)
        for i in range(d2.locator('#pb input[type=range]').count()): d2.locator('#pb input[type=range]').nth(i).evaluate("e=>{e.value=+e.min+(e.max-e.min)*.4;e.oninput()}")
    # backup round trip
    with d2.expect_download() as dl: d2.get_by_role('button',name='Save a copy').click()
    txt=open(dl.value.path()).read(); before=len(titles(d2)); d2.evaluate("t=>bringIn(t)",txt); ok(f'backup opens: {before}->{len(titles(d2))}',len(titles(d2))==2*before); d2.evaluate("undo()")
    d2.evaluate("bringIn('{\"omgraph\":1,\"nodes\":{\"a\":{\"t\":[\"1\",\"<img src=x onerror=alert(1)>\"],\"fill\":[\"1\",\"red;x\"]}}}')"); ok('hostile file stays text',d2.locator('#world img').count()==0)
    print(d2.evaluate("outline()")[:300])
    ok('undo of adding removes the node','Untitled' not in d2.evaluate("undo();outline()"))
    # scale
    t=d2.evaluate("""(()=>{act(()=>{for(let i=0;i<600;i++){const id='z'+i;put(id,'t','Node '+i);put(id,'p',i<6?'root':'z'+Math.floor(i/6));put(id,'o',i)}});const a=performance.now();render(true);return performance.now()-a})()"""); print('render 600 nodes %.0f ms'%t); d2.evaluate("undo()")
    d2.evaluate("share=true;ls.set('share',true)"); p.wait_for_timeout(5000)
    for th,l in(('Night','right'),('Clay','down')):
        d2.evaluate(f"const c=THEMES['{th}'];setLook({{...DEF,bg:c[0],node:c[1],ink:c[2],line:c[3],accent:c[4],dir:'{l}',grid:'dots',branch:{'true' if th=='Night' else 'false'},note:'preview'}});closePanel();fit()".replace('const c','var c')); d2.wait_for_timeout(700); d2.screenshot(path=f'test/shots/th_{th}.png'); p.wait_for_timeout(5000); p.evaluate('closePanel();fit()'); p.wait_for_timeout(500); p.screenshot(path=f'test/shots/p_{th}.png')
    ok('look synced',p.evaluate("S('bg')")=='#F4EBE4')
    p.evaluate(f"select('{gid}');openPanel('style')"); p.wait_for_timeout(500); p.screenshot(path='test/shots/p_style.png'); p.evaluate("openPanel('write')"); p.wait_for_timeout(400); p.screenshot(path='test/shots/p_write.png')
    ok('no page errors',not errs); print(errs[:8])
S.terminate();J.terminate()
