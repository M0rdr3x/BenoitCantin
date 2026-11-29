#!/usr/bin/env python3
"""Recette HTML/CSS administrative locale, sans session ni données privées."""
import os
from pathlib import Path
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
            assert min(result["heights"])>=48,(width,"cibles tactiles")
            assert not result["overflow"] and result["mainRight"]<=width+2,(width,"débordement")
            assert all(c["left"]>=-2 and c["right"]<=width+2 for c in result["controls"]),(width,"champs hors écran")
        # Les rubriques restent toutes visibles, sans défilement horizontal,
        # même avec texte agrandi et orientation paysage. Aucun module privé exécuté.
        for width,height,zoom in ((240,420,"100%"),(320,760,"200%"),(390,360,"100%"),(768,420,"200%"),(1440,844,"100%")):
            page.set_viewport_size({"width":width,"height":height})
            response=page.goto(urljoin(BASE,"admin/sinjira/"),wait_until="load",timeout=30000)
            assert response and response.ok
            page.evaluate("(zoom)=>document.documentElement.style.fontSize=zoom",zoom)
            nav=page.locator("#admin-sections")
            state=nav.evaluate("""el=>{
              const box=el.getBoundingClientRect();
              const buttons=[...el.querySelectorAll('button')];
              return {count:buttons.length,contained:buttons.every(b=>{
                const r=b.getBoundingClientRect();
                return r.left>=box.left-2&&r.right<=box.right+2&&r.height>=47.5&&b.scrollWidth<=b.clientWidth+2;
              }),overflow:el.scrollWidth>el.clientWidth+2,position:getComputedStyle(el).position};
            }""")
            assert state["count"]==15 and state["contained"] and not state["overflow"] and state["position"]=="static",(width,height,zoom,state)
            assert page.locator('.skip-link[href="#contenu"]').count()==1
            jump=page.locator(".admin-sections-jump")
            assert jump.get_attribute("href")=="#admin-sections"
            jump.focus()
            jump.press("Enter")
            assert page.evaluate("location.hash")== "#admin-sections"
            assert nav.get_attribute("tabindex")=="-1"
            assert page.locator('[data-admin-panel="documents"]').is_hidden()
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
        # Exécuter uniquement la fonction de dialogue officielle dans une page
        # isolée : scripts applicatifs et trafic externe bloqués.
        modal_context=browser.new_context(service_workers="block")
        try:
            modal_context.route("**/*",lambda route: route.continue_() if urlparse(route.request.url).hostname in {"127.0.0.1","localhost"} and route.request.resource_type!="script" else route.abort())
            modal_page=modal_context.new_page()
            source=(Path(__file__).resolve().parents[2]/"assets/js/sinjira-admin-console-core.js").read_text("utf-8")
            helper=source[source.index("let adminConfirmationPending=false;"):source.index("async function confirmListAction(")]
            for width,height,zoom in ((240,420,"100%"),(320,760,"200%"),(390,360,"100%"),(1440,844,"100%")):
                modal_page.set_viewport_size({"width":width,"height":height})
                response=modal_page.goto(urljoin(BASE,"admin/sinjira/"),wait_until="load",timeout=30000)
                assert response and response.ok
                modal_page.evaluate("(zoom)=>document.documentElement.style.fontSize=zoom",zoom)
                trigger=modal_page.locator(".admin-sections-jump")
                dialog=modal_page.locator("[data-admin-confirmation]")
                assert dialog.is_hidden()
                trigger.focus()
                modal_page.evaluate("()=>{"+helper+";window.fixtureConfirm=requestAdminConfirmation;window.fixtureAnswer='pending';fixtureConfirm('Document fictif — '+ 'identifiant'.repeat(20)).then(v=>window.fixtureAnswer=v);}")
                dialog.wait_for(state="visible")
                assert dialog.locator('[value="cancel"]').evaluate("el=>document.activeElement===el")
                state=dialog.evaluate("""el=>{const r=el.getBoundingClientRect();return {inside:r.left>=-2&&r.right<=innerWidth+2&&r.top>=-2&&r.bottom<=innerHeight+2,overflow:el.scrollWidth>el.clientWidth+2,targets:[...el.querySelectorAll('button')].every(b=>b.getBoundingClientRect().height>=47.5)};}""")
                assert state["inside"] and not state["overflow"] and state["targets"],(width,height,zoom,state)
                assert modal_page.evaluate("()=>fixtureConfirm('Deuxième opération')") is False
                modal_page.keyboard.press("Escape")
                modal_page.wait_for_function("window.fixtureAnswer===false")
                assert trigger.evaluate("el=>document.activeElement===el")
                modal_page.evaluate("()=>{window.fixtureAnswer='pending';fixtureConfirm('Confirmation fictive').then(v=>window.fixtureAnswer=v);}")
                dialog.locator('[value="confirm"]').click()
                modal_page.wait_for_function("window.fixtureAnswer===true")
                assert trigger.evaluate("el=>document.activeElement===el")
                assert dialog.locator("[data-admin-confirmation-question]").inner_text()==""
                # Filtre réel avec deux projets fictifs, aucune donnée privée.
                filter_helper=source[source.index("const boundAdminFilters=new WeakSet();"):source.index("async function requireSinjiraAdmin()")]
                toolbar=modal_page.locator('[data-admin-filter-for="admin-project-results"]')
                assert toolbar.is_hidden()
                modal_page.evaluate("()=>{"+filter_helper+";const box=document.getElementById('admin-project-results');box.innerHTML='<article data-list-status=active><strong>Épreuve du réseau</strong><span>Actif</span><button disabled>Modifier</button></article><article data-list-status=draft><strong>Autre projet</strong><span>Brouillon</span></article>';window.fixtureFilter=()=>applyAdminListFilter(box);fixtureFilter();}")
                field=toolbar.locator('input')
                assert field.is_visible()
                field.fill("epreuve reseau")
                assert modal_page.locator("#admin-project-results article").nth(0).is_visible()
                assert modal_page.locator("#admin-project-results article").nth(1).is_hidden()
                assert "1 résultat" in toolbar.locator("[data-filter-count]").inner_text()
                assert modal_page.locator("#admin-project-results button").is_disabled()
                field.fill("introuvable")
                assert "Aucun résultat" in toolbar.locator("[data-filter-count]").inner_text()
                modal_page.evaluate("()=>fixtureFilter()")
                assert field.input_value()=="introuvable"
                toolbar.locator("[data-filter-clear]").click()
                assert modal_page.locator("#admin-project-results article").nth(1).is_visible()
                assert field.evaluate("el=>document.activeElement===el")
                assert modal_page.locator("#admin-project-results button").is_disabled()
                assert toolbar.evaluate("el=>el.scrollWidth<=el.clientWidth+2")
                toolbar.locator("[data-filter-status]").select_option("draft")
                assert modal_page.locator("#admin-project-results article").nth(0).is_hidden()
                assert modal_page.locator("#admin-project-results article").nth(1).is_visible()
                toolbar.locator("[data-filter-status]").select_option("")
                toolbar.locator("[data-filter-sort]").select_option("asc")
                assert modal_page.locator("#admin-project-results article").nth(0).locator("strong").inner_text()=="Autre projet"
                toolbar.locator("[data-filter-sort]").select_option("original")
                assert "Épreuve" in modal_page.locator("#admin-project-results article").nth(0).inner_text()
                assert modal_page.locator("#admin-project-results button").is_disabled()
                modal_page.evaluate("""()=>{const box=document.getElementById('admin-project-results');for(let i=0;i<21;i++){const row=document.createElement('article');row.dataset.listStatus='draft';const title=document.createElement('strong');title.textContent='Projet fictif '+i;row.append(title);box.append(row);}fixtureFilter();}""")
                assert modal_page.locator("#admin-project-results article:visible").count()==20
                assert toolbar.locator("[data-filter-page]").inner_text()=="Page 1 sur 2"
                # Une pagination ou une nouvelle recherche ne relit pas les
                # textes des lignes déjà indexées. Le tri ne recrée aucun nœud.
                modal_page.evaluate("""()=>{window.fixtureReads=0;window.fixtureRows=[...document.querySelectorAll('#admin-project-results article')];for(const row of fixtureRows){const read=row.querySelectorAll.bind(row);row.querySelectorAll=(...args)=>{window.fixtureReads++;return read(...args);};}}""")
                toolbar.locator("[data-filter-next]").click()
                assert modal_page.locator("#admin-project-results article:visible").count()==3
                assert modal_page.evaluate("window.fixtureReads")==0
                assert toolbar.locator("[data-filter-next]").is_disabled()
                toolbar.locator("[data-filter-size]").select_option("50")
                assert modal_page.locator("#admin-project-results article:visible").count()==23
                toolbar.locator("[data-filter-clear]").click()
                assert modal_page.locator("#admin-project-results article:visible").count()==20
                assert modal_page.locator("#admin-project-results button").is_disabled()
                field.fill("fictif")
                assert "21 résultats" in toolbar.locator("[data-filter-count]").inner_text()
                toolbar.locator("[data-filter-sort]").select_option("desc")
                assert modal_page.evaluate("window.fixtureReads")==0
                assert modal_page.evaluate("()=>fixtureRows.every(row=>row.isConnected)")
                # Le nouvel index remplace les anciens résultats au rechargement.
                modal_page.evaluate("""()=>{const box=document.getElementById('admin-project-results');box.innerHTML='<article data-list-status=active><strong>Projet actualisé</strong></article>';fixtureFilter();}""")
                assert "Aucun résultat" in toolbar.locator("[data-filter-count]").inner_text()
                assert toolbar.locator("[data-filter-page]").inner_text()=="Page 1 sur 1"
                field.fill("actualise")
                assert modal_page.locator("#admin-project-results article:visible").count()==1
                assert toolbar.locator("[data-filter-next]").is_disabled()
        finally:
            modal_context.close()
        print(f"OK {ENGINE}: console, licences, précommandes et confirmations administratives 240–1440px, sans session.")
    finally:
        browser.close()
