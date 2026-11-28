import {getSupabase,requireUser,setStatus} from './sinjira-supabase.js';

const form=document.querySelector('[data-admin-license-form]');
const status=document.querySelector('[data-admin-license-status]');
const check=document.querySelector('[data-admin-license-check]');
const out=document.querySelector('[data-admin-license-output]');
const download=document.querySelector('[data-admin-license-download]');
const exportNote=document.querySelector('[data-admin-license-export-note]');
let last='',ready=false,busy=false,uncertain=false;

function syncControls(){
  const locked=!ready||busy||uncertain;
  for(const field of form.elements)field.disabled=locked;
  form.setAttribute('aria-busy',String(busy));
  download.disabled=!last;
}
async function generate(event){
  event.preventDefault();
  if(!ready||busy||uncertain)return;
  const d=new FormData(form);
  const body={product_slug:String(d.get('product_slug')||'').trim(),batch_code:String(d.get('batch_code')||'').trim(),quantity:Number(d.get('quantity')||0)};
  if(!body.product_slug||!body.batch_code||!Number.isInteger(body.quantity)||body.quantity<1||body.quantity>5000){
    setStatus(status,'Indiquez le produit, le lot et une quantité entière de 1 à 5 000.','error');return;
  }
  if(last&&!confirm('Un export est encore affiché. Confirmez avoir conservé les codes précédents avant de générer un autre lot.'))return;
  busy=true;syncControls();
  setStatus(status,'Génération sécurisée en cours. Ne quittez pas cette page.','info');
  try{
    const {data,error}=await getSupabase().functions.invoke('admin-license-codes',{body});
    if(error||!data?.ok||!Array.isArray(data.codes)||data.codes.length!==body.quantity||typeof data.batch?.batch_code!=='string'){
      uncertain=true;
      setStatus(status,'Génération non confirmée. Vérifiez le lot côté administration avant de recommencer. L’export précédent reste disponible.','error');
      return;
    }
    last=[`# SINJIRA™ — ${data.batch.batch_code}`,`# Produit: ${body.product_slug}`,`# Quantité: ${data.codes.length}`,`# Généré: ${new Date().toISOString()}`,'',...data.codes].join('\n');
    out.value=last;
    exportNote.textContent='Téléchargez et vérifiez le fichier : les codes bruts ne sont retournés qu’une seule fois.';
    setStatus(status,'Lot généré. Sauvegardez cet export maintenant.','success');
  }catch(_){
    uncertain=true;
    setStatus(status,'Génération non confirmée. Vérifiez le lot avant toute nouvelle tentative.','error');
  }finally{busy=false;syncControls();status?.focus();}
}
function exportCodes(){
  if(!last)return;
  const blob=new Blob([last],{type:'text/plain;charset=utf-8'});
  const url=URL.createObjectURL(blob),a=document.createElement('a');
  a.href=url;a.download='sinjira-codes-activation.txt';
  try{a.click();exportNote.textContent='Téléchargement demandé. Vérifiez que le fichier a bien été enregistré.';}
  finally{setTimeout(()=>URL.revokeObjectURL(url),1000);}
}
if(form&&out&&download){
  syncControls();
  form.addEventListener('submit',generate);
  download.addEventListener('click',exportCodes);
  try{
    await requireUser();
    const {data,error}=await getSupabase().functions.invoke('admin-license-codes',{body:{action:'health'}});
    if(error||!data?.ok)throw Error('access');
    ready=true;
    check.textContent='Accès vérifié. Les codes sont générés uniquement sur demande.';
  }catch(_){
    check.textContent='Accès ou service indisponible. Vérifiez votre session et votre authentification renforcée.';
  }finally{syncControls();}
}
