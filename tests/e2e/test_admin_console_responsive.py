#!/usr/bin/env python3
"""Recette HTML/CSS administrative locale, sans session ni données privées."""
import os
from urllib.parse import urljoin, urlparse
from playwright.sync_api import sync_playwright

BASE=os.environ.get("BASE_URL","http://127.0.0.1:4173/")
ENGINE=os.environ.get("BROWSER","chromium")
assert urlparse(BASE).hostname in {"127.0.0.1","localhost"}, "Site local uniquement"

with sync_playwright() as p:
    browser=getattr(p,ENGINE).launch()
    try:
        context=browser.new_context(java_script_enabled=False,service_workers="block")
        context.route("**/*",lambda route: route.continue_() if urlparse(route.request.url).hostname in {"127.0.0.1","localhost"} else route.abort())
        page=context.new_page()
        for width in (240,320,390,768,1440):
            page.set_viewport_size({"width":width,"height":844})
            response=page.goto(urljoin(BASE,"admin/sinjira/"),wait_until="load",timeout=30000)
            assert response and response.ok
            result=page.evaluate("""() => {
              const main=document.querySelector('main');
              const tabs=[...document.querySelectorAll('[data-admin-tab]')];
              const labels=[...main.querySelectorAll('label[for]')];
              const controls=[...main.querySelectorAll('input:not([type=hidden]),select,textarea')].filter(el=>el.getClientRects().length);
              return {overflow:document.documentElement.scrollWidth>innerWidth+2,
                mainRight:main.getBoundingClientRect().right,
                labels:labels.length, valid:labels.every(el=>el.control),
                tabs:tabs.length, linked:tabs.every(el=>document.getElementById(el.getAttribute('aria-controls'))),
                heights:tabs.map(el=>el.getBoundingClientRect().height),
                controls:controls.map(el=>({left:el.getBoundingClientRect().left,right:el.getBoundingClientRect().right})),
                hidden:document.querySelector('[data-admin-panel="documents"]').getClientRects().length===0};
            }""")
            assert result["labels"]>=40 and result["valid"],(width,"libellés")
            assert result["tabs"]==15 and result["linked"] and result["hidden"],(width,"panneaux")
            assert min(result["heights"])>=44,(width,"cibles tactiles")
            assert not result["overflow"] and result["mainRight"]<=width+2,(width,"débordement")
            assert all(c["left"]>=-2 and c["right"]<=width+2 for c in result["controls"]),(width,"champs hors écran")
        for width in (240,320,390,768,1024,1440):
            page.set_viewport_size({"width":width,"height":844})
            response=page.goto(urljoin(BASE,"admin/sinjira/licences.html"),wait_until="load",timeout=30000)
            assert response and response.ok
            assert page.locator('[data-admin-license-form] [type="submit"]').is_disabled()
            assert page.locator('[data-admin-license-download]').is_disabled()
            state=page.evaluate("""() => ({
              overflow:document.documentElement.scrollWidth>innerWidth+2,
              labels:[...document.querySelectorAll('main label[for]')].every(el=>el.control),
              controls:[...document.querySelectorAll('main input,main textarea,main button,.universe-subnav a')].map(e=>({h:e.getBoundingClientRect().height,w:e.getBoundingClientRect().width}))
            })""")
            assert not state["overflow"] and state["labels"],(width,state)
            assert all(c["h"]>=47.5 and c["w"]>=44 for c in state["controls"]),(width,state)
        for width in (240,320,390,768,1024,1440):
            page.set_viewport_size({"width":width,"height":844})
            response=page.goto(urljoin(BASE,"admin/sinjira/precommandes.html"),wait_until="load",timeout=30000)
            assert response and response.ok
            for form in ("settings","zone-form","pickup-form"):
                assert page.locator(f'[data-pf-admin-{form}] button[type="submit"]').is_disabled()
            assert page.locator('[data-pf-admin-refresh]').is_disabled()
            state=page.evaluate("""() => ({
                overflow:document.documentElement.scrollWidth>innerWidth+2,
                labels:[...document.querySelectorAll('.pf-admin-form .field label')].every(el=>el.control),
                targets:[...document.querySelectorAll('.preorder-jump a,.universe-subnav a,.pf-admin-form button')].map(e=>({h:e.getBoundingClientRect().height,w:e.getBoundingClientRect().width}))
            })""")
            assert not state["overflow"] and state["labels"],(width,state)
            assert all(t["h"]>=47.5 and t["w"]>=44 for t in state["targets"]),(width,state)
        print(f"OK {ENGINE}: console, licences et précommandes administratives 240–1440px, sans session.")
    finally:
        browser.close()
