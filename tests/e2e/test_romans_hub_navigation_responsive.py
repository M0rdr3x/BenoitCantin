#!/usr/bin/env python3
"""Parcours de la bibliothèque SINJIRA, sans session ni service privé."""
from __future__ import annotations

import os
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright
from isolated_supabase_api import install_isolated_supabase_api

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:4173/").rstrip("/") + "/"
BROWSER_NAME = os.environ.get("BROWSER", "chromium").lower()
TARGETS = ("livre-1", "precommande", "livre-2", "roman-4", "commentaires")
WIDTHS = (240, 320, 390, 768, 1024, 1440)


def check(condition, message):
    if not condition:
        raise AssertionError(f"{BROWSER_NAME}: {message}")


def check_posters(browser):
    for route, name in (("romans", "litterature"), ("jeux", "jeux")):
        for width, density in ((390, 1), (1440, 2)):
            context = browser.new_context(
                locale="fr-CA", viewport={"width": width, "height": 760},
                device_scale_factor=density, java_script_enabled=False,
                service_workers="block", reduced_motion="reduce",
            )
            try:
                page = context.new_page()
                page.goto(urljoin(BASE_URL, f"projets/sinjira/{route}/"),
                          wait_until="domcontentloaded", timeout=30_000)
                poster = page.locator(".sinjira-category-poster img")
                poster.scroll_into_view_if_needed()
                page.wait_for_function(
                    """() => {
                      const img = document.querySelector('.sinjira-category-poster img');
                      return img && img.complete && img.naturalWidth > 0;
                    }""", timeout=12_000)
                current = poster.evaluate("(img) => new URL(img.currentSrc).pathname")
                check(current in (
                    f"/assets/media/sinjira-{name}-poster-480.webp",
                    f"/assets/media/sinjira-{name}-poster-840.webp"),
                    f"{route}: source adaptative incorrecte : {current}")
                bounds = poster.bounding_box()
                check(bounds["x"] >= -2 and bounds["x"] + bounds["width"] <= width + 2,
                      f"{route}: affiche hors écran à {width}px")
            finally:
                context.close()


def check_lazy_comments(browser):
    context = browser.new_context(
        locale="fr-CA", viewport={"width": 390, "height": 760},
        service_workers="block", reduced_motion="reduce",
    )
    try:
        page = context.new_page()
        requested = []
        def mock_reader(route):
            requested.append(route.request.url)
            route.fulfill(status=200, content_type="application/javascript", body="export {};")
        page.route("**/assets/js/sinjira-reader.js?*", mock_reader)
        page.goto(urljoin(BASE_URL, "projets/sinjira/romans/"),
                  wait_until="load", timeout=30_000)
        check(not requested, "module commentaires chargé dès l’accueil des romans")
        page.locator('.sinjira-romans-jump-nav a[href="#commentaires"]').click()
        page.wait_for_function(
            "() => document.querySelector('#commentaires').dataset.commentsLoading === 'true'",
            timeout=10_000)
        page.wait_for_function(
            "() => performance.getEntriesByType('resource').some(e => e.name.includes('/sinjira-reader.js?'))",
            timeout=10_000)
        check(len(requested) == 1, "chargement différé absent ou doublé")
    finally:
        context.close()


def check_universe_resize(browser):
    """Les changements de largeur ne doivent déclencher aucune erreur JS."""
    context = browser.new_context(
        locale="fr-CA", viewport={"width": 390, "height": 760},
        has_touch=True, service_workers="block", reduced_motion="reduce",
    )
    try:
        install_isolated_supabase_api(context)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(urljoin(BASE_URL, "projets/sinjira/romans/"),
                  wait_until="load", timeout=30_000)
        nav = page.locator("nav.universe-subnav")
        nav.locator(".universe-scroll-button").first.wait_for(state="attached")
        for width in (320, 390, 1440, 240, 768, 390, 320, 1440, 390):
            page.set_viewport_size({"width": width, "height": 760})
            page.evaluate("""() => new Promise(resolve =>
                requestAnimationFrame(() => requestAnimationFrame(() =>
                    requestAnimationFrame(resolve))))""")
            check(nav.locator("a").count() >= 2, "rubriques perdues au redimensionnement")
            geometry = page.evaluate("""() => ({
                viewport: innerWidth,
                documentWidth: document.documentElement.scrollWidth,
                nav: (() => {
                    const n = document.querySelector('nav.universe-subnav');
                    const s = n.querySelector('.container');
                    return {className: n.className, width: n.clientWidth,
                            scrollWidth: n.scrollWidth, stripWidth: s.clientWidth,
                            stripScrollWidth: s.scrollWidth};
                })(),
                candidates: [...document.querySelectorAll('body *')]
                    .map(el => {
                        const r = el.getBoundingClientRect();
                        return {tag: el.tagName, id: el.id,
                            cls: String(el.className).slice(0, 100),
                            left: Math.round(r.left), right: Math.round(r.right),
                            position: getComputedStyle(el).position};
                    })
                    .filter(r => r.right > innerWidth + 2 || r.left < -2)
                    .sort((a,b) => b.right - a.right).slice(0, 20)
            })""")
            check(geometry["documentWidth"] <= geometry["viewport"] + 2,
                  f"débordement après redimensionnement à {width}px : {geometry}")
            hero = page.locator(".sinjira-category-hero-grid").evaluate("""grid => ({
                children: [...grid.children, ...grid.querySelectorAll('.sinjira-category-poster img')]
                    .map(el => {
                        const r = el.getBoundingClientRect();
                        return {tag: el.tagName, left: r.left, right: r.right, width: r.width};
                    }),
                viewport: innerWidth
            })""")
            check(len(hero["children"]) >= 3 and all(
                item["width"] > 0 and item["left"] >= -2 and
                item["right"] <= hero["viewport"] + 2 for item in hero["children"]
            ), f"présentation des romans hors écran à {width}px : {hero}")
            check(not errors, f"erreurs JavaScript après redimensionnement à {width}px : {errors}")
    finally:
        context.close()


def main():
    check(BROWSER_NAME in ("chromium", "firefox", "webkit"), "navigateur non reconnu")
    with sync_playwright() as playwright:
        browser = getattr(playwright, BROWSER_NAME).launch()
        try:
            for width in WIDTHS:
                context = browser.new_context(
                    locale="fr-CA",
                    viewport={"width": width, "height": 760},
                    reduced_motion="reduce",
                    java_script_enabled=False,
                    service_workers="block",
                )
                try:
                    page = context.new_page()
                    response = page.goto(
                        urljoin(BASE_URL, "projets/sinjira/romans/"),
                        wait_until="domcontentloaded",
                        timeout=30_000,
                    )
                    check(response is not None and response.status < 400,
                          f"bibliothèque absente à {width}px")
                    nav = page.locator("nav.sinjira-romans-jump-nav")
                    check(nav.count() == 1, "sommaire de lecture absent")
                    check(nav.get_attribute("aria-label") == "Accès rapide aux romans",
                          "sommaire sans nom accessible")
                    links = nav.locator("a")
                    check(links.count() == len(TARGETS), "sommaire incomplet")
                    for index, target in enumerate(TARGETS):
                        link = links.nth(index)
                        check(link.get_attribute("href") == "#" + target,
                              f"cible erronée pour {target}")
                        check(page.locator(f"section#{target}").count() == 1,
                              f"destination manquante : {target}")
                        check(link.bounding_box()["height"] >= 44,
                              f"cible tactile trop petite : {target} à {width}px")
                    dimensions = page.evaluate("""() => ({
                        body: document.documentElement.scrollWidth,
                        viewport: innerWidth,
                        navScroll: document.querySelector('.sinjira-romans-jump-nav .container').scrollWidth,
                        navVisible: document.querySelector('.sinjira-romans-jump-nav .container').clientWidth
                    })""")
                    check(dimensions["body"] <= dimensions["viewport"] + 2,
                          f"débordement horizontal global à {width}px : {dimensions}")
                    if width <= 390:
                        check(dimensions["navScroll"] > dimensions["navVisible"],
                              f"sommaire mobile non défilable à {width}px")
                    nav.locator('a[href="#roman-4"]').click()
                    check(page.evaluate("location.hash") == "#roman-4",
                          f"ancre Roman IV non fonctionnelle à {width}px")
                    top = page.locator("#roman-4").evaluate(
                        "(el) => el.getBoundingClientRect().top"
                    )
                    check(top >= 60, f"titre Roman IV masqué après navigation : {top}px")
                finally:
                    context.close()
            check_posters(browser)
            check_lazy_comments(browser)
            check_universe_resize(browser)
        finally:
            browser.close()
    print(f"OK {BROWSER_NAME}: sommaire Romans, 6 largeurs, clavier/tactile et sans JS")


if __name__ == "__main__":
    main()
