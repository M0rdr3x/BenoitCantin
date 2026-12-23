#!/usr/bin/env python3
"""Static regression guard for shared Edge Function response security headers.

Never fetches production data or secrets. All tests operate on tracked source.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "supabase/functions/_shared/cors.ts"

HEADERS = {
    "Access-Control-Allow-Origin": "https://www.benoitcantin.com",
    "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Vary": "Origin",
    "Cache-Control": "private, no-store, max-age=0",
    "Pragma": "no-cache",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def inspect(source: str) -> list[str]:
    errors: list[str] = []
    prefix = "export const corsHeaders = {"
    if source.count(prefix) != 1:
        return ["Missing or ambiguous shared CORS header object."]
    if any(c in source for c in ("\r", "\v", "\f", "\x85", "\u2028", "\u2029")):
        return ["Unexpected line separator in shared header module."]
    before, after = source.split(prefix, 1)
    object_source, separator, remainder = after.partition("};")
    if not separator:
        return ["Shared CORS header object is not closed."]

    # Deliberately accept only the reviewed literal header object. Reject
    # computed properties, spreads, alternate casing and unexpected headers.
    actual: dict[str, str] = {}
    lines = [line.strip() for line in object_source.split("\n")
             if line.strip() and not line.lstrip().startswith("//")]
    for i, line in enumerate(lines):
        match = re.fullmatch(r"'([A-Za-z0-9-]+)'\s*:\s*'([^'\\]*)'(,?)", line)
        if not match or (i < len(lines) - 1 and not match.group(3)):
            errors.append("Shared headers must contain only reviewed literal entries")
            continue
        key, value = match.group(1), match.group(2)
        if key in actual or key not in HEADERS:
            errors.append("Duplicate or unexpected shared header")
            continue
        actual[key] = value
    for key, expected in HEADERS.items():
        if actual.get(key) != expected:
            errors.append(f"{key}: missing or insecure value")

    # Validate the whole module, including executable code outside the object.
    # The helper is intentionally canonical: even a newline after return can
    # change JavaScript semantics (automatic semicolon insertion).
    expected_helper = """export function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { ...corsHeaders, 'Content-Type': 'application/json; charset=utf-8' }
  });
}"""
    if before.strip() or remainder.strip() != expected_helper:
        errors.append("Unexpected executable code or noncanonical JSON response helper")
    return errors


def self_test(source: str) -> None:
    baseline = inspect(source)
    if baseline:
        raise AssertionError("Baseline header contract failed: " + "; ".join(baseline))
    mutants = {
        "remove no-store": source.replace("  'Cache-Control': 'private, no-store, max-age=0',\n", ""),
        "cache public": source.replace("private, no-store, max-age=0", "public, max-age=3600"),
        "remove MIME guard": source.replace("  'X-Content-Type-Options': 'nosniff',\n", ""),
        "MIME sniffing allowed": source.replace("'X-Content-Type-Options': 'nosniff'", "'X-Content-Type-Options': 'sniff'"),
        "referrer disclosure": source.replace("'Referrer-Policy': 'no-referrer'", "'Referrer-Policy': 'unsafe-url'"),
        "wildcard origin": source.replace("'Access-Control-Allow-Origin': 'https://www.benoitcantin.com'", "'Access-Control-Allow-Origin': '*'"),
        "vary missing": source.replace("  'Vary': 'Origin',\n", ""),
        "JSON headers bypass": source.replace("headers: { ...corsHeaders, 'Content-Type'", "headers: { 'Content-Type'"),
        "mutation after declaration": source.replace("};\n", "};\ncorsHeaders['Cache-Control'] = 'public';\n", 1),
        "mutation after helper": source + "\ncorsHeaders['Vary'] = '*';\n",
        "executable prefix": "const extra = true;\n" + source,
        "helper hidden in comment": source.replace("export function json", "/* export function json", 1) + "*/\n",
        "early response bypass": source.replace("  return new Response", "  return new Response('unsafe');\n  return new Response", 1),
        "response status override": source.replace("    status,", "    status: 200,", 1),
        "duplicate response headers": source.replace("    headers:", "    headers: {},\n    headers:", 1),
        "object hidden in comment": "/*\n" + source + "*/\n",
        "line break after return": source.replace("return new Response", "return\nnew Response", 1),
        "noncanonical line separator": source.replace("// This", "//\u2028 This", 1),
        "duplicate conflicting cache": source.replace("  'Pragma': 'no-cache',", "  'Cache-Control': 'public',\n  'Pragma': 'no-cache',"),
    }
    anchor = "  'Pragma': 'no-cache',"
    for label, entry in {
        "alternate casing": "  'cache-control': 'public',",
        "alternate quoting": '  "Cache-Control": "public",',
        "computed property": "  ['Cache-Control']: 'public',",
        "unexpected header": "  'Access-Control-Allow-Credentials': 'true',",
        "spread before headers": "  ...unexpectedHeaders,",
        "spread after headers": "  ...unexpectedHeaders,",
    }.items():
        if label == "spread before headers":
            mutants[label] = source.replace("export const corsHeaders = {", "export const corsHeaders = {\n" + entry, 1)
        elif label == "spread after headers":
            mutants[label] = source.replace("  'Referrer-Policy': 'no-referrer'", "  'Referrer-Policy': 'no-referrer',\n" + entry, 1)
        else:
            mutants[label] = source.replace(anchor, entry + "\n" + anchor, 1)
    for label, mutant in mutants.items():
        if mutant == source or not inspect(mutant):
            raise AssertionError("Regression not detected: " + label)
    print(f"PASS: {len(mutants)} negative security mutations were rejected")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    source = TARGET.read_text(encoding="utf-8", errors="strict")
    if args.self_test:
        self_test(source)
        return 0
    findings = inspect(source)
    for finding in findings:
        print("ERROR Edge shared headers:", finding)
    if findings:
        return 1
    print("PASS: restrictive CORS origin, no-store, no-sniff and no-referrer "
          "are inherited by shared Edge responses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
