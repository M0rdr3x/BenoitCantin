#!/usr/bin/env python3
"""Contrat de performance mobile : empêcher les régressions silencieuses."""
import json
import math
import sys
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
    "home-session-lazy-v24-5-1.js", "v19-session.js", "site-personality-v25.js", "sw.js",
)


def boot_costs(report, emit=print):
    from urllib.parse import urlsplit
    audits = report.get("audits", {})
    if not isinstance(audits, dict):
        return
    audit = audits.get("bootup-time", {})
    details = audit.get("details", {}) if isinstance(audit, dict) else {}
    items = details.get("items", []) if isinstance(details, dict) else []
    if not isinstance(items, list):
        return
    totals = {}
    for item in items[:200]:
        if not isinstance(item, dict):
            continue
        value = item.get("total")
        url = item.get("url")
        if not valid_number(value, 120000) or not isinstance(url, str) or len(url) > 2048:
            continue
        try:
            parsed = urlsplit(url)
            if parsed.hostname not in ("127.0.0.1", "localhost", "www.benoitcantin.com", "benoitcantin.com"):
                continue
            if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
                continue
        except ValueError:
            continue
        for name in PUBLIC_BOOT_SCRIPTS:
            path = "/sw.js" if name == "sw.js" else "/assets/js/" + name
            if parsed.path == path:
                totals[name] = totals.get(name, 0) + value
                break
    for name in PUBLIC_BOOT_SCRIPTS:
        if name in totals:
            emit(f"DIAGNOSTIC CPU {name}: {totals[name]:.2f} ms")


# Catégories Lighthouse connues : les valeurs libres ne sont jamais affichées.
MAIN_THREAD_GROUPS = ("scriptEvaluation", "scriptParseCompile", "styleLayout",
                      "parseHTML", "paintCompositeRender", "garbageCollection", "other")


def workload_costs(report, emit=print):
    """Ventile les coûts sans publier d'URL, de labels libres ni de contenu DOM."""
    from urllib.parse import urlsplit
    audits = report.get("audits", {})
    if not isinstance(audits, dict):
        return

    def items(audit_id):
        audit = audits.get(audit_id, {})
        details = audit.get("details", {}) if isinstance(audit, dict) else {}
        values = details.get("items", []) if isinstance(details, dict) else []
        return values[:200] if isinstance(values, list) else []

    groups = {}
    for item in items("mainthread-work-breakdown"):
        if not isinstance(item, dict) or not valid_number(item.get("duration"), 120000):
            continue
        group = item.get("group")
        key = group if isinstance(group, str) and group in MAIN_THREAD_GROUPS else "unclassified"
        groups[key] = groups.get(key, 0) + item["duration"]
    for key in (*MAIN_THREAD_GROUPS, "unclassified"):
        if key in groups:
            emit(f"DIAGNOSTIC thread {key}: {groups[key]:.2f} ms")

    tasks = {}
    for item in items("long-tasks"):
        if not isinstance(item, dict) or not valid_number(item.get("duration"), 120000):
            continue
        duration = item["duration"]
        if duration < 50:
            continue
        key = "unclassified"
        url = item.get("url")
        if isinstance(url, str) and len(url) <= 2048:
            try:
                parsed = urlsplit(url)
                if (parsed.scheme in ("http", "https") and not parsed.username and not parsed.password
                        and parsed.hostname in ("127.0.0.1", "localhost", "www.benoitcantin.com", "benoitcantin.com")):
                    for name in PUBLIC_BOOT_SCRIPTS:
                        path = "/sw.js" if name == "sw.js" else "/assets/js/" + name
                        if parsed.path == path:
                            key = name
                            break
            except ValueError:
                pass
        count, total, peak = tasks.get(key, (0, 0, 0))
        tasks[key] = (count + 1, total + duration, max(peak, duration))
    # Durée brute de tâches, non équivalente au TBT calculé par Lighthouse.
    for key in (*PUBLIC_BOOT_SCRIPTS, "unclassified"):
        if key in tasks:
            count, total, peak = tasks[key]
            emit(f"DIAGNOSTIC long-task {key}: count={count} total={total:.2f} ms max={peak:.2f} ms")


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
    workload = []
    workload_costs({"audits": {
        "mainthread-work-breakdown": {"details": {"items": [
            {"group": "styleLayout", "duration": 80},
            {"group": "styleLayout", "duration": 20},
            {"group": "secret-label", "duration": 12},
            {"group": ["invalid"], "duration": 3},
            {"group": "scriptEvaluation", "duration": True},
        ]}},
        "long-tasks": {"details": {"items": [
            {"url": "http://127.0.0.1:4173/assets/js/site.js?secret=fixture", "duration": 65},
            {"url": "http://localhost/assets/js/site.js", "duration": 85},
            {"url": "https://example.invalid/secret", "duration": 100},
            {"url": "http://user@localhost/assets/js/site.js", "duration": 55},
            {"url": "http://localhost/private/site.js", "duration": 75},
            {"duration": 60}, {"duration": 49}, {"duration": False},
            {"duration": float("inf")}, {"duration": 120001},
        ]}},
    }}, workload.append)
    assert workload == ["DIAGNOSTIC thread styleLayout: 100.00 ms",
                        "DIAGNOSTIC thread unclassified: 15.00 ms",
                        "DIAGNOSTIC long-task site.js: count=2 total=150.00 ms max=85.00 ms",
                        "DIAGNOSTIC long-task unclassified: count=4 total=290.00 ms max=100.00 ms"]
    assert not any("secret" in line or "http" in line for line in workload)
    bounded = []
    workload_costs({"audits": {"long-tasks": {"details": {"items": [
        {"duration": 50} for _ in range(201)]}}}}, bounded.append)
    assert bounded == ["DIAGNOSTIC long-task unclassified: count=200 total=10000.00 ms max=50.00 ms"]
    print("OK auto-tests du contrat Lighthouse : limites, mesures absentes et rapports invalides.")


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
    if isinstance(report, dict):
        diagnostic_metrics(report)
        boot_costs(report)
        workload_costs(report)
    if failures:
        print("ECHEC Lighthouse mobile:")
        for item in failures:
            print("- " + item)
        return 1
    print("OK Lighthouse mobile: performance, accessibilité, bonnes pratiques, SEO et métriques de stabilité sous contrôle.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
