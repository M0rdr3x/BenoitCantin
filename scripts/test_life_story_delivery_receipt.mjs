import assert from 'node:assert/strict';
import { createHash, webcrypto } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
import { test } from 'node:test';
import vm from 'node:vm';
import { readLimitedUtf8BodyWithDeadline } from '../supabase/functions/_shared/read-chunk-deadline.mjs';

const source = readFileSync(new URL('../supabase/functions/life-story-delivery/index.ts', import.meta.url), 'utf8');
const imports = source.match(/^import .*;$/gm);
assert.equal(imports?.length, 2, 'Revoir explicitement les dépendances du test si les imports changent');
const code = stripTypeScriptTypes(source.replace(/^import .*;\r?\n/gm, ''), { mode: 'strip' });
const exportId = 'export-synthetic';
const linkId = 'link-synthetic';
const pdf = '%PDF-1.4\nsynthetic fixture';
const digest = createHash('sha256').update(pdf).digest('hex');
const good = { export_id: exportId, all_recipients_downloaded: false };
const fixtureOrigin = 'https://www.benoitcantin.com';

async function invoke({ rpc = { data: good, error: null }, file = pdf, origin = fixtureOrigin,
  linkOverrides = {}, recordOverrides = {}, body = { token: 'a'.repeat(64) },
  contentType = 'application/json', rawBody, signal } = {}) {
  const calls = [];
  const link = { id: linkId, export_id: exportId, expires_at: '2099-01-01T00:00:00Z',
    max_downloads: 3, download_count: 0, revoked_at: null, ...linkOverrides };
  const record = { status: 'generated', storage_bucket: 'sinjira-life-story-exports',
    storage_path: 'synthetic.pdf', audience: 'fixture', sha256: digest, ...recordOverrides };
  const client = {
    from(table) {
      assert.ok(['life_story_delivery_links', 'life_story_exports'].includes(table));
      calls.push(table);
      return { select() { return this; }, eq() { return this; },
        async maybeSingle() { return { data: table === 'life_story_delivery_links' ? link : record, error: null }; } };
    },
    storage: { from(bucket) {
      assert.equal(bucket, record.storage_bucket);
      return { async download(path) {
        assert.equal(path, record.storage_path);
        calls.push('download');
        return { data: new Blob([file]), error: null };
      } };
    } },
    async rpc(name, args) {
      assert.equal(name, 'service_life_story_register_download');
      assert.equal(args.p_link_id, linkId);
      calls.push('register');
      if (rpc instanceof Error) throw rpc;
      return rpc;
    },
  };
  let handler;
  const logs = [];
  const env = { SUPABASE_URL: 'https://example.invalid', SUPABASE_SERVICE_ROLE_KEY: 'fixture-only' };
  vm.runInNewContext(code, {
    Deno: { env: { get: key => env[key] }, serve(fn) { handler = fn; } },
    createClient: () => client, readLimitedUtf8BodyWithDeadline: (req, max, timeout) => {
      assert.equal(max, 256);
      assert.equal(timeout, 8000);
      return readLimitedUtf8BodyWithDeadline(req, max, 50);
    },
    crypto: webcrypto, TextEncoder, Uint8Array, URL, Response,
    console: { error(...args) { logs.push(args); } },
  }, { timeout: 1000 });
  assert.equal(typeof handler, 'function');
  const res = await handler(new Request('https://example.invalid/delivery', {
    method: 'POST', headers: { origin, 'content-type': contentType },
    body: rawBody ?? JSON.stringify(body), signal,
    ...(rawBody instanceof ReadableStream ? { duplex: 'half' } : {}),
  }));
  assert.equal(res.headers.get('cache-control'), 'private, no-store, max-age=0');
  assert.equal(res.headers.get('referrer-policy'), 'no-referrer');
  return { status: res.status, type: res.headers.get('content-type'),
    disposition: res.headers.get('content-disposition'), body: await res.text(), calls, logs };
}

function denied(result, status) {
  assert.equal(result.status, status);
  assert.equal(result.type, 'text/plain; charset=utf-8');
  assert.equal(result.disposition, null);
  assert.equal(result.body, 'Ce lien de remise n est pas disponible.');
}

test('les deux valeurs booléennes légitimes autorisent la remise après comptage', async () => {
  for (const completed of [false, true]) {
    const result = await invoke({ rpc: { data: { ...good, all_recipients_downloaded: completed }, error: null } });
    assert.equal(result.status, 200);
    assert.equal(result.type, 'application/pdf');
    assert.equal(result.body, pdf);
    assert.match(result.disposition, /^attachment;/);
    assert.deepEqual(result.calls, ['life_story_delivery_links', 'life_story_exports', 'download', 'register']);
  }
});

test('les confirmations RPC invalides ne transmettent jamais le PDF', async () => {
  for (const rpc of [
    { data: null, error: null }, { data: false, error: null }, { data: [], error: null },
    { data: [good], error: null }, { data: {}, error: null },
    { data: { ...good, export_id: 'other' }, error: null },
    { data: { ...good, all_recipients_downloaded: 'false' }, error: null },
    { data: { export_id: exportId }, error: null }, { data: good },
    { data: good, error: false }, { data: good, error: { code: 'synthetic-error' } },
  ]) {
    const result = await invoke({ rpc });
    denied(result, 410);
    assert.equal(result.calls.at(-1), 'register');
  }
});

test('une exception RPC reste générique et ne transmet aucun fichier', async () => {
  const result = await invoke({ rpc: new Error('synthetic confidential detail') });
  denied(result, 500);
  assert.equal(result.logs.length, 1);
  assert.equal(result.logs[0][1].code, 'LIFE_STORY_DELIVERY_FAILED');
  assert.ok(!JSON.stringify(result.logs).includes('synthetic confidential detail'));
});

test('les contrôles précédents restent bloquants et ne consomment aucun téléchargement', async () => {
  for (const [options, status] of [
    [{ origin: 'https://example.invalid' }, 403],
    [{ body: { token: 'invalid' } }, 404],
    [{ linkOverrides: { revoked_at: '2020-01-01T00:00:00Z' } }, 404],
    [{ linkOverrides: { expires_at: '2020-01-01T00:00:00Z' } }, 404],
    [{ linkOverrides: { download_count: 3 } }, 404],
    [{ file: 'not a PDF' }, 410],
  ]) {
    const result = await invoke(options);
    denied(result, status);
    assert.ok(!result.calls.includes('register'));
  }
});

test('un PDF modifié ou une empreinte non conforme bloque la remise sans comptage', async () => {
  for (const options of [
    { file: pdf + ' modified' },
    { recordOverrides: { sha256: null } },
    { recordOverrides: { sha256: undefined } },
    { recordOverrides: { sha256: '0'.repeat(64) } },
    { recordOverrides: { sha256: digest.toUpperCase() } },
    { recordOverrides: { sha256: 'not-a-digest' } },
  ]) {
    const result = await invoke(options);
    denied(result, 410);
    assert.ok(!result.calls.includes('register'));
  }
});

test('type JSON exact et délai absolu avant accès aux données', async () => {
  assert.equal((await invoke({ contentType: 'application/json; charset=utf-8' })).status, 200);
  for (const contentType of ['application/jsonp', 'application/json-sequence', 'text/plain']) {
    const result = await invoke({ contentType });
    denied(result, 415);
    assert.equal(result.calls.length, 0);
  }
  const large = await invoke({ rawBody: 'x'.repeat(257) });
  denied(large, 413);
  assert.equal(large.calls.length, 0);
  const stalled = () => new ReadableStream({
    pull() { return new Promise(() => {}); },
    cancel() { return new Promise(() => {}); },
  });
  const start = performance.now();
  const slow = await invoke({ rawBody: stalled() });
  denied(slow, 408);
  assert.equal(slow.calls.length, 0);
  assert.ok(performance.now() - start < 2000);
  const abort = new AbortController();
  abort.abort();
  const disconnected = await invoke({ rawBody: stalled(), signal: abort.signal });
  denied(disconnected, 408);
  assert.equal(disconnected.calls.length, 0);
});

test('une seule clé token canonique, aucune ambiguïté JSON avant accès privé', async () => {
  const token = 'a'.repeat(64);
  const other = 'b'.repeat(64);
  for (const rawBody of [
    '{"token":"' + token + '","token":"' + other + '"}',
    '{"token":"' + token + '","token":"' + token + '"}',
    '{"token":"' + token + '","\\u0074oken":"' + token + '"}',
    '{"\\u0074oken":"' + token + '"}',
    '{"token":"\\u0061' + token.slice(1) + '"}',
    '{"token":"' + token + '","extra":true}',
  ]) {
    const result = await invoke({ rawBody });
    denied(result, 400);
    assert.deepEqual(result.calls, []);
    assert.deepEqual(result.logs, []);
  }
  for (const rawBody of [
    JSON.stringify({ token }),
    ' \t{\r\n "token" : "' + token + '"\n}\t ',
  ]) {
    const result = await invoke({ rawBody });
    assert.equal(result.status, 200);
    assert.equal(result.body, pdf);
    assert.deepEqual(result.calls, ['life_story_delivery_links', 'life_story_exports', 'download', 'register']);
  }
});
