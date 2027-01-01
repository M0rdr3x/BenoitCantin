import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
globalThis.Deno = {serve() {}, env: {get() {throw new Error('unexpected live environment');}}};
const {readVerifiedPdf, createGiftHandler, MAX_PDF_BYTES} = await import('../supabase/functions/download-livre-i-cadeau/index.ts');
const bytes = new TextEncoder().encode('%PDF-1.7\nfixture\n%%EOF');
const sha = createHash('sha256').update(bytes).digest('hex');
const valid = () => new Response(bytes, {headers:{'Content-Type':'application/pdf'}});
assert.deepEqual(await readVerifiedPdf(valid(), bytes.length, sha), bytes);
assert.equal(await readVerifiedPdf(valid(), bytes.length, '0'.repeat(64)), null);
assert.equal(await readVerifiedPdf(valid(), bytes.length - 1, sha), null);
assert.equal(await readVerifiedPdf(valid(), bytes.length + 1, sha), null);
assert.equal(await readVerifiedPdf(new Response(bytes, {status:404}), bytes.length, sha), null);
assert.equal(await readVerifiedPdf(new Response(bytes, {headers:{'Content-Type':'text/html'}}), bytes.length, sha), null);
assert.equal(await readVerifiedPdf(new Response(bytes, {headers:{'Content-Type':'application/pdf','Content-Length':'1'}}), bytes.length, sha), null);
const base = 'https://gpvivleexywljowcqkru.supabase.co/functions/v1/download-livre-i-cadeau';
let calls = 0;
const handler = createGiftHandler(async () => {calls++; return null;});
for (const req of [new Request(base,{method:'POST'}),new Request(base+'?path=other.pdf'),new Request(base+'/other'),new Request(base,{method:'HEAD'})]) {
  assert.notEqual((await handler(req)).status, 200);
}
assert.equal(calls, 0);
assert.equal((await handler(new Request(base))).status, 503);
assert.equal(calls, 1);
const failure = createGiftHandler(async () => {throw new Error('sensitive fixture');});
assert.equal((await failure(new Request(base))).status, 503);
const wrong = createGiftHandler(async () => new Uint8Array(2));
assert.equal((await wrong(new Request(base))).status, 503);
console.log('OK cadeau Livre I : limites, empreinte, erreurs, chemin et méthode, sans réseau.');
