#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EDGE = ROOT / 'supabase/functions/life-story-delivery/index.ts'
FIXED_LOG = "console.error('[life-story-delivery]', { code: 'LIFE_STORY_DELIVERY_FAILED' });"

REQUIRED = {
    'log d’échec à code fixe': FIXED_LOG,
    'réponse d’échec générique': 'return errorResponse(req, 500);',
    'réponse utilisateur générique': "return new Response('Ce lien de remise n est pas disponible.'",
    'réponse non cachable': "'Cache-Control': 'private, no-store, max-age=0'",
    'référent masqué': "'Referrer-Policy': 'no-referrer'",
    'requête bornée': 'const MAX_REQUEST_BYTES = 256;',
    'lecture bornée par flux': 'const limited = await readLimitedUtf8BodyWithDeadline(req, MAX_REQUEST_BYTES, 8000);',
    'refus dépassement en flux': 'if (!limited.ok) return errorResponse(req, limited.reason === \'REQUEST_TIMEOUT\' ? 408 : 413);',
    'jeton strict 256 bits hex': '/^[a-f0-9]{64}$/',
    'empreinte enregistrée conforme': "typeof record.sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(record.sha256)",
    'calcul SHA-256 du PDF': "const actualDigest = hex(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)));",
    'refus PDF altéré': 'if (actualDigest !== record.sha256) return errorResponse(req, 410);',
    'comptage confirmé': "const { data: receipt, error: countError } = await service.rpc('service_life_story_register_download', { p_link_id: link.id });",
    'refus résultat absent ou erreur': "countError !== null || !receipt || typeof receipt !== 'object' || Array.isArray(receipt)",
    'reçu associé au document': "receipt.export_id !== link.export_id || typeof receipt.all_recipients_downloaded !== 'boolean'",
}

FORBIDDEN = {
    'message d’exception brut': 'error.message',
    'lecture non bornée': 'await req.text()',
    'JSON non borné': 'await req.json()',
    'conversion brute de l’erreur': 'String(error)',
    'sérialisation brute de l’erreur': 'JSON.stringify(error)',
    'objet erreur brut journalisé': "console.error('[life-story-delivery]', error)",
    'objet erreur brut journalisé double quote': 'console.error("[life-story-delivery]", error)',
    'stack brute journalisée': 'error.stack',
}


def validate(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        source = path.read_text('utf-8', errors='ignore')
    except OSError as exc:
        return [f'Fonction life-story-delivery illisible: {exc}']

    for label, marker in REQUIRED.items():
        if marker not in source:
            errors.append(f'Garde life-story-delivery absent: {label}.')

    lowered = source.lower()
    for label, marker in FORBIDDEN.items():
        if marker.lower() in lowered:
            errors.append(f'Garde life-story-delivery violé: {label}.')

    delivery_logs = [
        line.strip()
        for line in source.splitlines()
        if 'console.' in line and '[life-story-delivery]' in line
    ]
    if delivery_logs != [FIXED_LOG]:
        errors.append('Le journal life-story-delivery doit contenir exactement un code fixe sans détail backend.')

    catch_pos = source.rfind('} catch')
    fixed_log_pos = source.find(FIXED_LOG)
    response_pos = source.rfind('return errorResponse(req, 500);')
    if catch_pos < 0 or fixed_log_pos < catch_pos or response_pos < fixed_log_pos:
        errors.append('Le catch final doit journaliser uniquement le code fixe puis retourner l’erreur générique 500.')

    return errors


def self_test() -> None:
    safe = """
const MAX_REQUEST_BYTES = 256;
const token = 'a';
const headers = {
  'Cache-Control': 'private, no-store, max-age=0',
  'Referrer-Policy': 'no-referrer',
};
function errorResponse(req, status = 404) {
  return new Response('Ce lien de remise n est pas disponible.', { status, headers });
}
Deno.serve(async (req) => {
  if (!/^[a-f0-9]{64}$/.test(token)) return errorResponse(req);
  try {
    const limited = await readLimitedUtf8BodyWithDeadline(req, MAX_REQUEST_BYTES, 8000);
    if (!limited.ok) return errorResponse(req, limited.reason === 'REQUEST_TIMEOUT' ? 408 : 413);
    if (typeof record.sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(record.sha256)) return errorResponse(req, 410);
    const actualDigest = hex(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)));
    if (actualDigest !== record.sha256) return errorResponse(req, 410);
    const { data: receipt, error: countError } = await service.rpc('service_life_story_register_download', { p_link_id: link.id });
    if (countError !== null || !receipt || typeof receipt !== 'object' || Array.isArray(receipt)
        || receipt.export_id !== link.export_id || typeof receipt.all_recipients_downloaded !== 'boolean') {
      return errorResponse(req, 410);
    }
    return new Response('ok');
  } catch {
    console.error('[life-story-delivery]', { code: 'LIFE_STORY_DELIVERY_FAILED' });
    return errorResponse(req, 500);
  }
});
"""
    with TemporaryDirectory() as raw:
        path = Path(raw) / 'index.ts'
        path.write_text(safe, encoding='utf-8')
        clean = validate(path)
        if clean:
            raise AssertionError('Le cas sain doit passer: ' + ' | '.join(clean))

        mutations = {
            'empreinte ignorée': safe.replace('if (actualDigest !== record.sha256) return errorResponse(req, 410);', ''),
            'algorithme modifié': safe.replace("digest('SHA-256', bytes)", "digest('SHA-1', bytes)"),
            'reçu ignoré': safe.replace('countError !== null || !receipt', 'countError !== null'),
            'document non vérifié': safe.replace('receipt.export_id !== link.export_id', 'false'),
            'type du reçu non vérifié': safe.replace("typeof receipt.all_recipients_downloaded !== 'boolean'", 'false'),
            'message brut': safe.replace(
                '} catch {\n    console.error',
                '} catch (error) {\n    console.error',
            ).replace(
                FIXED_LOG,
                "console.error('[life-story-delivery]', error.message);",
            ),
            'objet brut': safe.replace(
                '} catch {\n    console.error',
                '} catch (error) {\n    console.error',
            ).replace(
                FIXED_LOG,
                "console.error('[life-story-delivery]', error);",
            ),
            'stack brute': safe.replace(
                '} catch {\n    console.error',
                '} catch (error) {\n    console.error',
            ).replace(
                FIXED_LOG,
                "console.error('[life-story-delivery]', error.stack);",
            ),
            'code fixe retiré': safe.replace(FIXED_LOG, "console.error('[life-story-delivery]');"),
            'réponse 500 retirée': safe.replace('return errorResponse(req, 500);', 'return errorResponse(req, 400);'),
            'lecture directe': safe.replace('const limited = await readLimitedUtf8BodyWithDeadline(req, MAX_REQUEST_BYTES, 8000);', 'const raw = await req.text();'),
            'refus du dépassement retiré': safe.replace('if (!limited.ok) return errorResponse(req, limited.reason === \'REQUEST_TIMEOUT\' ? 408 : 413);', ''),
            'no-store retiré': safe.replace("  'Cache-Control': 'private, no-store, max-age=0',\n", ''),
        }

        for label, mutated in mutations.items():
            if mutated == safe:
                raise AssertionError(f'Mutation sans effet: {label}')
            path.write_text(mutated, encoding='utf-8')
            detected = validate(path)
            if not detected:
                raise AssertionError(f'Régression non détectée: {label}')


def main() -> int:
    parser = argparse.ArgumentParser(description='Bloque toute fuite de détail backend dans les logs de life-story-delivery.')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()

    if args.self_test:
        self_test()
        print('OK auto-test life-story-delivery error security.')
        return 0

    errors = validate(EDGE)
    if errors:
        print(f'ÉCHEC life-story-delivery error security: {len(errors)} problème(s).')
        for error in errors:
            print('- ' + error)
        return 1

    print('OK life-story-delivery: logs backend sanitizés, réponse 500 générique et no-store préservé.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
