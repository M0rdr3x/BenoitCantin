const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../assets/js/sinjira-admin-preorder-readiness-v24-5-41.js'),'utf8').replace(/^import[^\n]+\n/,'').replace(/\ninit\(\);\s*$/,'');
const product='sinjira-livre-01-la-cendre-du-jugement';
function data(){
 const d={product_slug:product,blockers:[],published_shipping_zones:1,published_pickup_points:1,published_tax_profiles:1,pickup_shipping_charge_cents:0};
 for(const k of ['ready_for_future_manual_opening','commercial_plan_published','paper_price_published','digital_price_published','release_date_published','terms_ready','availability_ready','shipping_estimate_ready','pickup_ready','tax_estimate_ready','paper_fulfillment_ready','shipping_customer_pays'])d[k]=true;
 for(const k of ['sales_enabled','checkout_enabled','payment_enabled','external_fulfillment_enabled','auto_conversion_allowed','external_carrier_api_enabled','external_shipping_purchase_enabled','taxes_calculated_by_sinjira'])d[k]=false;
 return d;
}
(async()=>{
 const nodes=new Map();let calls=0,next=data(),deny=false;
 const get=sel=>{if(!nodes.has(sel))nodes.set(sel,{dataset:{},textContent:'',innerHTML:'',replaceChildren(){this.innerHTML='';this.textContent=''},setAttribute(){}});return nodes.get(sel)};
 const s={auth:{getUser:async()=>({data:{user:{id:'fixture'}}}),mfa:{getAuthenticatorAssuranceLevel:async()=>({data:{currentLevel:deny?'aal1':'aal2'}})}},rpc:async n=>n==='is_sinjira_admin'?{data:true}:(calls++,{data:next})};
 const api=vm.runInNewContext(code+'\n({load,validChecklist,render,authorize:()=>{authorized=true}})',{document:{querySelector:get},getSupabase:()=>s,escapeHtml:String,friendlyBackendMessage:String});
 await api.load();assert.equal(calls,0);
 assert.equal(api.validChecklist(data()),true);assert.equal(api.validChecklist({}),false);
 api.authorize();await api.load();assert.match(get('[data-readiness-title]').textContent,/complète/);
 next={...data(),sales_enabled:true};await api.load();assert.equal(get('[data-readiness-title]').textContent,'Préparation incomplète');assert.match(get('[data-readiness-locks]').innerHTML,/ERREUR/);
 next={};await api.load();assert.equal(get('[data-readiness-title]').textContent,'État non vérifié');assert.equal(get('[data-readiness-locks]').textContent,'Verrous non vérifiés.');
 deny=true;await api.load();assert.equal(calls,3);assert.equal(get('[data-readiness-refresh]').disabled,true);
 console.log('OK checklist: accès, réponse invalide, verrous incohérents et état indisponible.');
})().catch(e=>{console.error(e);process.exitCode=1});
