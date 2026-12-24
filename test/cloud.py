import subprocess,os,shutil,json,base64,urllib.request,urllib.parse
from playwright.sync_api import sync_playwright
os.chdir('/home/claude/omgraph')
for x in('/tmp/omd','/tmp/cl'): shutil.rmtree(x,ignore_errors=True)
def cl(): return subprocess.Popen(['out/omgraph-test'],env={**os.environ,'PORT':'47900','OMGRAPH_DIR':'/tmp/cl','OMGRAPH_SITE':'/tmp/site','OMGRAPH_CODE':json.load(open('/tmp/omd/pairing.json'))['code']},stderr=subprocess.DEVNULL)
def dk(): p=subprocess.Popen(['out/omgraph-test'],env={**os.environ,'OMGRAPH_DIR':'/tmp/omd'},stdout=subprocess.PIPE,text=True); return p,p.stdout.readline().strip()
D,url=dk(); C=cl()
env={k:v for k,v in os.environ.items() if k!='JAVA_TOOL_OPTIONS'}; env['CLOUD']='http://127.0.0.1:47900'
J=subprocess.Popen(['java','-cp','test/cls','com.om.omgraph.H'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,env=env)
def nat(code,srv,rev,patch):
    J.stdin.write(f"\t{code}\t{base64.b64encode(json.dumps(dict(srv=srv,rev=rev,patch=patch)).encode()).decode()}\n");J.stdin.flush();r=J.stdout.readline().rstrip('\n').split('\t'); return r if r[0]=='err' else (r[1],json.loads(base64.b64decode(r[2])))
def np(c):
    p=c.new_page(); p.add_init_script("localStorage.setItem('om.noauto','1')"); return p
ok=lambda n,c:print(('PASS ' if c else 'FAIL ')+n,flush=True)
T="Object.keys(par).map(i=>G(i,'t',''))"
with sync_playwright() as pw:
    b=pw.chromium.launch(); E=[]
    d=np(b); d.on('pageerror',lambda e:E.append(str(e))); d.goto(url); d.wait_for_timeout(600); d.evaluate("edit('root')"); d.keyboard.type('Laptop'); d.keyboard.press('Enter'); d.wait_for_timeout(5000)
    code=json.load(open('/tmp/omd/pairing.json'))['code']
    w=np(b.new_context(viewport={'width':390,'height':800})); w.on('pageerror',lambda e:E.append(str(e))); w.goto('http://127.0.0.1:47900/app'); w.wait_for_timeout(400)
    w.evaluate("localStorage.setItem('om.web',JSON.stringify({D:{root:{t:['1700000000000-00000-abcdef','Web'],o:['0',1]}}}))")
    w.fill('#c','ZZZZ9999'); w.click('button'); w.wait_for_timeout(500); ok('stranger stays out','does not open' in w.inner_text('#m')); w.screenshot(path='test/shots/w_login.png')
    w.fill('#c',code.lower()); w.click('button'); w.wait_for_timeout(2500); ok('web has both starters',set(w.evaluate(T))=={'Laptop','Web'}); d.wait_for_timeout(5500); ok('laptop has both',set(d.evaluate(T))=={'Laptop','Web'})
    h,r=nat(code,'',0,{}); ok('phone code reaches '+h,h.startswith('http')); h,r=nat(code,r['srv'],r['rev'],{'ph':{'t':['1999999999999-00000-ph','Phone node']}}); d.wait_for_timeout(6000); ok('phone->online->laptop','Phone node' in d.evaluate(T))
    # free hosting wipes the disk
    C.terminate();C.wait();shutil.rmtree('/tmp/cl');C=cl(); d.evaluate("act(()=>put('root','b','after wipe'))"); d.wait_for_timeout(20000); w.wait_for_timeout(9000)
    ok('server wipe: graph restored from devices','Phone node' in open(subprocess.getoutput('ls /tmp/cl/*/graph.json')).read()); ok('web gets later edit',w.evaluate("Object.keys(par).some(i=>G(i,'b')=='after wipe')")); ok('same count, no duplicates',sorted(w.evaluate(T))==sorted(d.evaluate(T))==['Laptop','Phone node','Web'])
    # laptop restarts after the web page changed its first node
    root=d.evaluate("Object.keys(par).find(i=>G(i,'t')==='Laptop')"); d.close(); D.terminate(); D.wait()
    w.evaluate("act(()=>put('root','t','Renamed'))".replace("'root'",json.dumps(root))); w.wait_for_timeout(6000)
    D,url=dk(); d=np(b); d.on('pageerror',lambda e:E.append(str(e))); d.goto(url); d.wait_for_timeout(8000)
    a,c=sorted(d.evaluate(T)),sorted(w.evaluate(T)); ok('restart: both sides equal',a==c); ok('restart: no duplicates',len(a)==len(set(a)) and len(c)==len(set(c))); ok('restart: rename kept','Renamed' in a and 'Renamed' in c)
    # new code on the laptop cuts off the old one
    urllib.request.urlopen(urllib.request.Request(urllib.parse.urljoin(url,'/api/newcode'),b'',{'X-K':urllib.parse.parse_qs(urllib.parse.urlparse(url).query)['k'][0]})); C.terminate(); C.wait(); C=cl(); w.wait_for_timeout(6000)
    w.evaluate('sync()'); w.wait_for_timeout(1500); ok('old code refused',w.evaluate('why')=='code')
    code=json.load(open('/tmp/omd/pairing.json'))['code']
    if not w.locator('#panel input').first.is_visible(): w.click('#brand'); w.wait_for_timeout(300)
    w.locator('#panel input').first.fill(code); w.get_by_role('button',name='Sync now').click(); w.wait_for_timeout(6000)
    ok('new code links again',w.evaluate("link.met&&why===''")); ok('new code: same titles',sorted(w.evaluate(T))==sorted(d.evaluate(T))==a)
    st=[]
    for i in range(40):
        try: urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:47900/api/sync',b'{}',{'X-K':'AAAAAAA%d'%(i%10),'CF-Connecting-IP':'9.9.9.9'})); st.append(200)
        except urllib.error.HTTPError as e: st.append(e.code)
    ok('guessing is limited',st[-1]==429); ok('no page errors',not E); print(E)
    w.evaluate("c=>fetch('/login',{method:'POST',headers:{'X-K':c}})",code); w.wait_for_timeout(500); ck='; '.join(x['name']+'='+x['value'] for x in w.context.cookies())
    for u in('/','/download/OmGraph.apk','/download/OmGraph.exe','/healthz'): x=urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:47900'+u,headers={'Cookie':ck})); print(u,x.status,len(x.read()))
C.terminate();D.terminate();J.terminate()
