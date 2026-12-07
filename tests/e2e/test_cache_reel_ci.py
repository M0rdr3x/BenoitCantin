"""Qualification locale du service worker; serveur HTTP de test, pas Netlify."""
import argparse, functools, http.server, json, pathlib, threading, urllib.parse
from playwright.sync_api import sync_playwright

PRIVATE = ['/compte/connexion.html','/admin/sinjira/','/app/','/histoire-de-vie/remise.html']

def run(root):
    observations=[]
    lock=threading.Lock()
    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            with lock: observations.append((self.path, bool(self.headers.get('Cookie')), bool(self.headers.get('Authorization'))))
            super().do_GET()
        def end_headers(self):
            if urllib.parse.urlsplit(self.path).path.startswith(('/compte/','/admin/','/app/','/histoire-de-vie/')):
                self.send_header('Cache-Control','private, no-store, max-age=0')
            super().end_headers()
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(root)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    origin=f'http://127.0.0.1:{server.server_port}'
    passed=[]
    def check(label, condition):
        if not condition: raise AssertionError(label)
        passed.append(label);print('CI_PASS '+label,flush=True)
    def no_private(snapshot):
        return not any(x.startswith(('/compte/','/admin/','/app/','/histoire-de-vie/')) for x in snapshot['urls'])
    try:
      with sync_playwright() as p:
        browser=p.chromium.launch(args=['--no-sandbox','--disable-background-networking','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
        ctx=browser.new_context(viewport={'width':390,'height':844},service_workers='allow')
        ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
        ctx.add_cookies([{'name':'ci_session_fictive','value':'fixture-only','url':origin}])
        page=ctx.new_page();page.set_default_timeout(20000)
        page.goto(origin+'/offline.html',wait_until='domcontentloaded')
        page.evaluate("""async () => {await navigator.serviceWorker.register('/sw.js',{scope:'/'}); await navigator.serviceWorker.ready;}""")
        page.wait_for_function('!!navigator.serviceWorker.controller')
        check('service worker actif',page.evaluate('!!navigator.serviceWorker.controller'))
        snapshot=lambda:page.evaluate("""async()=>{let keys=await caches.keys();let urls=[];for(const k of keys)for(const r of await (await caches.open(k)).keys())urls.push(new URL(r.url).pathname+new URL(r.url).search);return {keys,urls};}""")
        before=snapshot()
        check('cache public initial', '/' in before['urls'] and '/offline.html' in before['urls'])
        check('aucune route privée précachée',no_private(before))
        with lock: observations.clear()
        status=page.evaluate("""async()=> (await fetch('/assets/js/site.js',{credentials:'include'})).status""")
        check('asset public disponible',status==200)
        with lock: seen=list(observations)
        check('requête publique réseau sans cookie',any(x[0]=='/assets/js/site.js' and not x[1] for x in seen) and not any(x[0]=='/assets/js/site.js' and x[1] for x in seen))
        for path in PRIVATE:
            status=page.evaluate('(async path=>(await fetch(path,{credentials:"include"})).status)',path)
            check('route privée en ligne '+path,status==200)
        status=page.evaluate("""async()=> (await fetch('/assets/js/site.js?ci_fixture=1')).status""")
        check('asset avec paramètre en ligne',status==200)
        status=page.evaluate("""async()=> (await fetch('/assets/js/site.js',{headers:{Authorization:'Bearer fixture-only'}})).status""")
        check('requête Authorization traitée réseau',status==200)
        after=snapshot()
        check('aucune route privée en cache après accès',no_private(after))
        check('aucune URL avec paramètre dans CacheStorage',not any('?' in x for x in after['urls']))
        ctx.set_offline(True)
        page.goto(origin+'/',wait_until='domcontentloaded')
        check('accueil public disponible hors ligne',bool(page.title()) and not page.locator('[data-error-page="offline"]').count())
        for path in PRIVATE:
            page.goto(origin+path,wait_until='domcontentloaded')
            check('secours hors ligne sans écran privé '+path,page.locator('[data-error-page="offline"]').count()==1)
        check('cache toujours sans routes privées',no_private(snapshot()))
        check('requête privée fetch hors ligne rejetée',page.evaluate("""async()=>{try{await fetch('/compte/connexion.html');return false}catch{return true}}"""))
        check('asset versionné précaché hors ligne',page.evaluate("""async()=>{const s=document.createElement('script');return new Promise(resolve=>{s.onload=()=>resolve(true);s.onerror=()=>resolve(false);s.src='/assets/js/error-pages-ux-v1.js?v=1.0';document.head.append(s)})}"""))
        ctx.set_offline(False)
        page.goto(origin+'/compte/connexion.html',wait_until='domcontentloaded')
        check('retour en ligne vers connexion',page.locator('[data-error-page="offline"]').count()==0)
        browser.close()
    finally:
        server.shutdown();server.server_close();thread.join()
    print(json.dumps({'tests':len(passed),'passed':passed,'cache_initial_entries':len(before['urls'])},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,required=True);a=p.parse_args();run(a.root.resolve())
