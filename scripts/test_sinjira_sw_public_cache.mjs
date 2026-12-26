import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const code = readFileSync(new URL('../sw.js', import.meta.url), 'utf8');
const ORIGIN = 'https://www.benoitcantin.com';

function harness() {
  const events = {};
  const stores = new Map([['another-app-cache', new Map()]]);
  const writes = [];
  const requests = [];
  let online = true;
  let beforePut = async () => {};
  let activeWrites=0, peakWrites=0;
  let reply = req => new Response(req.credentials === 'omit' ? 'precache:' + new URL(req.url).pathname : 'public', { status: 200 });
  const key = request => new URL(typeof request === 'string' ? request : request.url, ORIGIN).href;
  const open = async name => {
    if (!stores.has(name)) stores.set(name, new Map());
    const store = stores.get(name);
    return {
      async put(req, response) {
        activeWrites++; peakWrites=Math.max(peakWrites,activeWrites);
        try{
          await beforePut(req);
          writes.push({ cache: name, url: key(req) }); store.set(key(req), response);
        }finally{activeWrites--;}
      },
      async match(req) { return store.get(key(req))?.clone(); },
    };
  };
  const caches = {
    open,
    keys: async () => [...stores.keys()],
    delete: async name => stores.delete(name),
    async match(req) {
      for (const store of stores.values()) if (store.has(key(req))) return store.get(key(req)).clone();
    },
  };
  const self = {
    addEventListener(type, handler) { events[type] = handler; },
    skipWaiting: async () => undefined,
    clients: { claim: async () => undefined },
  };
  function mockFetch(req) {
    requests.push(req);
    if (!online) return Promise.reject(new Error('offline'));
    return Promise.resolve(reply(req));
  }
  runInNewContext(code, { self, caches, fetch: mockFetch, URL, Request, Response, location: { origin: ORIGIN } }, { filename: 'sw.js' });
  async function lifecycle(name) {
    let pending;
    events[name]({ waitUntil(value) { pending = value; } });
    await pending;
  }
  async function request(path, options = {}) {
    const req = new Request(new URL(path, ORIGIN), { headers: options.headers, credentials: options.credentials ?? 'same-origin' });
    Object.defineProperty(req, 'destination', { value: options.destination ?? 'document' });
    Object.defineProperty(req, 'mode', { value: options.destination === 'document' ? 'navigate' : 'cors' });
    let pending;
    events.fetch({ request: req, respondWith(value) { pending = value; } });
    const response = await pending;
    await new Promise(resolve => setImmediate(resolve));
    return response;
  }
  return { caches, writes, requests, stores, request, lifecycle, setReply: fn => reply = fn, setOnline: value => online = value, setBeforePut: fn => beforePut=fn, writeStats:()=>({active:activeWrites,peak:peakWrites}) };
}

test('installation publique et nettoyage limité aux caches de ce site', async () => {
  const h = harness();
  h.stores.set('benoitcantin-v24-4-95-public-4', new Map());
  h.stores.set('benoitcantin-v24-4-95-public-6', new Map());
  h.stores.set('benoitcantin-v24-4-95-public-7', new Map());
  h.stores.set('benoitcantin-v24-4-95-public-8', new Map());
  h.stores.set('benoitcantin-v24-4-95-public-9', new Map());
  h.stores.set('benoitcantin-v24-4-95-public-16', new Map());
  await h.lifecycle('install');
  await h.lifecycle('activate');
  assert.equal(h.stores.has('benoitcantin-v24-4-95-public-16'), false);
  assert.ok(h.requests.length > 0);
  for (const req of h.requests) {
    assert.equal(req.credentials, 'omit');
    assert.equal(req.cache, 'no-store');
    assert.equal(req.redirect, 'error');
  }
  assert.equal(h.stores.has('benoitcantin-v24-4-95-public-4'), false);
  assert.equal(h.stores.has('benoitcantin-v24-4-95-public-6'), false);
  assert.equal(h.stores.has('benoitcantin-v24-4-95-public-7'), false);
  assert.equal(h.stores.has('benoitcantin-v24-4-95-public-8'), false);
  assert.equal(h.stores.has('benoitcantin-v24-4-95-public-9'), false);
  assert.equal(await (await h.caches.match('/assets/icons/sinjira-officiel-20261120.png')).text(), 'precache:/assets/icons/sinjira-officiel-20261120.png');
  assert.equal(h.stores.has('another-app-cache'), true);
  assert.equal(await (await h.caches.match('/')).text(), 'precache:/');
  assert.equal(await h.caches.match('/compte/'), undefined);
});

test('seules les pages publiques approuvées sont cachées', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0;
  await h.request('/');
  assert.equal(h.writes.length, 1);
  for (const path of ['/profil-prive-inconnu/', '/app/', '/compte/connexion.html', '/admin/', '/supabase/', '/histoire-de-vie/']) {
    await h.request(path);
  }
  assert.equal(h.writes.length, 1);
  assert.equal(h.requests.at(-1).cache, 'no-store');
});

test('GET JSON, URL à paramètres et headers sensibles ne sont jamais cachés', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0;
  await h.request('/api/profil.json', { destination: '' });
  await h.request('/assets/media/roman-prive.pdf', { destination: '' });
  await h.request('/assets/js/site.js?token=confidentiel', { destination: 'script' });
  await h.request('/assets/js/site.js', { destination: 'script', headers: { Authorization: 'Bearer fictif' } });
  await h.request('/assets/media/sinjira-registre.webp', { destination: 'image', headers: { Range: 'bytes=0-10' } });
  assert.equal(h.writes.length, 0);
});

test('les réponses privées, non stockables, partielles ou redirigées sont refusées', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0;
  for (const init of [
    { headers: { 'Cache-Control': 'private, max-age=30' } },
    { headers: { 'Cache-Control': 'no-store' } },
    { headers: { 'Set-Cookie': 'session=fictive' } },
    { headers: { Vary: '*' } },
    { status: 206 },
  ]) {
    h.setReply(() => new Response('non public', { status: init.status ?? 200, headers: init.headers }));
    await h.request('/assets/js/site.js', { destination: 'script' });
  }
  h.setReply(() => {
    const resp = new Response('redirection');
    Object.defineProperty(resp, 'redirected', { value: true });
    return resp;
  });
  await h.request('/assets/js/site.js', { destination: 'script' });
  assert.equal(h.writes.length, 0);
});

test('hors ligne, le CSS versionné précaché reste disponible sans cacher la query', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0;
  h.setOnline(false);
  const css = await h.request('/assets/css/home-sinjira-only-v1.css?v=1.1.0', { destination: 'style' });
  assert.equal(await css.text(), 'precache:/assets/css/home-sinjira-only-v1.css');
  assert.equal(h.writes.length, 0);
  assert.equal(await (await h.request('/accueil-non-precachee.html')).text(), 'precache:/offline.html');
});

test('ressources de secours disponibles hors ligne sans stockage de paramètres', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0;
  h.setOnline(false);
  for (const [path, destination] of [
    ['/assets/css/error-pages-ux-v1.css', 'style'],
    ['/assets/js/error-pages-ux-v1.js', 'script'],
    ['/assets/js/sinjira-nav-boot-v2.js', 'script'],
  ]) {
    const response = await h.request(path + '?v=1.0.0', { destination });
    assert.equal(await response.text(), 'precache:' + path);
  }
  assert.equal(h.writes.length, 0);
});

test('reprise hors ligne et anciens liens : destinations fixes, sans écriture', () => {
  const runtime = readFileSync(new URL('../assets/js/error-pages-ux-v1.js', import.meta.url), 'utf8');
  function run(kind, pathname, search = '', hash = '') {
    const calls = [];
    const events = new Map();
    const navigator = { onLine: false };
    const status = { textContent: '' };
    let click;
    const button = { hidden: true, addEventListener(type, handler) {
      assert.equal(type, 'click'); click = handler;
    } };
    runInNewContext(runtime, {
      document: { body: { dataset: { errorPage: kind } }, querySelector: selector => {
        if (selector === '[data-error-retry]') return button;
        if (selector === '[data-error-status]') return status;
        return null;
      } },
      window: { addEventListener: (type, handler) => events.set(type, handler) },
      navigator,
      location: { pathname, search, hash, reload: () => calls.push('reload'),
        assign: path => calls.push(path), replace: path => calls.push(path) },
    });
    return { calls, button, click, events, navigator, status };
  }
  const fallback = run('offline', '/compte/');
  assert.equal(fallback.button.hidden, false);
  assert.match(fallback.status.textContent, /semble déconnecté/);
  fallback.navigator.onLine = true;
  fallback.events.get('online')();
  assert.match(fallback.status.textContent, /encore être indisponible/);
  assert.deepEqual(fallback.calls, []);
  fallback.navigator.onLine = false;
  fallback.events.get('offline')();
  assert.match(fallback.status.textContent, /semble déconnecté/);
  fallback.click();
  assert.deepEqual(fallback.calls, ['reload']);
  const direct = run('offline', '/offline.html');
  assert.equal(direct.button.hidden, true);
  assert.equal(direct.click, undefined);
  assert.match(direct.status.textContent, /Revenez à l’accueil/);
  assert.deepEqual(direct.calls, []);
  assert.deepEqual(run('404', '/sinjira/romans/', '?page=2', '#sommaire').calls,
    ['/projets/sinjira/romans/?page=2#sommaire']);
  assert.deepEqual(run('404', '/inconnue').calls, []);
  assert.deepEqual(run('offline', '/sinjira/').calls, []);
});

test('miniatures publiques disponibles hors ligne aux deux densités', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0; h.setOnline(false);
  for (const name of ['registre','jeux','communaute']) {
    for (const width of [160,336]) {
      const path = `/assets/media/sinjira-${name}-home-${width}.webp`;
      assert.equal(await (await h.request(path, {destination:'image'})).text(), 'precache:' + path);
    }
  }
  assert.equal(h.writes.length, 0);
});

test('précache refuse une réponse sensible et ne conserve aucun cache partiel', async () => {
  const cases = [
    () => new Response('private', { headers: { 'Cache-Control': 'private' } }),
    () => new Response('no-store', { headers: { 'Cache-Control': 'no-store' } }),
    () => new Response('cookie', { headers: { 'Vary': 'Accept-Encoding, Cookie' } }),
    () => new Response('auth', { headers: { 'Vary': 'Authorization' } }),
    () => new Response('session', { headers: { 'Set-Cookie': 'session=fictive' } }),
    () => new Response('partial', { status: 206 }),
    () => {
      const resp = new Response('redirected');
      Object.defineProperty(resp, 'redirected', { value: true });
      return resp;
    },
  ];
  for (const unsafe of cases) {
    const h = harness();
    h.setReply(req => new URL(req.url).pathname === '/offline.html' ? unsafe() : new Response('public'));
    await assert.rejects(h.lifecycle('install'), /précache non admissible/);
    assert.equal(h.writes.length, 0);
    assert.deepEqual([...h.stores.keys()], ['another-app-cache']);
  }
});

test('hors ligne, une entrée étrangère ne peut pas remplacer le cache public courant', async () => {
  const h = harness();
  const other = h.stores.get('another-app-cache');
  other.set(ORIGIN + '/offline.html', new Response('foreign'));
  other.set(ORIGIN + '/assets/css/site.css', new Response('foreign'));
  await h.lifecycle('install');
  h.setOnline(false);
  const css = await h.request('/assets/css/site.css', { destination: 'style' });
  assert.equal(await css.text(), 'precache:/assets/css/site.css');
  assert.equal(await (await h.request('/not-in-cache.html')).text(), 'precache:/offline.html');
});

test('lecture du cache : les réponses inadmissibles ne sont jamais servies hors ligne', async () => {
  const h=harness(); await h.lifecycle('install'); h.setOnline(false);
  const current=[...h.stores.entries()].find(([name])=>name.startsWith('benoitcantin-'))[1];
  const cases=[
    {headers:{'Cache-Control':'private'}},
    {headers:{'Cache-Control':'no-store'}},
    {headers:{'Vary':'Cookie'}},
    {headers:{'Vary':'Authorization'}},
    {headers:{'Set-Cookie':'session=fictive'}},
    {status:206},
  ];
  for(const init of cases){
    for(const path of ['/','/assets/js/site.js','/assets/media/sinjira-registre.webp']){
      current.set(ORIGIN+path,new Response('inadmissible',init));
    }
    assert.equal(await (await h.request('/')).text(),'precache:/offline.html');
    assert.equal((await h.request('/assets/js/site.js',{destination:'script'})).type,'error');
    assert.equal((await h.request('/assets/js/site.js?v=fixture',{destination:'script'})).type,'error');
    assert.equal((await h.request('/assets/media/sinjira-registre.webp',{destination:'image'})).type,'error');
  }
  current.set(ORIGIN+'/offline.html',new Response('inadmissible',{headers:{'Cache-Control':'private'}}));
  assert.equal((await h.request('/compte/')).type,'error');
  assert.equal((await h.request('/')).type,'error');
});

test('lecture du cache : une entrée inadmissible ne masque pas une réponse réseau publique',async()=>{
  const h=harness(); await h.lifecycle('install');
  const current=[...h.stores.entries()].find(([name])=>name.startsWith('benoitcantin-'))[1];
  const path='/assets/media/sinjira-registre.webp';
  current.set(ORIGIN+path,new Response('inadmissible',{headers:{'Cache-Control':'no-store'}}));
  h.setReply(()=>new Response('public actualisé'));
  assert.equal(await (await h.request(path,{destination:'image'})).text(),'public actualisé');
  assert.equal(await (await h.request(path,{destination:'image'})).text(),'public actualisé');
});

test('cache runtime : seules des requêtes anonymes alimentent les ressources publiques', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0;
  for (const [path, destination] of [
    ['/', 'document'],
    ['/assets/js/site.js', 'script'],
    ['/assets/media/non-precachee.webp', 'image'],
  ]) {
    await h.request(path, { destination, credentials: 'include' });
    assert.equal(h.requests.at(-1).credentials, 'omit');
    assert.equal(h.requests.at(-1).cache, 'no-store');
  }
  assert.equal(h.writes.length, 3);
});

test('cache runtime : session, autorisation, cookie explicite et range restent hors cache', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0;
  for (const [path, destination, headers] of [
    ['/compte/', 'document', {}],
    ['/app/', 'document', {}],
    ['/assets/js/site.js', 'script', { Authorization: 'Bearer fictif' }],
    ['/assets/js/site.js', 'script', { Cookie: 'session=fictive' }],
    ['/assets/media/sinjira-registre.webp', 'image', { Range: 'bytes=0-10' }],
    ['/assets/js/site.js?token=fictif', 'script', {}],
  ]) {
    await h.request(path, { destination, headers, credentials: 'include' });
    assert.equal(h.requests.at(-1).credentials, 'include');
    assert.equal(h.requests.at(-1).cache, 'no-store');
  }
  assert.equal(h.writes.length, 0);
});

test('cache runtime : les variantes de session ne sont pas persistées', async () => {
  const h = harness(); await h.lifecycle('install'); h.writes.length = 0;
  for (const vary of ['Cookie', 'Authorization', 'Accept-Encoding, cookie', '*']) {
    h.setReply(() => new Response('sensible', { headers: { Vary: vary } }));
    await h.request('/assets/js/site.js', { destination: 'script', credentials: 'include' });
  }
  assert.equal(h.writes.length, 0);
});

test('hors ligne : les ressources absentes produisent une réponse réseau en erreur', async () => {
  const h = harness(); await h.lifecycle('install'); h.setOnline(false);
  for (const [path, destination] of [
    ['/assets/js/non-precache.js', 'script'],
    ['/assets/media/non-precachee.webp', 'image'],
  ]) {
    assert.equal((await h.request(path, { destination })).type, 'error');
  }
});


test('précache : quatre requêtes simultanées au maximum, aucun stockage avant validation', async () => {
  const h = harness();
  let active=0, peak=0;
  h.setReply(async () => {
    active++; peak=Math.max(peak,active);
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(h.writes.length,0);
    active--;
    return new Response('public');
  });
  await h.lifecycle('install');
  assert.ok(h.requests.length>4);
  assert.equal(peak,4);
  assert.equal(active,0);
  assert.equal(h.writes.length,h.requests.length);
});

test('précache : échec tardif annule également les lots précédents', async () => {
  const h=harness();
  h.setReply(req => new URL(req.url).pathname === '/assets/css/site.css'
    ? new Response('private',{headers:{'Cache-Control':'private'}})
    : new Response('public'));
  await assert.rejects(h.lifecycle('install'),/précache non admissible/);
  assert.ok(h.requests.length>4);
  assert.equal(h.writes.length,0);
  assert.deepEqual([...h.stores.keys()],['another-app-cache']);
});


test('accueil hors ligne : signature, icône, navigation et chargeur public disponibles', async () => {
  const h=harness(); await h.lifecycle('install');
  h.writes.length=0; h.setOnline(false);
  for (const [path,destination] of [
    ['/assets/css/site-personality-v25.css','style'],
    ['/assets/js/site-personality-v25.js','script'],
    ['/assets/css/sinjira-universe-nav-v2.css','style'],
    ['/assets/js/sinjira-universe-nav-v2.js','script'],
    ['/assets/js/home-session-lazy-v24-5-1.js','script'],
    ['/assets/icons/favicon.svg','image'],
  ]) {
    const asset=await h.request(path+'?v=offline-fixture',{destination});
    assert.equal(await asset.text(),'precache:'+path);
  }
  assert.equal(await (await h.request('/')).text(),'precache:/');
  assert.equal(await (await h.request('/compte/')).text(),'precache:/offline.html');
  assert.equal(await (await h.request('/admin/sinjira/')).text(),'precache:/offline.html');
  assert.equal((await h.request('/assets/js/v19-session.js?v=offline-fixture',{destination:'script'})).type,'error');
  assert.equal(h.writes.length,0);
});


test('enregistrement PWA : accueil après chargement, délai borné et routes privées inchangées', () => {
  const installer=readFileSync(new URL('../assets/js/sinjira-pwa-install.js',import.meta.url),'utf8');
  const start=installer.indexOf('  function registerWorker(){');
  const end=installer.indexOf('  function loadMobileAccountShell(){',start);
  assert.ok(start>=0&&end>start);
  function fixture(path,readyState,idle=true,supported=true){
    const events=new Map(),pending=[],registrations=[];
    const w={addEventListener:(name,cb,opts)=>{assert.equal(opts.once,true);events.set(name,cb);},
      setTimeout:(cb,ms)=>{assert.equal(ms,1000);pending.push(cb);}};
    if(idle)w.requestIdleCallback=(cb,opts)=>{assert.equal(opts.timeout,2000);pending.push(cb);};
    const navigator=supported?{serviceWorker:{register:(url,opts)=>{registrations.push([url,opts.scope]);return Promise.resolve();}}}:{};
    runInNewContext(installer.slice(start,end)+'\nregisterWorker();',{w,d:{readyState},navigator,location:{pathname:path}});
    return {events,pending,registrations};
  }
  const home=fixture('/','interactive');
  assert.equal(home.pending.length,0);assert.equal(home.registrations.length,0);
  home.events.get('load')();assert.equal(home.pending.length,1);
  home.pending[0]();home.pending[0]();assert.deepEqual(home.registrations,[['/sw.js','/']]);
  const fallback=fixture('/index.html','complete',false);
  assert.equal(fallback.registrations.length,0);fallback.pending[0]();assert.equal(fallback.registrations.length,1);
  assert.equal(fixture('/compte/','loading').registrations.length,1);
  assert.equal(fixture('/','complete',true,false).pending.length,0);
});

test('précache : quatre écritures simultanées au maximum, sans perdre de ressource', async () => {
  const h=harness();
  h.setBeforePut(async()=>{await new Promise(resolve=>setImmediate(resolve));});
  await h.lifecycle('install');
  assert.equal(h.writeStats().peak,4);
  assert.equal(h.writeStats().active,0);
  assert.equal(h.writes.length,h.requests.length);
  assert.equal(await (await h.caches.match('/offline.html')).text(),'precache:/offline.html');
});

test('précache : échec de stockage attend les écritures voisines avant nettoyage', async () => {
  const h=harness();
  const previous='benoitcantin-v24-4-95-public-21';
  h.stores.set(previous,new Map());
  let finished=0;
  h.setBeforePut(async req=>{
    if(new URL(req.url).pathname==='/offline.html')throw Error('quota');
    await new Promise(resolve=>setImmediate(resolve));
    finished++;
  });
  await assert.rejects(h.lifecycle('install'),/quota/);
  assert.equal(h.writeStats().active,0);
  assert.equal(finished,3);
  assert.deepEqual([...h.stores.keys()],['another-app-cache',previous]);
});
