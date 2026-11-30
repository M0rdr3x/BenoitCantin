import {getSupabase,requireUser,escapeHtml,formatDate} from './sinjira-supabase.js';

const blocksBox=document.querySelector('[data-social-blocks]');
const reportsBox=document.querySelector('[data-social-reports]');
const statusNode=document.querySelector('[data-social-safety-status]');
const refreshButton=document.querySelector('[data-social-safety-refresh]');
const filter=document.querySelector('[data-social-report-filter]');
let busy=false,ready=false,blocksReady=false,uncertain=false;
let reports=[];
function syncControls(){
  if(refreshButton)refreshButton.disabled=!ready||busy;
  for(const button of blocksBox?.querySelectorAll('[data-unblock]')||[]){
    button.disabled=busy||!blocksReady||uncertain;
  }
  blocksBox?.setAttribute('aria-busy',String(busy));
}
function validList(result){
  if(result?.error!==null||!Array.isArray(result.data))throw Error('SAFETY_READ_UNCONFIRMED');
  return result.data;
}
const reasonLabels={
  minor_safety:'Sécurité d’un mineur',
  grooming:'Grooming ou sollicitation d’un mineur',
  off_platform_minor_contact:'Tentative de déplacer un mineur hors plateforme',
  sexual_exploitation:'Prostitution, proxénétisme ou exploitation sexuelle',
  human_trafficking:'Traite, vente ou achat de personnes',
  paid_sexual_content:'Contenu sexuel payant',
  drugs_or_illicit_sales:'Vente de drogues ou commerce illicite',
  harassment:'Harcèlement',sexual_content:'Contenu sexuel',pressure:'Pression ou manipulation',scam:'Arnaque ou fraude',hate:'Propos haineux',threats:'Menaces',impersonation:'Usurpation',spam:'Spam',other:'Autre'
};
const sourceLabels={community:'Communauté',dating:'Rencontres',real:'Communauté',character:'Réseau personnage'};

function status(text,type='info'){
  if(!statusNode)return;
  statusNode.hidden=false;
  statusNode.dataset.statusType=type;
  statusNode.textContent=text;
}

function reportStatusLabel(value){
  return {open:'En cours',resolved:'Traité',dismissed:'Classé sans suite'}[value]||'État à vérifier';
}

function ensureModerationLink(){
  const section=reportsBox?.closest('section');
  if(!section||section.querySelector('[data-moderation-center-link]'))return;
  const link=document.createElement('div');
  link.className='hero-actions';
  link.dataset.moderationCenterLink='';
  link.style.marginTop='18px';
  link.innerHTML='<a class="btn btn-secondary" href="moderation.html">Voir mes décisions de modération et mes appels</a>';
  section.append(link);
}

async function loadBlocks(){
  if(!blocksBox)return;
  blocksReady=false;syncControls();
  const data=validList(await getSupabase().rpc('social_my_blocks'));
  if(data.some(row=>typeof row?.blocked_user_id!=='string'||!row.blocked_user_id))throw Error('BLOCK_LIST_INVALID');
  blocksBox.innerHTML=data.length?data.map(row=>`<div class="social-safety-row" data-blocked-user="${escapeHtml(row.blocked_user_id)}"><div><strong>${escapeHtml(row.display_label||'Membre SINJIRA™')}</strong><p>Bloqué le ${escapeHtml(formatDate(row.blocked_at))}</p></div><button class="btn btn-secondary btn-small" type="button" data-unblock aria-label="Débloquer ${escapeHtml(row.display_label||'ce membre')}">Débloquer</button></div>`).join(''):'<p>Aucun membre bloqué actuellement.</p>';
  for(const row of blocksBox.querySelectorAll('[data-blocked-user]')){
    row.querySelector('[data-unblock]')?.addEventListener('click',event=>unblock(row,event.currentTarget));
  }
  blocksReady=true;syncControls();
}

function confirmUnblock(label){
  const dialog=document.createElement('dialog');
  if(typeof dialog.showModal!=='function')return Promise.resolve(false);
  dialog.className='social-report-dialog';
  dialog.setAttribute('aria-labelledby','unblock-title');
  dialog.innerHTML='<form class="social-report-card" method="dialog"><h2 id="unblock-title">Débloquer ce membre ?</h2><p data-unblock-label></p><p>Son contenu pourra réapparaître et les interactions pourront redevenir possibles si les autres règles le permettent. Le signalement éventuel reste enregistré.</p><button class="btn btn-secondary" value="cancel" autofocus>Annuler</button><button class="btn btn-primary" value="confirm">Confirmer le déblocage</button></form>';
  dialog.querySelector('[data-unblock-label]').textContent=label;
  document.body.append(dialog);
  return new Promise(resolve=>{
    dialog.addEventListener('close',()=>{const accepted=dialog.returnValue==='confirm';dialog.remove();resolve(accepted);},{once:true});
    try{dialog.showModal();}catch{dialog.remove();resolve(false);}
  });
}
async function unblock(row,button){
  if(busy||uncertain||!blocksReady||!row.isConnected)return;
  if(navigator.onLine===false){status('Déblocage non lancé : connexion Internet indisponible.','info');return;}
  busy=true;syncControls();
  let confirmed=false;
  try{
    if(!await confirmUnblock(row.querySelector('strong')?.textContent||'Membre SINJIRA™'))return;
    if(!row.isConnected||navigator.onLine===false){status('Déblocage non lancé. Vérifiez votre connexion et actualisez la liste.','info');return;}
    status('Déblocage en cours…');
    const result=await getSupabase().rpc('social_unblock_user',{p_blocked_user_id:row.dataset.blockedUser});
    if(result?.error!==null||result.data!==true)throw Error('UNBLOCK_UNCONFIRMED');
    confirmed=true;
    await loadBlocks();
    if([...blocksBox.querySelectorAll('[data-blocked-user]')].some(item=>item.dataset.blockedUser===row.dataset.blockedUser)){
      throw Error('UNBLOCK_STILL_LISTED');
    }
    status('Membre débloqué.','success');
  }catch{
    uncertain=true;blocksReady=false;
    status(confirmed?'Membre débloqué, mais liste non actualisée. Actualisez la liste avant de poursuivre.':'Déblocage non confirmé. Actualisez la liste pour vérifier son état avant de réessayer.','error');
  }finally{
    busy=false;syncControls();
    if(!document.activeElement||document.activeElement===document.body||document.activeElement===document.documentElement||document.activeElement===button){
      const next=button.isConnected&&!button.disabled?button:refreshButton;
      if(next&&!next.disabled)next.focus({preventScroll:true});
    }
  }
}
function renderReports(){
  if(!reportsBox)return;
  const selected=filter?.value||'all';
  const visible=reports.filter(row=>selected==='all'||row.status===selected);
  reportsBox.innerHTML=visible.length?visible.map(row=>`<div class="social-safety-row"><div><strong>${escapeHtml(sourceLabels[row.source]||'Espace communautaire')} · ${escapeHtml(reasonLabels[row.reason]||'Signalement')}</strong><p>${escapeHtml(row.target_type||'contenu')} · ${escapeHtml(formatDate(row.created_at))}</p></div><span class="social-report-status ${['open','resolved','dismissed'].includes(row.status)?row.status:''}">${escapeHtml(reportStatusLabel(row.status))}</span></div>`).join(''):reports.length?'<p>Aucun signalement récent correspondant à ce filtre.</p>':'<p>Aucun signalement récent depuis ce compte.</p>';
}
async function loadReports(){
  if(!reportsBox)return;
  if(filter)filter.disabled=true;
  reports=validList(await getSupabase().rpc('social_my_reports',{p_limit:20}));
  renderReports();
  if(filter)filter.disabled=false;
}
async function refresh(){
  if(!ready||busy)return;
  if(navigator.onLine===false){status('Actualisation indisponible hors connexion.','info');return;}
  busy=true;syncControls();
  status(reportsBox?'Vérification des blocages et signalements…':'Vérification des blocages…');
  const results=await Promise.allSettled([loadBlocks(),loadReports()]);
  const [blocks,reportsResult]=results;
  if(blocks.status==='fulfilled')uncertain=false;
  else{blocksReady=false;if(blocksBox)blocksBox.textContent='Liste des blocages non confirmée. Actualisez pour réessayer.';}
  if(reportsResult.status==='rejected'&&reportsBox)reportsBox.textContent='Signalements non confirmés. Actualisez pour réessayer.';
  busy=false;syncControls();
  status(results.every(result=>result.status==='fulfilled')?'Informations actualisées.':'Certaines informations sont indisponibles. Actualisez pour réessayer.',results.every(result=>result.status==='fulfilled')?'success':'error');
}
(async()=>{
  try{
    await requireUser('/compte/connexion.html');
    ready=true;syncControls();
    ensureModerationLink();
    filter?.addEventListener('change',renderReports);
    refreshButton?.addEventListener('click',refresh);
    await refresh();
  }catch{
    status('Le centre de sécurité communautaire n’a pas pu charger vos données.','error');
  }
})();
