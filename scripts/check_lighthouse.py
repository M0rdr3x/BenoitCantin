#!/usr/bin/env python3
"""Contrat de performance mobile : empêcher les régressions silencieuses."""
import json
import math
import sys
from urllib.parse import urlsplit
from pathlib import Path

# Seuils de recette (marge CI), distincts des objectifs terrain Core Web Vitals.
THRESHOLDS = {
    "performance": 0.90,
    "accessibility": 0.95,
    "best-practices": 0.95,
    "seo": 0.95,
}
METRICS = {
    "largest-contentful-paint": 3500,
    "cumulative-layout-shift": 0.10,
    "total-blocking-time": 200,
}


def valid_number(value, maximum):
    return (type(value) in (int, float)
            and 0 <= value <= maximum and math.isfinite(value))


def validate(report, emit=print):
    failures = []
    if not isinstance(report, dict):
        return ["Rapport Lighthouse invalide."]
    if report.get("runtimeError"):
        failures.append("Lighthouse signale une erreur d'exécution.")
    categories = report.get("categories")
    audits = report.get("audits")
    if not isinstance(categories, dict) or not isinstance(audits, dict):
        return failures + ["Rapport Lighthouse incomplet."]
    for name, minimum in THRESHOLDS.items():
        category = categories.get(name)
        score = category.get("score") if isinstance(category, dict) else None
        if not valid_number(score, 1):
            failures.append(f"{name}: score absent ou invalide")
            continue
        pct = round(score * 100)
        emit(f"{name}: {pct}% (minimum {round(minimum * 100)}%)")
        if score < minimum:
            failures.append(f"{name}: {pct}% < {round(minimum * 100)}%")

    for audit_id, maximum in METRICS.items():
        audit = audits.get(audit_id)
        numeric = audit.get("numericValue") if isinstance(audit, dict) else None
        if not valid_number(numeric, float("inf")):
            failures.append(f"{audit_id}: mesure absente ou invalide")
            continue
        if audit_id == "cumulative-layout-shift":
            emit(f"CLS: {numeric:.3f} (maximum {maximum})")
        else:
            emit(f"{audit_id}: {round(numeric)} ms (maximum {maximum} ms)")
        if numeric > maximum:
            failures.append(f"{audit_id}: {numeric:.3f} > {maximum}")
    return failures


def diagnostic_metrics(report, emit=print):
    """Diagnostics numériques bornés, sans URL, DOM ou contenu utilisateur."""
    audits = report.get("audits", {})
    if not isinstance(audits, dict):
        return
    for audit_id in ("mainthread-work-breakdown", "bootup-time", "long-tasks",
                     "render-blocking-insight", "image-delivery-insight"):
        audit = audits.get(audit_id)
        if not isinstance(audit, dict):
            continue
        value = audit.get("numericValue")
        if valid_number(value, float("inf")):
            emit(f"DIAGNOSTIC {audit_id}: {value:.2f}")
        savings = audit.get("metricSavings")
        if isinstance(savings, dict):
            for metric in ("LCP", "FCP", "TBT", "CLS", "INP"):
                value = savings.get(metric)
                if valid_number(value, float("inf")):
                    emit(f"DIAGNOSTIC {audit_id} {metric}: {value:.2f}")


# Diagnostic agrégé : aucune URL brute, chaîne DOM, valeur libre ou donnée de session.
PUBLIC_BOOT_SCRIPTS = (
    "site.js", "sinjira-nav-boot-v2.js", "sinjira-pwa-install.js",
    "home-session-lazy-v24-5-1.js", "v19-session.js", "site-personality-v25.js",
    "sinjira-nouvel-an-2027.js", "sw.js",
)
MAIN_THREAD_GROUPS = (
    "scriptEvaluation", "styleLayout", "rendering", "parseHTML",
    "scriptParseCompile", "garbageCollection", "other",
)


def public_script_name(url):
    if not isinstance(url, str) or len(url) > 2048:
        return None
    try:
        parsed = urlsplit(url)
        if parsed.hostname not in ("127.0.0.1", "localhost", "www.benoitcantin.com", "benoitcantin.com"):
            return None
        if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
            return None
    except ValueError:
        return None
    for name in PUBLIC_BOOT_SCRIPTS:
        path = "/sw.js" if name == "sw.js" else "/assets/js/" + name
        if parsed.path == path:
            return name
    return None


def audit_items(report, audit_id):
    audits = report.get("audits", {})
    if not isinstance(audits, dict):
        return []
    audit = audits.get(audit_id, {})
    details = audit.get("details", {}) if isinstance(audit, dict) else {}
    items = details.get("items", []) if isinstance(details, dict) else []
    return items[:200] if isinstance(items, list) else []


def task_diagnostics(report, emit=print):
    """Aggregate only fixed labels and numbers; never print raw attribution URLs."""
    groups = {}
    for item in audit_items(report, "mainthread-work-breakdown"):
        if not isinstance(item, dict):
            continue
        key, duration = item.get("group"), item.get("duration")
        if isinstance(key, str) and key in MAIN_THREAD_GROUPS and valid_number(duration, 120000):
            groups[key] = groups.get(key, 0) + duration
    for key in MAIN_THREAD_GROUPS:
        if key in groups:
            emit(f"DIAGNOSTIC MAINTHREAD {key}: {groups[key]:.2f} ms")

    # Long-task duration is not identical to the Lighthouse TBT metric:
    # the estimated excess is diagnostic only, never a qualification criterion.
    buckets = {}
    for item in audit_items(report, "long-tasks"):
        if not isinstance(item, dict):
            continue
        duration = item.get("duration")
        if not valid_number(duration, 120000) or duration <= 50:
            continue
        key = public_script_name(item.get("url")) or "unattributed"
        count, total, peak = buckets.get(key, (0, 0, 0))
        buckets[key] = (count + 1, total + duration, max(peak, duration))
    for key in (*PUBLIC_BOOT_SCRIPTS, "unattributed"):
        if key in buckets:
            count, total, peak = buckets[key]
            emit(f"DIAGNOSTIC LONGTASK {key}: count={count}, total={total:.2f} ms, peak={peak:.2f} ms")


def boot_costs(report, emit=print):
    totals = {}
    for item in audit_items(report, "bootup-time"):
        if not isinstance(item, dict):
            continue
        value = item.get("total")
        name = public_script_name(item.get("url"))
        if name and valid_number(value, 120000):
            totals[name] = totals.get(name, 0) + value
    for name in PUBLIC_BOOT_SCRIPTS:
        if name in totals:
            emit(f"DIAGNOSTIC CPU {name}: {totals[name]:.2f} ms")


def self_test():
    def good():
        return {
            "categories": {name: {"score": value} for name, value in THRESHOLDS.items()},
            "audits": {name: {"numericValue": value} for name, value in METRICS.items()},
        }
    quiet = lambda _: None
    assert not validate(good(), quiet), "Les limites inclusives doivent être acceptées."
    for name, minimum in THRESHOLDS.items():
        report = good()
        report["categories"][name]["score"] = minimum - 0.01
        assert validate(report, quiet), name
        for invalid in (None, True, "0.95", -1, 1.1, float("nan"), float("inf")):
            report = good()
            report["categories"][name]["score"] = invalid
            assert validate(report, quiet), (name, invalid)
    for name, maximum in METRICS.items():
        report = good()
        report["audits"][name]["numericValue"] = maximum + 0.001
        assert validate(report, quiet), name
        for invalid in (None, False, "0", -1, float("nan"), float("inf")):
            report = good()
            report["audits"][name]["numericValue"] = invalid
            assert validate(report, quiet), (name, invalid)
        report = good()
        del report["audits"][name]
        assert validate(report, quiet), name
    report = good()
    report["runtimeError"] = {"code": "TEST_ERROR"}
    assert validate(report, quiet), "Erreur d'exécution non détectée."
    assert validate({}, quiet) and validate([], quiet)
    diagnostics = []
    diagnostic_metrics({"audits": {"bootup-time": {
        "numericValue": 300, "metricSavings": {"TBT": 100, "secret": 9},
        "details": {"url": "https://example.invalid/?secret=1"}}}}, diagnostics.append)
    assert diagnostics == ["DIAGNOSTIC bootup-time: 300.00",
                           "DIAGNOSTIC bootup-time TBT: 100.00"]
    costs = []
    boot_costs({"audits": {"bootup-time": {"details": {"items": [
        {"url": "http://127.0.0.1:4173/assets/js/site.js?v=1", "total": 20},
        {"url": "http://127.0.0.1:4173/assets/js/site.js?v=2", "total": 5},
        {"url": "https://example.invalid/assets/js/site.js", "total": 100},
        {"url": "http://127.0.0.1:4173/private/site.js?secret=fixture", "total": 100},
        {"url": "http://127.0.0.1:4173/assets/js/sw.js", "total": 100},
        {"url": "http://127.0.0.1:4173/sw.js", "total": True},
    ]}}}}, costs.append)
    assert costs == ["DIAGNOSTIC CPU site.js: 25.00 ms"]
    tasks = []
    task_diagnostics({"audits": {
        "mainthread-work-breakdown": {"details": {"items": [
            {"group": "styleLayout", "duration": 120},
            {"group": "styleLayout", "duration": 30},
            {"group": "secret", "duration": 999},
            {"group": [], "duration": 123},
            {"group": "rendering", "duration": True},
        ]}},
        "long-tasks": {"details": {"items": [
            {"url": "http://127.0.0.1:4173/assets/js/site.js?v=1", "duration": 100},
            {"url": "http://127.0.0.1:4173/assets/js/site.js?v=2", "duration": 70},
            {"url": "https://example.invalid/private?secret=fixture", "duration": 90},
            {"url": "http://127.0.0.1:4173/private/site.js", "duration": 60},
            {"url": "http://127.0.0.1:4173/assets/js/sw.js", "duration": 50},
            {"duration": float("nan")},
            {"duration": True},
            {"duration": 120001},
        ]}},
    }}, tasks.append)
    assert tasks == [
        "DIAGNOSTIC MAINTHREAD styleLayout: 150.00 ms",
        "DIAGNOSTIC LONGTASK site.js: count=2, total=170.00 ms, peak=100.00 ms",
        "DIAGNOSTIC LONGTASK unattributed: count=2, total=150.00 ms, peak=90.00 ms",
    ]
    empty = []
    task_diagnostics({"audits": {"long-tasks": {"details": {"items": "invalid"}}}}, empty.append)
    assert not empty
    print("OK auto-tests du contrat Lighthouse : limites, mesures absentes, rapports invalides et diagnostics bornés.")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: check_lighthouse.py <rapport.json> ou --self-test")
        return 2
    self_test()
    if sys.argv[1] == "--self-test":
        return 0
    try:
        report = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    except (OSError, ValueError) as exc:
        print(f"ECHEC Lighthouse : rapport illisible ({exc})")
        return 1
    failures = validate(report)
    if failures:
        if isinstance(report, dict):
            diagnostic_metrics(report)
            boot_costs(report)
            task_diagnostics(report)
        print("ECHEC Lighthouse mobile:")
        for item in failures:
            print("- " + item)
        return 1
    print("OK Lighthouse mobile: performance, accessibilité, bonnes pratiques, SEO et métriques de stabilité sous contrôle.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
