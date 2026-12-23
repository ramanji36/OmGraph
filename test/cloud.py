import subprocess,os,shutil,json,base64,urllib.request
from playwright.sync_api import sync_playwright
os.chdir('/home/claude/omgraph')
for x in('/tmp/omd','/tmp/cl'): shutil.rmtree(x,ignore_errors=True)
def cl(): return subprocess.Popen(['out/omgraph-test'],env={**os.environ,'PORT':'47900','OMGRAPH_DIR':'/tmp/cl','OMGRAPH_SITE':'/tmp/site'},stderr=subprocess.DEVNULL)
C=cl(); D=subprocess.Popen(['out/omgraph-test'],env={**os.environ,'OMGRAPH_DIR':'/tmp/omd'},stdout=subprocess.PIPE,text=True); url=D.stdout.readline().strip()
env={k:v for k,v in os.environ.items() if k!='JAVA_TOOL_OPTIONS'}; env['CLOUD']='http://127.0.0.1:47900'
J=subprocess.Popen(['java','-cp','test/cls','com.om.omgraph.H'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,env=env)
def nat(code,srv,rev,patch):
    J.stdin.write(f"\t{code}\t{base64.b64encode(json.dumps(dict(srv=srv,rev=rev,patch=patch)).encode()).decode()}\n");J.stdin.flush();r=J.stdout.readline().rstrip('\n').split('\t'); return r if r[0]=='err' else (r[1],json.loads(base64.b64decode(r[2])))
ok=lambda n,c:print(('PASS ' if c else 'FAIL ')+n,flush=True)
T="Object.keys(par).map(i=>G(i,'t',''))"
with sync_playwright() as pw:
    b=pw.chromium.launch(); E=[]
    d=b.new_page(); d.on('pageerror',lambda e:E.append(str(e))); d.goto(url); d.wait_for_timeout(600); d.evaluate("edit('root')"); d.keyboard.type('Laptop'); d.keyboard.press('Enter'); d.wait_for_timeout(5000)
    code=json.load(open('/tmp/omd/pairing.json'))['code']
    w=b.new_context(viewport={'width':390,'height':800}).new_page(); w.on('pageerror',lambda e:E.append(str(e))); w.goto('http://127.0.0.1:47900/app'); w.wait_for_timeout(400)
    w.evaluate("edit('root')"); w.keyboard.type('Web'); w.keyboard.press('Enter'); w.click('#brand'); w.wait_for_timeout(300); w.locator('#panel input').first.fill('ZZZZ9999'); w.get_by_role('button',name='Link',exact=True).click(); w.wait_for_timeout(900); ok('unknown code refused',w.evaluate('why')=='code'); w.screenshot(path='test/shots/w_sync.png')
    w.locator('#panel input').first.fill(code); w.get_by_role('button',name='Sync now').click(); w.wait_for_timeout(1500); ok('web has both starters',set(w.evaluate(T))=={'Laptop','Web'}); d.wait_for_timeout(5500); ok('laptop has both',set(d.evaluate(T))=={'Laptop','Web'})
    h,r=nat(code,'',0,{}); ok('phone code reaches '+h,h.startswith('http')); h,r=nat(code,r['srv'],r['rev'],{'ph':{'t':['1999999999999-00000-ph','Phone node']}}); d.wait_for_timeout(6000); ok('phone->online->laptop','Phone node' in d.evaluate(T))
    # free hosting wipes the disk
    C.terminate();C.wait();shutil.rmtree('/tmp/cl');C=cl(); d.evaluate("act(()=>put('root','b','after wipe'))"); d.wait_for_timeout(20000); w.wait_for_timeout(9000)
    ok('server wipe: graph restored from devices','Phone node' in open(subprocess.getoutput('ls /tmp/cl/*/graph.json')).read()); ok('web gets later edit',w.evaluate("Object.keys(par).some(i=>G(i,'b')=='after wipe')")); ok('same count, no duplicates',sorted(w.evaluate(T))==sorted(d.evaluate(T))==['Laptop','Phone node','Web'])
    st=[]
    for i in range(40):
        try: urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:47900/api/sync',b'{}',{'X-K':'AAAAAAA%d'%(i%10),'X-Forwarded-For':'9.9.9.9'})); st.append(200)
        except urllib.error.HTTPError as e: st.append(e.code)
    ok('guessing is limited',st[-1]==429); ok('no page errors',not E); print(E)
    for u in('/','/download/OmGraph.apk','/download/OmGraph.exe','/healthz'): x=urllib.request.urlopen('http://127.0.0.1:47900'+u); print(u,x.status,len(x.read()))
C.terminate();D.terminate();J.terminate()
