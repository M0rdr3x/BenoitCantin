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
    object_source = source.split(prefix, 1)[1].split("};", 1)[0]
    if not source.split(prefix, 1)[1].startswith(object_source + "};"):
        errors.append("Shared CORS header object is not closed.")

    # Deliberately accept only the reviewed literal header object. Reject
    # computed properties, spreads, alternate casing and unexpected headers.
    actual: dict[str, str] = {}
    lines = [line.strip() for line in object_source.splitlines()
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

    if "export function json(data: unknown, status = 200)" not in source:
        errors.append("Expected shared JSON response helper is missing")
    if "new Response(JSON.stringify(data)" not in source:
        errors.append("The helper must construct a JSON Response")
    if not re.search(
        r"headers:\s*\{\s*\.\.\.corsHeaders\s*,\s*'Content-Type':\s*"
        r"'application/json; charset=utf-8'\s*\}",
        source,
    ):
        errors.append("JSON helper does not inherit the security headers")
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
