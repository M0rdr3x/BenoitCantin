// Public New Year gift: exactly one author-approved edition, not a public bucket.
const PROJECT_ORIGIN = 'https://gpvivleexywljowcqkru.supabase.co';
const OBJECT_URL = PROJECT_ORIGIN + '/storage/v1/object/authenticated/sinjira-private-documents/romans/livre-1/SINJIRA_LIVRE_I_LA_CENDRE_DU_JUGEMENT.pdf';
const PUBLIC_PATHS = new Set(['/functions/v1/download-livre-i-cadeau', '/download-livre-i-cadeau']);
export const MAX_PDF_BYTES = 4070306;
export const APPROVED_SHA256 = '537dbe86dad08c288d5f559707b888257c40ea6aadb89b5abfbbf9789e1825a6';
const RESPONSE_HEADERS = {
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
  'X-Frame-Options': 'DENY',
  'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'",
  'X-Robots-Tag': 'noindex, noarchive',
};

function unavailable(status = 503) {
  return new Response('Téléchargement momentanément indisponible.', {
    status, headers: {...RESPONSE_HEADERS, 'Content-Type': 'text/plain; charset=utf-8',
      'Cache-Control': 'no-store', ...(status === 405 ? {Allow: 'GET'} : {})},
  });
}

export async function readVerifiedPdf(response: Response, expectedBytes = MAX_PDF_BYTES, expectedHash = APPROVED_SHA256) {
  if (response.status !== 200 || !response.body ||
      (response.headers.get('Content-Type') || '').split(';')[0].trim().toLowerCase() !== 'application/pdf') {
    await response.body?.cancel();
    return null;
  }
  const declaredLength = response.headers.get('Content-Length');
  if (declaredLength !== null && declaredLength !== String(expectedBytes)) {
    await response.body.cancel();
    return null;
  }
  const reader = response.body.getReader();
  const bytes = new Uint8Array(expectedBytes);
  let offset = 0;
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      if (offset + value.byteLength > expectedBytes) {
        await reader.cancel();
        return null;
      }
      bytes.set(value, offset);
      offset += value.byteLength;
    }
  } finally {
    reader.releaseLock();
  }
  if (offset !== expectedBytes || new TextDecoder().decode(bytes.subarray(0, 5)) !== '%PDF-') return null;
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  const actual = Array.from(digest, x => x.toString(16).padStart(2, '0')).join('');
  return actual === expectedHash ? bytes : null;
}

async function loadGift() {
  const key = Deno.env.get('SUPABASE_SERVICE_ROLE_KEY');
  if (!key || Deno.env.get('SUPABASE_URL') !== PROJECT_ORIGIN) return null;
  const response = await fetch(OBJECT_URL, {
    method: 'GET', redirect: 'error', signal: AbortSignal.timeout(15000),
    headers: {apikey: key, Authorization: 'Bearer ' + key, Accept: 'application/pdf'},
  });
  return readVerifiedPdf(response);
}

// Briefly reuse immutable verified bytes; never cache a failure or client data.
let cached: Uint8Array | null = null;
let cacheUntil = 0;
let loading: Promise<Uint8Array | null> | null = null;
async function verifiedGift() {
  if (cached && Date.now() < cacheUntil) return cached;
  if (!loading) {
    loading = loadGift().then(bytes => {
      cached = bytes;
      cacheUntil = bytes ? Date.now() + 60000 : 0;
      return bytes;
    }).catch(() => null).finally(() => { loading = null; });
  }
  return loading;
}

export function createGiftHandler(load = verifiedGift) {
  return async function handler(req: Request) {
    const requestUrl = new URL(req.url);
    if (req.method !== 'GET') return unavailable(405);
    if (!PUBLIC_PATHS.has(requestUrl.pathname) || requestUrl.search || req.body !== null)
      return unavailable(404);
    try {
      const pdf = await load();
      if (!pdf || pdf.byteLength !== MAX_PDF_BYTES) return unavailable();
      return new Response(pdf, {
        status: 200, headers: {...RESPONSE_HEADERS, 'Content-Type': 'application/pdf',
          'Content-Length': String(pdf.byteLength),
          'Content-Disposition': 'attachment; filename="SINJIRA_Livre_I_La_Cendre_du_Jugement.pdf"',
          'Cache-Control': 'public, max-age=300'},
      });
    } catch {
      return unavailable();
    }
  };
}
Deno.serve(createGiftHandler());
