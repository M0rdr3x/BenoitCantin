#!/usr/bin/env python3
"""Géométrie des achats avec états fictifs; aucune session ni transaction."""
import os
from urllib.parse import urlparse, urljoin
from playwright.sync_api import sync_playwright, expect

BASE=os.environ.get("BASE_URL","http://127.0.0.1:4173/").rstrip("/")+"/"
ENGINE=os.environ.get("BROWSER","chromium")

def check_reservation_lock(browser):
    # Modules réels, RPC simulées : aucune session ni mutation serveur.
    ctx=browser.new_context(service_workers="block",viewport={"width":390,"height":760})
    try:
        ctx.route("**/*",lambda r:r.continue_() if urlparse(r.request.url).netloc==urlparse(BASE).netloc else r.abort())
        ctx.route("**/reservation-fixture.html",lambda r:r.fulfill(content_type="text/html",body="""<div data-preorder-root><p data-preorder-auth></p><form data-preorder-form method="post" hidden><select data-preorder-format><option value="digital">Numérique</option></select><input data-preorder-quantity type="number" value="1"><input type="checkbox" data-preorder-contact><input type="checkbox" data-preorder-disclosure><button data-preorder-submit>Réserver</button><button type="button" data-preorder-cancel hidden>Annuler</button></form><div data-preorder-state hidden></div><p data-preorder-status></p></div><script type="module" src="/assets/js/sinjira-preorders-v24-5-3.js"></script>"""))
        ctx.route("**/assets/js/sinjira-supabase.js",lambda r:r.fulfill(content_type="text/javascript",body="""window.calls=[];window.pending=[];window.readFail=false;
          export const escapeHtml=x=>String(x??'');export const formatDate=()=>'';export const getCurrentUser=async()=>({id:'fixture'});export const isSinjiraBackendConfigured=()=>true;
          export const setStatus=(node,msg)=>node.textContent=msg;
          export const getSupabase=()=>({rpc(name,payload){
            if(name==='product_preorder_my_status')return Promise.resolve(window.readFail?{error:Error('fixture')}:{data:{status:'reserved',quantity:1,preferred_format:'digital',payment_status:'not_collected',financial_commitment:false},error:null});
            window.calls.push({name,payload});return new Promise(resolve=>window.pending.push(resolve));
          }});"""))
        page=ctx.new_page()
        page.goto(urljoin(BASE,"reservation-fixture.html"))
        form=page.locator("[data-preorder-form]")
        expect(form).to_be_visible()
        qty=page.locator("[data-preorder-quantity]")
        submit=page.locator("[data-preorder-submit]")
        cancel=page.locator("[data-preorder-cancel]")
        status=page.locator("[data-preorder-status]")
        qty.fill("3")
        page.locator("[data-preorder-disclosure]").check()
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,value:false})")
        submit.click()
        assert page.evaluate("window.calls.length")==0 and qty.input_value()=="3"
        expect(status).to_contain_text("non lancée")
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,value:true});window.dispatchEvent(new Event('online'))")
        assert page.evaluate("window.calls.length")==0
        submit.click()
        expect(qty).to_be_disabled()
        expect(cancel).to_be_disabled()
        expect(form).to_have_attribute("aria-busy","true")
        page.evaluate("document.querySelector('form').dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))")
        assert page.evaluate("window.calls.length")==1
        assert page.evaluate("window.calls[0].payload.p_quantity")==3
        page.evaluate("window.pending.shift()({})")
        expect(status).to_contain_text("non confirmée")
        expect(qty).to_have_value("3")
        expect(submit).to_be_disabled()
        expect(cancel).to_be_disabled()
        expect(form).to_have_attribute("aria-busy","false")
        assert page.evaluate("window.calls.length")==1
    finally:
        ctx.close()


def check_fulfillment_recovery(browser):
    ctx=browser.new_context(service_workers="block",viewport={"width":390,"height":760})
    try:
        ctx.route("**/*",lambda r:r.continue_() if urlparse(r.request.url).netloc==urlparse(BASE).netloc else r.abort())
        for asset in ("sinjira-preorder-cost-summary-v24-5-25.js","sinjira-preorder-tax-estimate-v24-5-27.js"):
            ctx.route("**/"+asset+"*",lambda r:r.fulfill(content_type="text/javascript",body=""))
        ctx.route("**/fulfillment-fixture.html",lambda r:r.fulfill(content_type="text/html",body="""<div data-preorder-fulfillment><div data-pf-estimator hidden><select data-pf-zone></select><select data-pf-quantity><option>1</option><option>2</option></select><button data-pf-estimate>Estimer</button></div><div data-pf-estimator-empty></div><div data-pf-estimate-result hidden></div><div data-pf-pickup-list hidden></div><div data-pf-pickup-empty></div><div data-pf-preference-auth hidden></div><div data-pf-no-preorder hidden></div><div data-pf-preference-panel hidden><select data-pf-method><option value="undecided">Plus tard</option><option value="shipping">Livraison</option><option value="pickup">Ramassage</option></select><label data-pf-pickup-select-wrap hidden><select data-pf-pickup-select></select></label><button data-pf-save-preference>Enregistrer</button></div><p data-pf-preference-status hidden></p></div><script type="module" src="/assets/js/sinjira-preorder-fulfillment-v24-5-6.js"></script>"""))
        ctx.route("**/assets/js/sinjira-supabase.js",lambda r:r.fulfill(content_type="text/javascript",body="""window.estimates=[];window.saves=[];window.readFail=false;
          export const escapeHtml=x=>String(x??'');export const getCurrentUser=async()=>({id:'fixture'});export const isSinjiraBackendConfigured=()=>true;
          export const getSupabase=()=>({rpc(name,args){
            if(name==='product_preorder_fulfillment_options')return Promise.resolve({data:{shipping_estimates_enabled:true,shipping_zones:[{zone_code:'a',label:'A'},{zone_code:'b',label:'B'}]},error:null});
            if(name==='product_preorder_fulfillment_status')return Promise.resolve(window.readFail?{error:Error('fixture')}:{data:{fulfillment_preference:'undecided'},error:null});
            if(name==='product_preorder_shipping_estimate')return new Promise(resolve=>window.estimates.push({args,resolve}));
            if(name==='product_preorder_set_fulfillment_preference')return new Promise(resolve=>window.saves.push({args,resolve}));
            throw Error('RPC inattendue');
          }});"""))
        page=ctx.new_page()
        page.goto(urljoin(BASE,"fulfillment-fixture.html"))
        zone=page.locator("[data-pf-zone]"); qty=page.locator("[data-pf-quantity]")
        estimate=page.locator("[data-pf-estimate]"); result=page.locator("[data-pf-estimate-result]")
        method=page.locator("[data-pf-method]"); save=page.locator("[data-pf-save-preference]")
        status=page.locator("[data-pf-preference-status]")
        expect(save).to_be_enabled()
        zone.select_option("a"); estimate.click()
        qty.select_option("2"); zone.select_option("b")
        page.evaluate("window.estimates[0].resolve({data:[{zone_code:'a',zone_label:'A',currency:'CAD',estimate_min_cents:100,estimate_max_cents:200,shipping_customer_pays:true,estimate_nonbinding:true}],error:null})")
        expect(estimate).to_be_enabled()
        expect(result).to_contain_text("Choix modifié")
        estimate.click()
        page.evaluate("window.estimates[1].resolve({data:[{zone_code:'b',zone_label:'B',currency:'CAD',estimate_min_cents:300,estimate_max_cents:400,shipping_customer_pays:true,estimate_nonbinding:true}],error:null})")
        expect(result).to_contain_text("pour 2 exemplaire(s)")
        method.select_option("shipping")
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,value:false})")
        save.click()
        expect(status).to_contain_text("non lancé")
        assert page.evaluate("window.saves.length")==0
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,value:true})")
        save.click()
        expect(method).to_be_disabled()
        page.evaluate("document.querySelector('[data-pf-save-preference]').dispatchEvent(new MouseEvent('click'))")
        assert page.evaluate("window.saves.length")==1
        page.evaluate("window.saves[0].resolve({data:'true',error:null})")
        expect(status).to_contain_text("non confirmé")
        expect(method).to_have_value("shipping")
        expect(save).to_be_disabled()
        # Une lecture échouée ne doit jamais être assimilée à l’absence de réservation.
        page.goto(urljoin(BASE,"fulfillment-fixture.html"))
        expect(save).to_be_enabled()
        page.evaluate("window.readFail=true;window.dispatchEvent(new CustomEvent('sinjira:preorder-updated'))")
        expect(status).to_contain_text("Impossible de vérifier")
        expect(save).to_be_disabled()
        expect(page.locator("[data-pf-no-preorder]")).to_be_hidden()
    finally:
        ctx.close()


def check_cost_estimates(browser):
    ctx=browser.new_context(service_workers="block",viewport={"width":390,"height":760})
    try:
        ctx.route("**/*",lambda r:r.continue_() if urlparse(r.request.url).netloc==urlparse(BASE).netloc else r.abort())
        ctx.route("**/cost-fixture.html",lambda r:r.fulfill(content_type="text/html",body="""<main data-preorder-fulfillment><div class="sinjira-fulfillment-grid"></div></main><script type="module" src="/assets/js/sinjira-preorder-cost-summary-v24-5-25.js?v=24.5.46"></script><script type="module" src="/assets/js/sinjira-preorder-tax-estimate-v24-5-27.js?v=24.5.46"></script>"""))
        ctx.route("**/assets/js/sinjira-supabase.js",lambda r:r.fulfill(content_type="text/javascript",body="""window.shipping=[];window.taxes=[];
          export const escapeHtml=x=>String(x??'');export const isSinjiraBackendConfigured=()=>true;
          const guards={estimate_nonbinding:true,billing_authoritative:false,external_tax_api_enabled:false,final_tax_confirmation_required:true};
          export const getSupabase=()=>({rpc(name,args){
            if(name==='product_preorder_commercial_info')return Promise.resolve({data:{currency:'CAD',paper_price_cents:2000,digital_price_cents:1000,sales_enabled:false,checkout_enabled:false,payment_enabled:false,external_fulfillment_enabled:false,auto_conversion_allowed:false},error:null});
            if(name==='product_preorder_fulfillment_options')return Promise.resolve({data:{shipping_estimates_enabled:true,shipping_zones:[{zone_code:'a',label:'A'}]},error:null});
            if(name==='product_preorder_tax_options')return Promise.resolve({data:{...guards,tax_profiles:[{tax_code:'fixture',label:'Zone fictive'}]},error:null});
            if(name==='product_preorder_shipping_estimate')return new Promise(resolve=>window.shipping.push({args,resolve}));
            if(name==='product_preorder_tax_estimate')return new Promise(resolve=>window.taxes.push({args,resolve}));
            throw Error('RPC inattendue');
          }});
          window.ship=(i,min,max)=>window.shipping[i].resolve({data:[{zone_code:'a',zone_label:'A',currency:'CAD',estimate_min_cents:min,estimate_max_cents:max,shipping_customer_pays:true,estimate_nonbinding:true}],error:null});
          window.tax=(i,total)=>window.taxes[i].resolve({data:[{...guards,tax_code:'fixture',currency:'CAD',estimate_complete:true,subtotal_min_cents:1000,subtotal_max_cents:1000,estimated_tax_min_cents:100,estimated_tax_max_cents:100,estimated_total_min_cents:total,estimated_total_max_cents:total}],error:null});"""))
        page=ctx.new_page()
        page.goto(urljoin(BASE,"cost-fixture.html"))
        fmt=page.locator("[data-pcs-format]"); method=page.locator("[data-pcs-method]")
        zone=page.locator("[data-pcs-zone]"); qty=page.locator("[data-pcs-quantity]")
        total=page.locator("[data-pcs-total]"); tax=page.locator("[data-ptax-public]")
        tax_total=page.locator("[data-ptax-total]"); recalc=page.locator("[data-pcs-refresh]")
        expect(fmt).to_be_enabled()
        fmt.select_option("paper");method.select_option("shipping")
        expect(zone).to_have_value("")
        assert page.evaluate("window.shipping.length")==0
        zone.select_option("a")
        page.wait_for_function("window.shipping.length===1")
        page.evaluate("window.ship(0,100,200)")
        expect(total).not_to_contain_text("indisponible")
        qty.select_option("2")
        expect(total).to_contain_text("indisponible")
        page.wait_for_function("window.shipping.length===2")
        qty.select_option("3")
        page.wait_for_function("window.shipping.length===3")
        page.evaluate("window.ship(1,100,200);window.ship(2,500,200)")
        expect(page.locator("[data-pcs-shipping]")).to_contain_text("pas encore disponible")
        expect(total).to_contain_text("indisponible")
        fmt.select_option("digital");qty.select_option("1")
        expect(tax).to_be_enabled()
        tax.select_option("fixture")
        page.wait_for_function("window.taxes.length===1")
        page.evaluate("window.tax(0,999)")
        expect(page.locator("[data-ptax-tax]")).to_contain_text("incohérente")
        recalc.click()
        page.wait_for_function("window.taxes.length===2")
        page.evaluate("window.tax(1,1100)")
        expect(tax_total).not_to_contain_text("Indisponible")
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,value:false});window.dispatchEvent(new Event('offline'))")
        expect(total).to_contain_text("indisponible")
        expect(tax_total).to_contain_text("Indisponible")
        recalc.click()
        assert page.evaluate("window.taxes.length")==2
        page.evaluate("Object.defineProperty(navigator,'onLine',{configurable:true,value:true});window.dispatchEvent(new Event('online'))")
        assert page.evaluate("window.taxes.length")==2
        recalc.click()
        page.wait_for_function("window.taxes.length===3")
        page.evaluate("window.tax(2,1100)")
        expect(tax_total).not_to_contain_text("Indisponible")
        for width in (240,390,1440):
            page.set_viewport_size({"width":width,"height":760})
            assert recalc.bounding_box()["height"]>=47.5
    finally:
        ctx.close()


def check_cross_module_lock(browser):
    ctx=browser.new_context(service_workers="block",viewport={"width":390,"height":760})
    try:
        ctx.route("**/*",lambda r:r.continue_() if urlparse(r.request.url).netloc==urlparse(BASE).netloc else r.abort())
        for asset in ("sinjira-preorder-cost-summary-v24-5-25.js","sinjira-preorder-tax-estimate-v24-5-27.js"):
            ctx.route("**/"+asset+"*",lambda r:r.fulfill(content_type="text/javascript",body=""))
        ctx.route("**/coordination-fixture.html",lambda r:r.fulfill(content_type="text/html",body="""<div data-preorder-root><p data-preorder-coordination hidden></p><p data-preorder-auth></p><form data-preorder-form hidden><select data-preorder-format><option value="digital">Numérique</option></select><input data-preorder-quantity type="number" value="1"><input type="checkbox" data-preorder-contact><input type="checkbox" data-preorder-disclosure><button data-preorder-submit>Réserver</button><button type="button" data-preorder-cancel hidden>Annuler</button></form><div data-preorder-state hidden></div><p data-preorder-status></p></div><div data-preorder-fulfillment><div data-pf-preference-panel hidden><select data-pf-method><option value="undecided">Plus tard</option><option value="shipping">Livraison</option></select><select data-pf-pickup-select></select><button data-pf-save-preference>Enregistrer</button></div><p data-pf-preference-status hidden></p></div><script type="module" src="/assets/js/sinjira-preorders-v24-5-3.js"></script><script type="module" src="/assets/js/sinjira-preorder-fulfillment-v24-5-6.js"></script>"""))
        ctx.route("**/assets/js/sinjira-supabase.js",lambda r:r.fulfill(content_type="text/javascript",body="""window.calls=[];window.pending=[];window.method='undecided';window.prints=0;
          window.open=()=>{window.prints++;return null;};window.alert=()=>{};
          export const escapeHtml=x=>String(x??'');export const formatDate=()=>'';export const getCurrentUser=async()=>({id:'fixture'});export const isSinjiraBackendConfigured=()=>true;
          export const setStatus=(node,msg)=>node.textContent=msg;
          export const getSupabase=()=>({rpc(name,payload){
            if(name==='product_preorder_my_status')return Promise.resolve({data:{status:'reserved',quantity:1,preferred_format:'digital',payment_status:'not_collected',financial_commitment:false,fulfillment_preference:window.method,reservation_reference:'PR-0123456789ABCDEF'},error:null});
            if(name==='product_preorder_fulfillment_options')return Promise.resolve({data:{},error:null});
            if(name==='product_preorder_fulfillment_status')return Promise.resolve({data:{fulfillment_preference:window.method},error:null});
            window.calls.push({name,payload});return new Promise(resolve=>window.pending.push(resolve));
          }});"""))
        page=ctx.new_page()
        page.goto(urljoin(BASE,"coordination-fixture.html"))
        submit=page.locator("[data-preorder-submit]"); cancel=page.locator("[data-preorder-cancel]")
        method=page.locator("[data-pf-method]"); save=page.locator("[data-pf-save-preference]")
        qty=page.locator("[data-preorder-quantity]"); consent=page.locator("[data-preorder-disclosure]")
        notice=page.locator("[data-preorder-coordination]")
        expect(submit).to_be_enabled(); expect(save).to_be_enabled()
        print_button=page.locator("[data-preorder-print]")
        expect(print_button).to_be_enabled()
        other=ctx.new_page()
        other.goto(urljoin(BASE,"coordination-fixture.html"))
        expect(other.locator("[data-preorder-submit]")).to_be_enabled()
        expect(other.locator("[data-pf-save-preference]")).to_be_enabled()
        other.locator("[data-preorder-quantity]").fill("4")
        qty.fill("3"); consent.check(); method.select_option("shipping")
        save.click()
        expect(submit).to_be_disabled(); expect(cancel).to_be_disabled()
        expect(print_button).to_be_disabled()
        print_button.evaluate("el=>el.dispatchEvent(new MouseEvent('click'))")
        assert page.evaluate("window.prints")==0
        expect(notice).to_contain_text("en cours")
        page.evaluate("document.querySelector('form').dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))")
        assert page.evaluate("window.calls.length")==1
        page.evaluate("window.method='shipping';window.pending.shift()({data:true,error:null})")
        expect(page.locator("[data-preorder-status]")).to_contain_text("Confirmation actualisée")
        expect(submit).to_be_enabled(); expect(save).to_be_enabled()
        expect(qty).to_have_value("3"); expect(consent).not_to_be_checked()
        expect(page.locator("[data-preorder-state]")).to_contain_text("Livraison — frais à ma charge")
        expect(notice).to_be_hidden()
        expect(print_button).to_be_enabled()
        if other.evaluate("typeof BroadcastChannel==='function'"):
            expect(other.locator("[data-preorder-coordination]")).to_contain_text("autre onglet")
            expect(other.locator("[data-preorder-submit]")).to_be_disabled()
            expect(other.locator("[data-pf-save-preference]")).to_be_disabled()
            expect(other.locator("[data-preorder-print]")).to_be_disabled()
            expect(other.locator("[data-preorder-quantity]")).to_have_value("4")
            other.evaluate("document.querySelector('form').dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));document.querySelector('[data-preorder-print]').dispatchEvent(new MouseEvent('click'))")
            assert other.evaluate("window.calls.length===0&&window.prints===0")
        other.close()
        consent.check(); submit.click()
        expect(print_button).to_be_disabled()
        expect(save).to_be_disabled()
        page.evaluate("document.querySelector('[data-pf-save-preference]').dispatchEvent(new MouseEvent('click'))")
        assert page.evaluate("window.calls.length")==2
        page.evaluate("window.pending.shift()({})")
        expect(notice).to_contain_text("État à vérifier")
        expect(submit).to_be_disabled(); expect(save).to_be_disabled()
        expect(print_button).to_be_disabled()
        assert page.evaluate("window.calls.length")==2
    finally:
        ctx.close()


def run():
    assert urlparse(BASE).hostname in {"127.0.0.1","localhost"}
    assert ENGINE in {"chromium","firefox","webkit"}
    with sync_playwright() as p:
        browser=getattr(p,ENGINE).launch()
        try:
            ctx=browser.new_context(locale="fr-CA",service_workers="block",reduced_motion="reduce",viewport={"width":240,"height":800})
            ctx.route("**/*",lambda r:r.continue_() if urlparse(r.request.url).hostname in {"127.0.0.1","localhost"} else r.abort())
            ctx.route("**/assets/js/sinjira-*.js*",lambda r:r.fulfill(content_type="text/javascript",body="") if "nav-boot" not in r.request.url else r.continue_())
            page=ctx.new_page()
            page.goto(urljoin(BASE,"compte/mes-achats.html"),wait_until="load")
            expect(page.locator("[data-preorder-form]")).to_be_hidden()
            expect(page.locator("[data-pf-estimator]")).to_be_hidden()
            expect(page.locator("[data-pf-preference-panel]")).to_be_hidden()
            # Seulement des états DOM fictifs : aucun module de réservation chargé.
            page.evaluate("""() => {
                for(const s of ['[data-preorder-form]','[data-pf-estimator]','[data-pf-preference-panel]','[data-pf-pickup-select-wrap]'])document.querySelector(s).hidden=false;
                const zone=document.querySelector('[data-pf-zone]');
                zone.append(new Option('Zone fictive — '+ 'X'.repeat(80),'fixture'));
            }""")
            for width in (240,320,390,768,1024,1440):
                page.set_viewport_size({"width":width,"height":800})
                # Attendre le redimensionnement du viewport et le recalcul
                # des flèches du compte, sans masquer ni tolérer un débordement.
                page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                page.wait_for_function("(w) => innerWidth === w",arg=width)
                state=page.evaluate("""() => ({
                    viewport:innerWidth, root:document.documentElement.scrollWidth,
                    body:document.body.scrollWidth,
                    offenders:[...document.querySelectorAll('body *')].map(e=>{
                        const r=e.getBoundingClientRect(), s=getComputedStyle(e);
                        return {tag:e.tagName,cls:String(e.className),right:r.right,left:r.left,
                                width:r.width,scroll:e.scrollWidth,client:e.clientWidth,
                                overflow:s.overflowX};
                    }).filter(e=>e.width>0&&(e.right>innerWidth+2||e.left< -2||e.scroll>e.client+2)).slice(0,30)
                })""")
                assert state["root"]<=state["viewport"]+2, (width,state)
                for sel in (".purchases-jump-nav a","[data-preorder-submit]","[data-pf-estimate]","[data-pf-save-preference]","[data-preorder-format]","[data-pf-method]"):
                    for node in page.locator(sel).all():
                        r=node.bounding_box()
                        assert r and r["height"]>=47.5 and r["width"]>=44,(width,sel,r)
            # La longue zone reste sélectionnable, et la boîte de contrôle
            # reste contenue dans le label, même au minimum de largeur.
            page.set_viewport_size({"width":240,"height":800})
            zone=page.locator("[data-pf-zone]")
            zone.select_option("fixture")
            expect(zone).to_have_value("fixture")
            assert zone.evaluate("""e => {
                const r=e.getBoundingClientRect(), p=e.parentElement.getBoundingClientRect();
                return r.width>=44 && r.height>=47.5 && r.left>=p.left-1 && r.right<=p.right+1;
            }""")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2")
            for anchor in ("precommandes","reception","achats-payants"):
                page.locator(f'.purchases-jump-nav a[href="#{anchor}"]').click()
                assert page.evaluate("location.hash")=="#"+anchor
            assert page.locator("[data-preorder-disclosure]").is_checked() is False
            ctx.close()
            check_reservation_lock(browser)
            check_fulfillment_recovery(browser)
            check_cost_estimates(browser)
            check_cross_module_lock(browser)
        finally:
            browser.close()
    print(f"OK achats responsive: {ENGINE}")

if __name__=="__main__":
    run()
