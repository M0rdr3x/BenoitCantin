import {getSupabase,escapeHtml,socialStatus,socialErrorStatus} from './sinjira-social-common.js?v=24.4.82';

const reasons=[
  ['minor_safety','Sécurité d’un mineur / situation préoccupante'],
  ['grooming','Grooming, manipulation ou sollicitation d’un mineur'],
  ['off_platform_minor_contact','Tentative de déplacer un mineur hors de SINJIRA™'],
  ['sexual_exploitation','Prostitution, proxénétisme ou exploitation sexuelle'],
  ['human_trafficking','Traite, vente ou achat de personnes'],
  ['paid_sexual_content','Contenu sexuel payant ou promotion type OnlyFans'],
  ['drugs_or_illicit_sales','Vente de drogues ou commerce illicite'],
  ['harassment','Harcèlement ou attaques répétées'],
  ['sexual_content','Contenu sexuel non désiré ou inapproprié'],
  ['pressure','Pression, manipulation ou partage forcé de coordonnées'],
  ['scam','Arnaque, fraude ou sollicitation financière'],
  ['hate','Propos haineux ou discriminatoires'],
  ['threats','Menaces ou intimidation'],
  ['impersonation','Usurpation ou identité trompeuse'],
  ['spam','Spam ou sollicitation répétitive'],
  ['other','Autre problème de sécurité']
];
let dialog=null;
let active=null;

function ensureDialog(){
  if(dialog)return dialog;
  dialog=document.createElement('dialog');
  dialog.className='social-report-dialog';
  dialog.setAttribute('aria-labelledby','social-report-title');
  dialog.setAttribute('aria-describedby','social-report-context');
  dialog.innerHTML=`<form method="dialog" class="social-report-card" data-social-report-form>
    <div class="social-report-head"><div><span class="eyebrow">Sécurité communautaire</span><h2 id="social-report-title">Signaler un contenu</h2></div><button class="btn btn-secondary btn-small" type="button" data-social-report-close>Fermer</button></div>
    <p id="social-report-context" data-social-report-context>Le signalement sera transmis à la modération SINJIRA™.</p>
    <div class="social-report-note"><strong>Protection prioritaire :</strong> les situations impliquant un mineur, l’exploitation sexuelle, la traite de personnes, la prostitution, le contenu sexuel payant et la vente de drogues sont interdites sur SINJIRA™.</div>
    <fieldset class="social-report-reasons"><legend>Motif (obligatoire)</legend>${reasons.map(([value,label])=>`<label class="social-report-reason"><input type="radio" name="reason" value="${escapeHtml(value)}" required><span>${escapeHtml(label)}</span></label>`).join('')}</fieldset>
    <label><strong>Détails utiles</strong><textarea name="details" maxlength="1200" placeholder="Expliquez brièvement ce qui pose problème. N’ajoutez pas d’informations personnelles inutiles."></textarea></label>
    <label class="social-report-block"><input type="checkbox" name="block"/><span>Bloquer aussi ce membre. Son contenu disparaîtra de vos espaces sociaux et vos interactions seront coupées.</span></label>
    <div class="social-report-note">La preuve envoyée à la modération est reconstruite côté serveur à partir du contenu canonique. Le navigateur ne choisit ni l’auteur ni le snapshot utilisé comme preuve.</div>
    <p data-social-report-feedback role="status" aria-live="polite" aria-atomic="true"></p>
    <div class="hero-actions"><button class="btn btn-primary" type="submit" data-social-report-submit>Envoyer le signalement</button><button class="btn btn-secondary" type="button" data-social-report-cancel>Annuler</button></div>
  </form>`;
  document.body.append(dialog);
  dialog.addEventListener('cancel',event=>{if(active?.busy)event.preventDefault();});
  for(const button of dialog.querySelectorAll('[data-social-report-close],[data-social-report-cancel]')){
    button.addEventListener('click',()=>{if(!active?.busy)dialog.close();});
  }
  dialog.addEventListener('close',()=>{
    const current=active;active=null;
    dialog.querySelector('form')?.reset();
    current?.resolve({confirmed:current.confirmed,uncertain:current.uncertain,blocked:current.blocked});
  });
  dialog.querySelector('form').addEventListener('submit',event=>{event.preventDefault();submitReport();});
  return dialog;
}

function errorMessage(error){
  const raw=String(error?.message||error||'');
  if(raw.includes('SOCIAL_REPORT_ALREADY_OPEN'))return 'Un signalement ouvert existe déjà pour ce contenu.';
  if(raw.includes('SOCIAL_REPORT_RATE_LIMIT'))return 'Trop de signalements ont été envoyés récemment. Réessayez plus tard.';
  if(raw.includes('SOCIAL_REPORT_SELF_FORBIDDEN'))return 'Vous ne pouvez pas signaler votre propre contenu.';
  if(raw.includes('SOCIAL_REPORT_TARGET_UNAVAILABLE'))return 'Ce contenu n’est plus disponible ou n’est plus accessible depuis votre compte.';
  if(raw.includes('SOCIAL_REPORT_DETAILS_TOO_LONG'))return 'Le détail du signalement est trop long.';
  if(raw.includes('RULES_REQUIRED'))return 'Les règles de la communauté doivent être acceptées avant d’utiliser ce signalement.';
  return 'Le signalement n’a pas pu être transmis.';
}

function reportFeedback(message){
  dialog.querySelector('[data-social-report-feedback]').textContent=message;
}
function syncReportControls(){
  const form=dialog.querySelector('form');
  const busy=!!active?.busy;
  form.setAttribute('aria-busy',String(busy));
  for(const field of form.elements){
    field.disabled=busy|| (!!active?.uncertain&&field!==form.elements.details&&
      !field.matches('[data-social-report-close],[data-social-report-cancel]'));
  }
  form.elements.details.readOnly=!!active?.uncertain;
}
async function submitReport(){
  if(!active||!dialog?.open||active.busy||active.uncertain||active.confirmed)return;
  const current=active;
  const form=dialog.querySelector('[data-social-report-form]');
  const reason=form.elements.reason.value;
  if(!reasons.some(([value])=>value===reason)){form.querySelector('[name="reason"]').reportValidity();return;}
  const details=String(form.elements.details.value||'').trim();
  const block=!!form.elements.block.checked;
  if(details.length>1200){reportFeedback('Le détail du signalement est trop long.');return;}
  if(!current.canProceed()){
    current.uncertain=true;syncReportControls();
    reportFeedback('Ce contenu n’est plus disponible dans le fil. Fermez cette fenêtre et vérifiez son état.');return;
  }
  if(navigator.onLine===false){
    reportFeedback('Connexion Internet indisponible. Vos précisions sont conservées. Réessayez après reconnexion.');return;
  }
  current.busy=true;syncReportControls();
  reportFeedback('Transmission du signalement en cours…');
  try{
    const {data,error}=await getSupabase().rpc('social_report_content',{
      p_network:current.network,
      p_target_type:current.targetType,
      p_target_id:current.targetId,
      p_reason:reason,
      p_details:details||null,
      p_block:block
    });
    if(error!==null){
      const message=errorMessage(error);
      if(message!=='Le signalement n’a pas pu être transmis.'){
        reportFeedback(message);return;
      }
      throw Error('REPORT_UNCONFIRMED');
    }
    if(data?.ok!==true||typeof data.report_id!=='string'||!data.report_id||data.blocked!==block){
      throw Error('REPORT_UNCONFIRMED');
    }
    current.confirmed=true;current.blocked=block;
    socialStatus(current.statusNode,block?'Signalement transmis. Le membre est aussi bloqué.':'Signalement transmis à la modération SINJIRA™.','success');
    try{await current.onDone?.({blocked:block});}
    catch{
      current.uncertain=true;
      socialStatus(current.statusNode,'Signalement transmis, mais actualisation impossible. Rechargez la page.','error');
    }
  }catch{
    current.uncertain=true;
    reportFeedback('Transmission non confirmée. Copiez vos précisions avant de fermer, puis vérifiez vos signalements dans Sécurité avant de réessayer.');
    socialStatus(current.statusNode,'Transmission non confirmée. Vérifiez vos signalements dans Sécurité.','error');
  }finally{
    current.busy=false;syncReportControls();
    if(current.confirmed&&dialog.open)dialog.close();
    else if(current.uncertain)dialog.querySelector('[data-social-report-cancel]').focus();
  }
}

export function openSocialReport({network,targetType,targetId,label='ce contenu',statusNode=null,onDone=null,canProceed=()=>true}){
  if(active)return Promise.resolve({confirmed:false,uncertain:false,blocked:false});
  const d=ensureDialog();
  if(typeof d.showModal!=='function'){
    socialStatus(statusNode,'Fenêtre de signalement indisponible dans ce navigateur. Aucune demande transmise.','error');
    return Promise.resolve({confirmed:false,uncertain:false,blocked:false});
  }
  return new Promise(resolve=>{
    active={network,targetType,targetId,label,statusNode,onDone,canProceed,resolve,busy:false,confirmed:false,uncertain:false,blocked:false};
    d.querySelector('form').reset();
    reportFeedback('');syncReportControls();
    d.querySelector('[data-social-report-context]').textContent=`Vous signalez ${label}. Choisissez le motif le plus précis possible.`;
    try{d.showModal();d.querySelector('[name="reason"]').focus();}
    catch{active=null;socialStatus(statusNode,'Fenêtre de signalement indisponible. Aucune demande transmise.','error');resolve({confirmed:false,uncertain:false,blocked:false});}
  });
}
