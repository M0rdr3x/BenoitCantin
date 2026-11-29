#!/usr/bin/env python3
"""Playwright — feuille de score Fracture, sur le site construit localement.
Aucun utilisateur, identité, connexion ni appel Supabase. Trois navigateurs.
"""
import os
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:4173/")
BROWSER = os.environ.get("BROWSER", "chromium")
ROUTE = "projets/sinjira/jeux/fracture-du-reseau-mere/feuille-de-score.html"


def check(condition, message):
    if not condition:
        raise AssertionError(f"{BROWSER}: {message}")


def check_rules_layout(browser):
    context=browser.new_context(locale="fr-CA",java_script_enabled=False,
                                service_workers="block",reduced_motion="reduce")
    try:
        page=context.new_page()
        page.goto(urljoin(BASE_URL,"projets/sinjira/jeux/fracture-du-reseau-mere/regles.html"),wait_until="domcontentloaded")
        check(page.locator('[data-fracture-print]').is_hidden(),"impression inactive affichée sans JS")
        check(page.locator('.fracture-rule-table.compact tbody tr').count()==18,"18 configurations attendues")
        for width in (240,320,390,768,1024,1440):
            page.set_viewport_size({"width":width,"height":780})
            state=page.evaluate("""() => ({
                overflow:document.documentElement.scrollWidth>innerWidth+2,
                tables:[...document.querySelectorAll('.fracture-rule-table')].every(e=>e.scrollWidth<=e.clientWidth+2),
                links:[...document.querySelectorAll('.fracture-rule-nav a')].every(e=>e.getBoundingClientRect().height>=47.5),
                sections:[...document.querySelectorAll('.fracture-rule-nav a')].every(a=>document.querySelector(a.hash)?.tabIndex===-1)
            })""")
            check(not state["overflow"] and state["tables"] and state["links"] and state["sections"],f"manuel à {width}px: {state}")
        page.locator('.fracture-rule-nav a[href="#identites"]').focus()
        page.keyboard.press("Enter")
        check(page.locator('#identites').evaluate("(e)=>document.activeElement===e"),"ancre des identités non focalisée")
    finally:
        context.close()
    context=browser.new_context(service_workers="block")
    try:
        page=context.new_page()
        page.add_init_script("window.print=()=>{window.__manualPrinted=true;};")
        page.goto(urljoin(BASE_URL,"projets/sinjira/jeux/fracture-du-reseau-mere/regles.html"),wait_until="domcontentloaded")
        page.locator('[data-fracture-print]').click()
        check(page.evaluate("window.__manualPrinted===true"),"commande d'impression non fonctionnelle")
    finally:
        context.close()


def run():
    check(BROWSER in {"chromium", "firefox", "webkit"}, "navigateur inconnu")
    with sync_playwright() as playwright:
        browser = getattr(playwright, BROWSER).launch()
        context = browser.new_context(locale="fr-CA", viewport={"width": 1280, "height": 900})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        response = page.goto(urljoin(BASE_URL, ROUTE), wait_until="domcontentloaded", timeout=30000)
        check(response is not None and response.status < 400, "route calculateur introuvable")
        page.wait_for_function(
            "() => document.querySelectorAll('#fracture-rounds-body tr').length===10",
            timeout=10000)
        check("3 sièges" in page.locator("#fracture-score-rules").inner_text(), "calcul des sièges")
        check("6 cartes" in page.locator("#fracture-score-rules").inner_text(), "2N cartes au centre")
        check(page.locator("#fracture-final-panel").is_hidden(), "accusation affichée avant 10 rondes")

        first = page.locator("#fracture-rounds-body tr").first
        first.locator("input[data-camp=resistance]").fill("1")
        first.locator("input[data-camp=reseau]").fill("2")
        check("Total impossible" in page.locator("#fracture-score-status").inner_text(),
              "score irréalisable accepté")
        first.locator("input[data-camp=resistance]").fill("4")
        for row in page.locator("#fracture-rounds-body tr").all()[1:]:
            row.locator("input[data-camp=resistance]").fill("3")
            row.locator("input[data-camp=reseau]").fill("3")
        check(page.locator("#fracture-final-panel").is_visible(),
              "accusation non affichée après 10 rondes")
        page.locator("#fracture-correct").fill("2")
        page.locator("#fracture-incorrect").fill("1")
        check(page.locator("#fracture-total-r").inner_text() == "31", "total Résistance")
        check(page.locator("#fracture-total-m").inner_text() == "29", "total Réseau-Mère")
        check(page.locator("#fracture-final-r").inner_text() == "37", "bonus Résistance")
        check(page.locator("#fracture-final-m").inner_text() == "32", "bonus Réseau-Mère")
        check("Camp gagnant : Résistance" in page.locator("#fracture-conclusion").inner_text(),
              "résultat final")
        check(page.evaluate(
            "() => !Object.keys(localStorage).some(k => k.startsWith('fracture-score'))"),
            "stockage de scores inattendu")

        # Une ronde corrigée ne doit jamais laisser un ancien résultat.
        first.locator("input[data-camp=resistance]").fill("1")
        check(page.locator("#fracture-total-r").inner_text()=="—", "ancien total de ronde affiché")
        check(page.locator("#fracture-bonus-r").inner_text()=="—", "ancien bonus affiché")
        check(page.locator("#fracture-final-panel").is_hidden(), "accusations visibles avec ronde invalide")
        check(first.locator("input[data-camp=resistance]").get_attribute("aria-invalid")=="true", "erreur non associée")
        first.locator("input[data-camp=resistance]").fill("4")
        check(page.locator("#fracture-final-r").inner_text()=="37", "scores précédents non restaurés")
        page.locator("#fracture-incorrect").fill("2")
        check(page.locator("#fracture-total-r").inner_text()=="31", "rondes valides effacées")
        check(page.locator("#fracture-bonus-r").inner_text()=="—", "bonus invalide affiché")
        page.locator("#fracture-incorrect").fill("1")
        page.locator("#fracture-humans").fill("13")
        page.once("dialog", lambda dialog: dialog.dismiss())
        page.locator("#fracture-score-config button[type=submit]").click()
        check(page.locator("#fracture-humans").input_value()=="3", "configuration annulée non restaurée")
        check(page.locator("#fracture-final-r").inner_text()=="37", "scores perdus après annulation")

        # Le format Express ne peut être activé qu'à partir de 13 humains.
        page.locator("#fracture-humans").fill("13")
        check(page.locator("#fracture-express").is_enabled(), "Express inaccessible à 13")
        page.locator("#fracture-express").check()
        page.once("dialog", lambda dialog: dialog.accept())
        page.locator("#fracture-score-config button[type=submit]").click()
        page.wait_for_function(
            "() => document.querySelectorAll('#fracture-rounds-body tr').length===6",
            timeout=10000)
        check("26 cartes" in page.locator("#fracture-score-rules").inner_text(),
              "26 cartes au centre pour 13 sièges")
        check("52 accusations" in page.locator("#fracture-score-rules").inner_text(),
              "seuls les humains déposent des accusations")
        check(page.locator("#fracture-final-panel").is_hidden(), "ancien score persistant")
        check(not errors, f"erreurs JavaScript : {errors[:3]}")
        context.close()

        mobile = browser.new_context(locale="fr-CA", viewport={"width": 390, "height": 844},
                                     has_touch=True)
        mobile_page = mobile.new_page()
        mobile_errors = []
        mobile_page.on("pageerror", lambda error: mobile_errors.append(str(error)))
        result = mobile_page.goto(urljoin(BASE_URL, ROUTE),
                                  wait_until="domcontentloaded", timeout=30000)
        check(result is not None and result.status < 400, "route mobile introuvable")
        mobile_page.wait_for_function(
            "() => document.querySelectorAll('#fracture-rounds-body tr').length===10",
            timeout=10000)
        check(mobile_page.evaluate(
            "() => document.documentElement.scrollWidth <= window.innerWidth+2"),
            "débordement horizontal mobile")
        check(mobile_page.locator("#fracture-score-config").is_visible(),
              "contrôles mobile invisibles")
        for width in (240,320,390,568,768,1024,1440):
            mobile_page.set_viewport_size({"width":width,"height":780})
            state=mobile_page.evaluate("""() => ({
                overflow:document.documentElement.scrollWidth>innerWidth+2,
                tables:[...document.querySelectorAll('.fracture-score-table-wrap')].every(e=>e.scrollWidth<=e.clientWidth+2),
                controls:[...document.querySelectorAll('#fracture-rounds-body input,.fracture-score-jump a')].every(e=>e.getBoundingClientRect().height>=47.5)
            })""")
            check(not state["overflow"] and state["tables"] and state["controls"],f"ergonomie à {width}px : {state}")
        check(not mobile_errors, f"erreurs JavaScript mobile : {mobile_errors[:3]}")
        mobile.close()
        check_rules_layout(browser)
        browser.close()
        print(f"OK score Fracture {BROWSER}: 3 joueurs, 13 Express, bonus, mobilité, confidentialité.")


if __name__ == "__main__":
    run()
