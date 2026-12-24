"""The atlas appears by itself, on every device, without overriding edits or deletions."""
import subprocess,os,shutil,json
from playwright.sync_api import sync_playwright
os.chdir('/home/claude/omgraph')
for x in('/tmp/omd','/tmp/cl'): shutil.rmtree(x,ignore_errors=True)
C=subprocess.Popen(['out/omgraph-test'],env={**os.environ,'PORT':'47900','OMGRAPH_DIR':'/tmp/cl','OMGRAPH_SITE':'/tmp/site','OMGRAPH_CODE':'TESTCODE'},stderr=subprocess.DEVNULL)
ok=lambda n,c:print(('PASS ' if c else 'FAIL ')+n,flush=True)
N="Object.keys(par).filter(i=>i.startsWith('cpa')).length"
def dev(b,path='/'):
    p=b.new_context(viewport={'width':390,'height':800}).new_page(); p.on('pageerror',lambda e:E.append(str(e))); p.goto('http://127.0.0.1:47900'+path); p.fill('#c','testcode'); p.click('button'); p.wait_for_timeout(3500); return p
with sync_playwright() as pw:
    b=pw.chromium.launch(); E=[]; a=dev(b)
    ok('sign-in opens the graph',a.url.endswith('/app')); n=a.evaluate(N); ok(f'all topics there by themselves: {n}',n==400)
    ok('10 areas, open and compact',a.evaluate("K(aid('root')).length==10&&K(aid('root')).every(i=>!G(i,'c',false))&&S('dir')=='compact'")); ok('no undo step, own node kept',a.evaluate("undoS.length==0&&alive('root')")); a.screenshot(path='/tmp/auto.png')
    seg="aid('ds-segment-tree')"
    a.evaluate(f"act(()=>{{put({seg},'t','My seg tree');put({seg},'b','my words')}});del(aid('d:geometry'))"); a.wait_for_timeout(2500); m=a.evaluate(N)
    z=dev(b,'/app'); ok('second device keeps the rename and text',z.evaluate(f"G({seg},'t')+'|'+G({seg},'b')")=='My seg tree|my words'); ok(f'deleted area stays deleted ({z.evaluate(N)})',z.evaluate(N)==m and not z.evaluate("alive(aid('d:geometry'))"))
    a.wait_for_timeout(5000); ok('first device unchanged by the second',a.evaluate(f"G({seg},'t')")=='My seg tree' and a.evaluate(N)==m)
    a.reload(); a.wait_for_timeout(3000); ok('reload does not bring it back',a.evaluate(N)==m)
    a.evaluate("addAtlas()"); a.wait_for_timeout(500); ok('Bring back restores it',a.evaluate(N)==400)
    t=a.evaluate("aid('graphs-blossom')"); a.evaluate("openTopic('graphs-blossom')"); a.wait_for_timeout(500); ok('new topic shows its text',a.is_visible('#read') and 'augmenting' in a.inner_text('#rt'))
    a.evaluate("openPanel('study')"); a.wait_for_timeout(300)
    for tb in('Theorem','Proof','C++','Notes'): a.locator('#pb').get_by_role('tab',name=tb).or_(a.locator('#pb').get_by_role('button',name=tb,exact=True)).first.click(); a.wait_for_timeout(120); ok('blossom '+tb,len(a.inner_text('#pb'))>250)
    a.screenshot(path='/tmp/auto2.png')
    ok('no page errors',not E); print(E[:3])
C.terminate()
