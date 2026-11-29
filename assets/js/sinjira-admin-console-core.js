import {getSupabase,requireUser,escapeHtml,setStatus} from './sinjira-supabase.js';

const status=document.querySelector('[data-admin-status]');
let projects=[];
const busyForms=new WeakSet();
const projectBaselines=new WeakMap();
// Signal local sans identifiant, contenu, jeton ou stockage persistant.
// Ce mécanisme est une précaution UX, pas un verrou transactionnel serveur.
let adminChangeChannel=null,adminDataStale=false;
function startAdminChangeChannel(){
  if(adminChangeChannel||typeof BroadcastChannel!=='function')return;
  try{
    adminChangeChannel=new BroadcastChannel('sinjira-admin-console-change-v1');
    adminChangeChannel.addEventListener('message',event=>{
      if(event.data!=='change-possible')return;
      adminDataStale=true;
      const notice=document.querySelector('[data-admin-stale-notice]');
      if(notice)notice.hidden=false;
    });
  }catch{adminChangeChannel=null;}
}
function publishAdminChange(){
  try{adminChangeChannel?.postMessage('change-possible');}catch{}
}
function canWriteAdminData(){
  if(!adminDataStale){
    if(typeof navigator!=='undefined'&&navigator.onLine===false){
      setStatus(status,'Vous semblez hors connexion. Vos saisies sont conservées. Rétablissez la connexion avant de réessayer.','error');
      return false;
    }
    return true;
  }
  setStatus(status,'Données possiblement modifiées dans un autre onglet. Vérifiez vos brouillons puis rechargez la page avant une nouvelle opération.','error');
  return false;
}
const watchedAdminForms=new Set();
let projectUnloadAttached=false;
function warnProjectUnload(event){
  event.preventDefault();
  event.returnValue='';
}
function syncProjectUnloadGuard(){
  if(typeof window==='undefined')return;
  let dirty=false;
  for(const form of watchedAdminForms){
    const pending=busyForms.has(form),changed=projectBaselines.get(form)!==projectDraftSnapshot(form);
    dirty=dirty||pending||changed;
    const notice=form.querySelector('[data-admin-draft-status]');
    if(notice){
      const message=pending?'Enregistrement en cours…':changed?'Modifications non enregistrées.':'';
      if(notice.textContent!==message)notice.textContent=message;
      notice.hidden=!message;
    }
  }
  if(dirty===projectUnloadAttached)return;
  projectUnloadAttached=dirty;
  if(dirty)window.addEventListener('beforeunload',warnProjectUnload);
  else window.removeEventListener('beforeunload',warnProjectUnload);
}
function watchAdminDraft(form){
  if(watchedAdminForms.has(form))return;
  projectBaselines.set(form,projectDraftSnapshot(form));
  watchedAdminForms.add(form);
  form.addEventListener('input',syncProjectUnloadGuard);
  form.addEventListener('change',syncProjectUnloadGuard);
  syncProjectUnloadGuard();
}
function watchProjectDraft(form){watchAdminDraft(form);}
function projectDraftSnapshot(form){
  // Lire aussi les contrôles temporairement désactivés pendant la sauvegarde.
  return JSON.stringify(Array.from(form.elements).filter(el=>el.name).map(el=>[el.name,
    el.type==='checkbox'?el.checked:el.type==='file'?Array.from(el.files||[],file=>[file.name,file.size,file.lastModified]):el.value]));
}
function rememberProjectDraft(form){
  projectBaselines.set(form,projectDraftSnapshot(form));
  syncProjectUnloadGuard();
  const mode=form.querySelector('[data-project-mode]');
  if(mode)mode.textContent=form.elements.id.value?'Modification d’un projet existant.':'Création d’un nouveau projet.';
}
function canReplaceProjectDraft(form,confirmDiscard=()=>window.confirm('Abandonner les modifications non enregistrées de ce projet ?')){
  if(busyForms.has(form))return false;
  return projectBaselines.get(form)===projectDraftSnapshot(form)||confirmDiscard();
}
function resetProjectDraft(form,reset=true){
  if(reset)form.reset();
  // Les champs hidden utilisent leur attribut value comme valeur par défaut.
  // Un reset natif seul ne garantit donc pas la suppression de l’identité.
  form.elements.id.value='';
  form.elements.slug.value='';
  rememberProjectDraft(form);
}
function beginForm(form){
  if(busyForms.has(form))return null;
  busyForms.add(form);
  const controls=Array.from(form.elements),previous=controls.map(el=>el.disabled);
  controls.forEach(el=>{el.disabled=true;});
  form.setAttribute('aria-busy','true');
  syncProjectUnloadGuard();
  return ()=>{controls.forEach((el,i)=>{el.disabled=previous[i];});form.setAttribute('aria-busy','false');busyForms.delete(form);syncProjectUnloadGuard();};
}
async function saveForm(form,write,refresh,message){
  if(!canWriteAdminData())return;
  const release=beginForm(form);if(!release)return;
  let saved=false;
  try{setStatus(status,'Enregistrement en cours…','info');try{await write();saved=true;}finally{publishAdminChange();}form.reset();if(watchedAdminForms.has(form))projectBaselines.set(form,projectDraftSnapshot(form));await refresh();setStatus(status,message,'success');}
  catch{setStatus(status,saved?'Enregistrement confirmé, mais actualisation impossible. Rechargez la page avant une nouvelle opération.':'Enregistrement non confirmé. Votre saisie est conservée. Vérifiez les données avant de réessayer pour éviter un doublon.','error');}
  finally{release();}
}

// Une opération à la fois par liste : le rafraîchissement remplace les lignes.
const busyActionLists=new WeakSet();
let adminConfirmationPending=false;
function requestAdminConfirmation(question){
  if(adminConfirmationPending)return Promise.resolve(false);
  const dialog=document.querySelector('[data-admin-confirmation]');
  if(!dialog||typeof dialog.showModal!=='function')return Promise.resolve(window.confirm(question));
  if(dialog.open)return Promise.resolve(false);
  const trigger=document.activeElement;
  dialog.querySelector('[data-admin-confirmation-question]').textContent=question;
  dialog.returnValue='';
  adminConfirmationPending=true;
  return new Promise(resolve=>{
    const finish=accepted=>{
      adminConfirmationPending=false;
      dialog.returnValue='';
      dialog.querySelector('[data-admin-confirmation-question]').textContent='';
      if(trigger?.isConnected&&!trigger.disabled)trigger.focus({preventScroll:true});
      resolve(accepted);
    };
    const onClose=()=>finish(dialog.returnValue==='confirm');
    dialog.addEventListener('close',onClose,{once:true});
    try{dialog.showModal();}catch{
      dialog.removeEventListener('close',onClose);
      finish(false);
    }
  });
}

// Ne déplacer le focus que si l'action l'a fait disparaître, jamais si
// l'administrateur a déjà navigué vers un autre contrôle.
function restoreAdminListFocus(box,trigger){
  const doc=box.ownerDocument;
  if(!doc||!trigger)return;
  if(doc.activeElement!==doc.body&&doc.activeElement!==trigger)return;
  if(trigger.isConnected&&!trigger.disabled&&trigger.getClientRects().length){trigger.focus({preventScroll:true});return;}
  const search=doc.querySelector('[data-admin-filter-for="'+box.id+'"] input[type="search"]');
  if(search&&!search.disabled&&search.getClientRects().length)search.focus({preventScroll:true});
}
async function confirmListAction(box,question,write,refresh,confirmAction=()=>requestAdminConfirmation(question)){
  if(busyActionLists.has(box)||!canWriteAdminData())return;
  // Réserver la liste avant l'attente de la confirmation asynchrone.
  busyActionLists.add(box);
  let accepted=false;
  try{accepted=await confirmAction();}catch{}
  if(accepted!==true){busyActionLists.delete(box);return;}
  if(!canWriteAdminData()){busyActionLists.delete(box);return;}
  const active=box.ownerDocument?.activeElement;
  const trigger=active&&box.contains(active)?active:null;
  const controls=Array.from(box.querySelectorAll('button,select'));
  const previous=controls.map(el=>el.disabled);
  controls.forEach(el=>{el.disabled=true;});
  box.setAttribute('aria-busy','true');
  let saved=false,refreshed=false;
  try{
    setStatus(status,'Opération en cours…','info');
    try{await write();saved=true;}finally{publishAdminChange();}
    await refresh();refreshed=true;
    setStatus(status,'Opération confirmée.','success');
  }catch{
    // Ne pas autoriser une deuxième décision sur une liste potentiellement périmée.
    setStatus(status,saved?'Opération confirmée, mais actualisation impossible. Rechargez la page avant toute nouvelle décision.':'Opération non confirmée. Rechargez la page et vérifiez son état avant de réessayer.','error');
    box.querySelectorAll('button,select').forEach(el=>{el.disabled=true;});
  }finally{
    box.setAttribute('aria-busy','false');
    if(refreshed){
      controls.forEach((el,i)=>{el.disabled=previous[i];});
      busyActionLists.delete(box);
    }
    restoreAdminListFocus(box,trigger);
  }
}

// Filtre uniquement les lignes déjà chargées et autorisées. Aucun stockage,
// appel réseau ou remplacement de nœud : les verrous et sélections restent intacts.
const boundAdminFilters=new WeakSet();
const adminFilterState=new WeakMap();
const adminStatusLabels={active:'Actif',development:'En développement',testing:'En test',draft:'Brouillon',review:'En révision',archived:'Archivé',approved:'Approuvé',pending:'En attente',refused:'Refusé',open:'Ouvert',closed:'Fermé',finished:'Terminé',cancelled:'Annulé',owner:'Propriétaire',account:'Autre compte',idea:'Idée'};
function normalizeAdminFilter(value){
  return String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('fr-CA').trim();
}
function applyAdminListFilter(box){
  const toolbar=document.querySelector('[data-admin-filter-for="'+box.id+'"]');
  if(!toolbar)return;
  const input=toolbar.querySelector('input[type="search"]'),count=toolbar.querySelector('[data-filter-count]'),clear=toolbar.querySelector('[data-filter-clear]');
  const statusFilter=toolbar.querySelector('[data-filter-status]'),sort=toolbar.querySelector('[data-filter-sort]'),size=toolbar.querySelector('[data-filter-size]');
  const prev=toolbar.querySelector('[data-filter-prev]'),next=toolbar.querySelector('[data-filter-next]'),pageLabel=toolbar.querySelector('[data-filter-page]');
  let state=adminFilterState.get(box);
  if(!state){state={rows:[],page:1};adminFilterState.set(box,state);}
  const current=Array.from(box.querySelectorAll(':scope > article'));
  const known=new Set(state.rows);
  if(current.length!==state.rows.length||current.some(row=>!known.has(row)))state.rows=current;
  // Index temporaire reconstruit après chaque chargement, jamais persisté.
  state.index=new Map(state.rows.map(row=>[row,{
    name:row.querySelector('strong')?.textContent||'',
    status:row.dataset.listStatus||'',
    text:normalizeAdminFilter(row.dataset.listSearch??Array.from(row.querySelectorAll('strong,span,p,small')).map(el=>el.textContent).join(' '))
  }]));
  state.sortKey=null;state.matchKey=null;
  const selected=statusFilter.value;
  const statuses=new Set(state.rows.map(row=>row.dataset.listStatus||'').filter(Boolean));
  if(selected)statuses.add(selected);
  statusFilter.replaceChildren();
  const addOption=(value,label)=>{const option=document.createElement('option');option.value=value;option.textContent=label;statusFilter.append(option);};
  addOption('','Tous');
  const labelFor=value=>Object.prototype.hasOwnProperty.call(adminStatusLabels,value)?adminStatusLabels[value]:value;
  for(const value of [...statuses].sort((a,b)=>labelFor(a).localeCompare(labelFor(b),'fr-CA')))addOption(value,labelFor(value));
  statusFilter.value=selected;
  const render=()=>{
    const terms=normalizeAdminFilter(input.value).split(/\s+/).filter(Boolean);
    if(state.sortKey!==sort.value){
      const ordered=state.rows.slice();
      if(sort.value==='asc'||sort.value==='desc'){
        const direction=sort.value==='asc'?1:-1;
        const collator=new Intl.Collator('fr-CA',{sensitivity:'base',numeric:true});
        ordered.sort((a,b)=>direction*collator.compare(state.index.get(a).name,state.index.get(b).name));
      }
      const actual=Array.from(box.querySelectorAll(':scope > article'));
      if(ordered.some((row,i)=>row!==actual[i]))for(const row of ordered)box.append(row);
      state.ordered=ordered;state.sortKey=sort.value;state.matchKey=null;
    }
    const ordered=state.ordered;
    const matchKey=JSON.stringify([statusFilter.value,terms]);
    if(state.matchKey!==matchKey){
      state.matches=ordered.filter(row=>{
        const {text,status}=state.index.get(row);
        return (!statusFilter.value||status===statusFilter.value)&&terms.every(term=>text.includes(term));
      });
      state.matchKey=matchKey;
    }
    const matches=state.matches;
    const perPage=size.value==='50'?50:20;
    const pages=Math.max(1,Math.ceil(matches.length/perPage));
    state.page=Math.max(1,Math.min(state.page,pages));
    const first=(state.page-1)*perPage;
    const visibleRows=new Set(matches.slice(first,first+perPage));
    for(const row of ordered){const hidden=!visibleRows.has(row);if(row.hidden!==hidden)row.hidden=hidden;}
    const visible=matches.length;
    count.textContent=visible===0&&ordered.length>0?'Aucun résultat. Modifiez ou effacez les filtres.':visible+' résultat'+(visible===1?'':'s')+' sur '+ordered.length+' chargé'+(ordered.length===1?'':'s')+'.'+(visible?' Affichage '+(first+1)+'–'+Math.min(first+perPage,visible)+'.':'');
    pageLabel.textContent='Page '+state.page+' sur '+pages;
    prev.disabled=state.page===1;next.disabled=state.page===pages;
    clear.disabled=!input.value&&!statusFilter.value&&sort.value==='original'&&size.value==='20';
  };
  if(!boundAdminFilters.has(toolbar)){
    boundAdminFilters.add(toolbar);
    const restart=()=>{state.page=1;render();};
    input.addEventListener('input',restart);
    for(const control of [statusFilter,sort,size])control.addEventListener('change',restart);
    clear.addEventListener('click',()=>{input.value='';statusFilter.value='';sort.value='original';size.value='20';restart();input.focus();});
    prev.addEventListener('click',()=>{if(!prev.disabled){state.page--;render();if(prev.disabled)next.focus();}});
    next.addEventListener('click',()=>{if(!next.disabled){state.page++;render();if(next.disabled)prev.focus();}});
  }
  toolbar.hidden=false;
  render();
}

async function requireSinjiraAdmin(){
  const s=getSupabase();
  const {data:{user},error:userError}=await s.auth.getUser();
  if(userError||!user){
    location.replace('/compte/connexion.html?next=/Admin/sinjira/');
    throw new Error('AUTH_REQUIRED');
  }
  const {data:isAdmin,error}=await s.rpc('is_sinjira_admin',{p_user_id:user.id});
  if(error||!isAdmin){
    location.replace('/compte/index.html');
    throw new Error('ADMIN_REQUIRED');
  }
  return user;
}

function adminAvatarUrl(path){
  if(!path) return '/assets/media/sinjira-emblem.webp';
  const {data}=getSupabase().storage.from('sinjira-avatars').getPublicUrl(path);
  return data?.publicUrl||'/assets/media/sinjira-emblem.webp';
}

async function call(action,extra={}){
  const {data,error}=await getSupabase().functions.invoke('admin-console',{body:{action,...extra}});
  if(error||!data?.ok)throw new Error(data?.error||error?.message||'Erreur administration');
  return data;
}
async function callReports(action,extra={}){
  const {data,error}=await getSupabase().functions.invoke('admin-reports',{body:{action,...extra}});
  if(error||!data?.ok)throw new Error(data?.error||error?.message||'Erreur rapports administrateur');
  return data;
}
function tabs(){
  document.querySelectorAll('[data-admin-tab]').forEach(b=>b.addEventListener('click',()=>{
    document.querySelectorAll('[data-admin-tab]').forEach(x=>x.removeAttribute('aria-current'));b.setAttribute('aria-current','page');
    document.querySelectorAll('[data-admin-panel]').forEach(p=>p.hidden=p.dataset.adminPanel!==b.dataset.adminTab);
  }));
}
async function dashboard(){
  const [{dashboard:d},{dashboard:r}]=await Promise.all([call('dashboard'),callReports('dashboard')]);
  const map={
    '[data-admin-users]':d.users,
    '[data-admin-projects]':d.projects,
    '[data-admin-docs]':d.approved_documents,
    '[data-admin-requests]':d.pending_requests,
    '[data-admin-playtests]':d.open_playtests,
    '[data-admin-contributions]':d.contributions,
    '[data-admin-reports]':r.game_reports,
    '[data-admin-active-parties]':r.active_parties,
    '[data-admin-finished-parties]':r.finished_parties
  };
  Object.entries(map).forEach(([s,v])=>{const n=document.querySelector(s);if(n)n.textContent=String(v??0)});
}
async function loadProjects(){
  projects=(await call('list_projects')).projects||[];
  const list=document.querySelector('[data-admin-project-list]');
  list.innerHTML=projects.map(p=>`<article class="admin-management-row" data-list-status="${escapeHtml(p.status||'')}" data-list-search="${escapeHtml([p.name,p.status,p.visibility].filter(Boolean).join(' '))}"><div><strong>${escapeHtml(p.name)}</strong><span>${escapeHtml(p.slug)} · ${escapeHtml(p.status)} · ${escapeHtml(p.visibility)}</span></div><button class="btn btn-secondary btn-small" data-edit-project="${p.id}">Modifier</button></article>`).join('');
  const opts='<option value="">Choisir un projet</option>'+projects.map(p=>`<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`).join('');
  document.querySelectorAll('[data-project-select]').forEach(s=>{const old=s.value;s.innerHTML=opts;s.value=projects.some(p=>String(p.id)===old)?old:'';});
  syncProjectUnloadGuard();
  applyAdminListFilter(list);
  list.querySelectorAll('[data-edit-project]').forEach(b=>b.addEventListener('click',()=>{
    const p=projects.find(x=>x.id===b.dataset.editProject),f=document.querySelector('[data-project-form]');if(!p||!canReplaceProjectDraft(f))return;
    Object.entries(p).forEach(([k,v])=>{if(f.elements[k]){if(f.elements[k].type==='checkbox')f.elements[k].checked=!!v;else f.elements[k].value=v??''}});
    rememberProjectDraft(f);
    f.elements.name.focus();
  }));
}
function bindProject(){
  const f=document.querySelector('[data-project-form]');
  rememberProjectDraft(f);
  watchProjectDraft(f);
  const newProject=f.querySelector('[data-new-project]');
  if(newProject){
    newProject.disabled=false;
    newProject.addEventListener('click',()=>{
      if(!canReplaceProjectDraft(f))return;
      resetProjectDraft(f);
      f.elements.name.focus();
    });
  }
  f.addEventListener('submit',async e=>{e.preventDefault();if(busyForms.has(f))return;const fd=new FormData(f),obj=Object.fromEntries(fd.entries());obj.allow_tester_requests=f.elements.allow_tester_requests.checked;
    await saveForm(f,()=>call('save_project',{project:obj}),async()=>{resetProjectDraft(f,false);await loadProjects();await dashboard();},'Projet enregistré.');})
}
// Un brouillon peut provenir d'un transfert interrompu : ne pas le publier
// depuis la liste. Cette garde UX ne remplace pas la vérification serveur.
function documentActions(state){
  if(state==='review')return ['approved','archived'];
  if(state==='draft'||state==='approved')return ['archived'];
  return [];
}
function documentPresentation(state){
  switch(state){
    case 'draft':return ['Brouillon','Téléversement à vérifier. Ne publiez pas une fiche de transfert interrompu.'];
    case 'review':return ['En révision','Vérifiez le document et son public cible avant de l’approuver.'];
    case 'approved':return ['Approuvé','Visible aux comptes autorisés selon le niveau d’accès.'];
    case 'archived':return ['Archivé','Non publié. Une remise en service nécessite une vérification du fichier.'];
    default:return ['Statut inconnu','Aucune décision disponible pour ce statut.'];
  }
}
function documentAccessLabel(level){
  switch(level){
    case 'account':return 'Compte joueur';
    case 'player':return 'Joueur approuvé';
    case 'tester':return 'Testeur approuvé';
    case 'admin':return 'Administration';
    default:return 'Niveau non reconnu';
  }
}
function documentDeclaredSize(value){
  if(typeof value!=='number'||!Number.isFinite(value)||value<=0)return 'Non renseignée';
  const unit=value>=1048576?'Mio':value>=1024?'Kio':'octets';
  const amount=unit==='Mio'?value/1048576:unit==='Kio'?value/1024:value;
  return new Intl.NumberFormat('fr-CA',{maximumFractionDigits:1}).format(amount)+' '+unit;
}
function renderAdminDocument(d){
  const [label,help]=documentPresentation(d.status),access=documentAccessLabel(d.access_level);
  const actions=documentActions(d.status);
  return `<article class="admin-management-row admin-document-row" data-list-status="${escapeHtml(d.status||'')}" data-list-search="${escapeHtml([d.title,d.projects?.name,d.version,d.status,label,d.access_level,access,d.document_type].filter(Boolean).join(' '))}"><div class="admin-document-copy"><strong>${escapeHtml(d.title)}</strong><span>${escapeHtml(d.projects?.name||'Projet non renseigné')} · v${escapeHtml(d.version||'—')}</span><span class="admin-document-state">${escapeHtml(label)}</span><span>Accès : ${escapeHtml(access)}</span><span>Taille déclarée : ${escapeHtml(documentDeclaredSize(d.file_size_bytes))}</span><span>Type déclaré : ${escapeHtml(d.document_type||'Non renseigné')}</span><p>${escapeHtml(help)}</p></div><div class="admin-row-actions">${actions.map(action=>`<button class="btn btn-secondary btn-small" type="button" data-doc="${escapeHtml(d.id)}" data-state="${action}">${action==='approved'?'Approuver':'Archiver'}</button>`).join('')}</div></article>`;
}
async function loadDocs(){
  const rows=(await call('list_documents')).documents||[],box=document.querySelector('[data-admin-document-list]');
  box.innerHTML=rows.map(renderAdminDocument).join('')||'<p>Aucun document.</p>';
  applyAdminListFilter(box);
  box.querySelectorAll('[data-doc]').forEach(b=>b.addEventListener('click',async()=>{
    const document_id=b.dataset.doc,nextStatus=b.dataset.state;
    const target=rows.find(d=>String(d.id)===document_id);
    if(!target||!documentActions(target.status).includes(nextStatus))return;
    const question=nextStatus==='approved'?'Approuver « '+target.title+' » pour le niveau « '+documentAccessLabel(target.access_level)+' » ? Assurez-vous que le fichier et son public cible ont été vérifiés. Les métadonnées déclarées ne prouvent pas l’intégrité du fichier.':'Archiver « '+target.title+' » ? Le document ne sera plus publié. Le fichier n’est pas supprimé par cette opération.';
    await confirmListAction(box,question,
      ()=>call('set_document_status',{document_id,status:nextStatus}),async()=>{await loadDocs();await dashboard();});
  }));
}
// Étapes confirmées séparément : aucun renvoi automatique ni journal de jetons.
async function performDocumentUpload(prepare,transfer,finalize,announce){
  announce('prepare');
  const prep=await prepare();
  if(!prep?.document?.id||prep?.upload?.bucket!=='sinjira-private-documents'||!prep.upload.path||!prep.upload.token)throw Error('UPLOAD_PREPARATION_UNCONFIRMED');
  announce('transfer');
  const result=await transfer(prep.upload);
  if(!result||result.error!==null)throw Error('UPLOAD_TRANSFER_UNCONFIRMED');
  announce('finalize');
  await finalize(prep.document.id);
  announce('confirmed');
}
function bindUpload(){
  const f=document.querySelector('[data-document-upload-form]');watchAdminDraft(f);
  const progress=f.querySelector('[data-document-upload-progress]'),submit=f.querySelector('button[type="submit"]');
  const messages={prepare:'Étape 1 sur 3 — préparation du document.',transfer:'Étape 2 sur 3 — transfert du fichier. Ne fermez pas la page.',finalize:'Étape 3 sur 3 — confirmation du document.',confirmed:'Téléversement confirmé. Actualisation de la liste…'};
  let blocked=false,stage='';
  const announce=next=>{stage=next;progress.hidden=false;progress.textContent=messages[next];};
  f.addEventListener('submit',async e=>{
    e.preventDefault();
    if(busyForms.has(f)||blocked)return;
    const file=f.elements.file.files?.[0],project=projects.find(p=>String(p.id)===f.elements.project_id.value);
    if(!file||!project){setStatus(status,'Choisissez un projet et un fichier.','error');return;}
    if(!Number.isFinite(file.size)||file.size<=0){setStatus(status,'Le fichier est vide. Choisissez un fichier non vide.','error');f.elements.file.focus();return;}
    if(!f.elements.title.value.trim()){setStatus(status,'Saisissez un titre de document.','error');f.elements.title.focus();return;}
    const publishStatus=f.elements.publish_status.value;
    await saveForm(f,async()=>{
      blocked=true;
      await performDocumentUpload(
        ()=>call('prepare_document_upload',{document:{project_id:project.id,project_slug:project.slug,title:f.elements.title.value,description:f.elements.description.value,document_type:f.elements.document_type.value,version:f.elements.version.value,access_level:f.elements.access_level.value,sort_order:f.elements.sort_order.value,filename:file.name,mime_type:file.type||'application/octet-stream',file_size_bytes:file.size}}),
        upload=>getSupabase().storage.from(upload.bucket).uploadToSignedUrl(upload.path,upload.token,file,{contentType:file.type||'application/octet-stream'}),
        document_id=>call('finalize_document',{document_id,status:publishStatus}),announce);
    },async()=>{await loadDocs();await dashboard();blocked=false;progress.textContent='Document téléversé et liste actualisée.';},'Document téléversé.');
    if(blocked){
      submit.disabled=true;
      progress.hidden=false;
      progress.textContent=stage==='confirmed'?'Téléversement confirmé, mais liste non actualisée. Rechargez la page avant un nouveau téléversement.':(messages[stage]||'Téléversement')+' Résultat non confirmé. Une fiche ou un fichier peut déjà exister. Vérifiez la liste des documents après rechargement avant de recommencer. Votre saisie reste disponible dans cette page.';
    }
  });
}
async function loadRequests(){
  const d=await call('list_access_requests'),emails=new Map((d.users||[]).map(u=>[u.id,u.email])),box=document.querySelector('[data-admin-request-list]');
  box.innerHTML=(d.requests||[]).map(r=>`<article class="admin-management-row" data-list-status="${escapeHtml(r.status||'')}"><div><strong>${escapeHtml(emails.get(r.user_id)||r.user_id)}</strong><span>${escapeHtml(r.projects?.name||'')} · ${escapeHtml(r.requested_level)} · ${escapeHtml(r.status)}</span><p>${escapeHtml(r.message||'')}</p></div>${r.status==='pending'?`<div class="admin-row-actions"><button class="btn btn-primary btn-small" data-request="${r.id}" data-decision="approved">Approuver</button><button class="btn btn-secondary btn-small" data-request="${r.id}" data-decision="refused">Refuser</button></div>`:''}</article>`).join('')||'<p>Aucune demande.</p>';
  applyAdminListFilter(box);
  box.querySelectorAll('[data-request]').forEach(b=>b.addEventListener('click',async()=>{
    const request_id=b.dataset.request,decision=b.dataset.decision;
    const target=(d.requests||[]).find(r=>String(r.id)===request_id&&r.status==='pending');
    if(!target||!['approved','refused'].includes(decision))return;
    await confirmListAction(box,(decision==='approved'?'Approuver':'Refuser')+' la demande de '+(emails.get(target.user_id)||target.user_id)+' pour « '+(target.projects?.name||'Projet')+' » ? Niveau demandé : '+target.requested_level+'.',
      ()=>call('review_access_request',{request_id,decision}),async()=>{await loadRequests();await dashboard();});
  }));
}
// Conserver uniquement des choix explicites, valides et liés au même compte.
function captureAccessSelections(box){
  const choices=new Map();
  for(const row of box.querySelectorAll('.admin-access-form')){
    const project=row.querySelector('[data-user-project]'),level=row.querySelector('[data-user-level]');
    if(project&&level)choices.set(project.dataset.userProject,{project:project.value,level:level.value});
  }
  return choices;
}
function configureAccessSelections(box,choices,completedUser=null){
  for(const row of box.querySelectorAll('.admin-access-form')){
    const project=row.querySelector('[data-user-project]'),level=row.querySelector('[data-user-level]'),button=row.querySelector('[data-grant]');
    if(!project||!level||!button)continue;
    const previous=project.dataset.userProject===completedUser?null:choices.get(project.dataset.userProject);
    const validProject=value=>!!value&&Array.from(project.options).some(option=>option.value===value&&!option.disabled);
    project.value=previous&&validProject(previous.project)?previous.project:'';
    level.value=previous&&(!previous.project||validProject(previous.project))&&['player','tester'].includes(previous.level)?previous.level:'';
    const update=()=>{button.disabled=!validProject(project.value)||!['player','tester'].includes(level.value);};
    project.addEventListener('change',update);level.addEventListener('change',update);update();
  }
}
async function loadUsers(completedUser=null){
  const {data,error}=await getSupabase().functions.invoke('admin-users',{body:{action:'list_users'}});if(error||!data?.ok)throw new Error(data?.error||error?.message||'Impossible de charger les joueurs');const users=data.users||[],box=document.querySelector('[data-admin-user-list]');
  const choices=captureAccessSelections(box);
  box.innerHTML=users.map(u=>`<article class="admin-user-card" data-list-status="${u.is_admin?'owner':'account'}"><div class="admin-user-identity"><img class="admin-user-avatar" src="${escapeHtml(adminAvatarUrl(u.avatar_path))}" alt="" loading="lazy" decoding="async"><div><strong>${escapeHtml(u.pseudo||u.display_name||u.email||'Joueur')}</strong><span>${escapeHtml(u.email||'')}</span>${u.is_admin?'<span class="role-chip role-chip--admin">Administrateur propriétaire</span>':''}</div></div><div class="role-stack">${(u.access||[]).map(a=>`<span class="role-chip">${escapeHtml(a.projects?.name||'Projet')}: ${escapeHtml(a.access_level)}</span>`).join('')}</div><div class="admin-access-form"><label>Projet<select data-user-project="${escapeHtml(u.id)}" aria-label="Projet pour ${escapeHtml(u.pseudo||u.display_name||u.email||'ce compte')}"><option value="">Choisir un projet</option>${projects.map(p=>`<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`).join('')}</select></label><label>Niveau d’accès<select data-user-level="${escapeHtml(u.id)}" aria-label="Niveau d’accès pour ${escapeHtml(u.pseudo||u.display_name||u.email||'ce compte')}"><option value="">Choisir un niveau</option><option value="player">Joueur approuvé</option><option value="tester">Testeur</option></select></label><button class="btn btn-secondary btn-small" type="button" data-grant="${escapeHtml(u.id)}" disabled>Accorder</button></div></article>`).join('');
  configureAccessSelections(box,choices,completedUser);
  applyAdminListFilter(box);
  box.querySelectorAll('[data-grant]').forEach(b=>b.addEventListener('click',async()=>{
    const id=b.dataset.grant,target=users.find(u=>String(u.id)===id);
    const selection=b.closest('.admin-access-form');
    const project_id=selection?.querySelector('[data-user-project]')?.value,access_level=selection?.querySelector('[data-user-level]')?.value;
    const project=projects.find(p=>String(p.id)===project_id);
    if(!target||!project||!['player','tester'].includes(access_level))return;
    await confirmListAction(box,'Accorder l’accès '+(access_level==='tester'?'Testeur':'Joueur approuvé')+' à '+(target.pseudo||target.display_name||target.email||id)+' pour « '+project.name+' » ?',
      ()=>call('grant_access',{user_id:id,project_id,access_level}),()=>loadUsers(id));
  }));
}
async function loadPlaytests(){
  const rows=(await call('list_playtests')).playtests||[],box=document.querySelector('[data-admin-playtest-list]');
  box.innerHTML=rows.map(p=>`<article class="admin-user-card" data-list-status="${escapeHtml(p.status||'')}"><div><strong>${escapeHtml(p.title)}</strong><span>${escapeHtml(p.projects?.name||'')} · ${escapeHtml(p.status)}</span></div><div>${(p.playtest_participants||[]).map(x=>`<div class="admin-participant-row"><span>${escapeHtml(x.user_id)} · ${escapeHtml(x.status)}</span>${x.status==='applied'?`<button class="btn btn-secondary btn-small" data-pt="${p.id}" data-user="${x.user_id}" data-state="approved">Approuver</button><button class="btn btn-secondary btn-small" data-pt="${p.id}" data-user="${x.user_id}" data-state="refused">Refuser</button>`:''}</div>`).join('')||'<small>Aucune candidature.</small>'}</div></article>`).join('')||'<p>Aucun playtest.</p>';
  applyAdminListFilter(box);
  box.querySelectorAll('[data-pt]').forEach(b=>b.addEventListener('click',async()=>{
    const playtest_id=b.dataset.pt,user_id=b.dataset.user,nextStatus=b.dataset.state;
    const target=rows.find(p=>String(p.id)===playtest_id);
    if(!target||!target.playtest_participants?.some(p=>String(p.user_id)===user_id&&p.status==='applied')||!['approved','refused'].includes(nextStatus))return;
    await confirmListAction(box,(nextStatus==='approved'?'Approuver':'Refuser')+' la candidature '+user_id+' au playtest « '+target.title+' » ?',
      ()=>call('review_playtest_participant',{playtest_id,user_id,status:nextStatus}),loadPlaytests);
  }));
}
function bindPlaytest(){
  const f=document.querySelector('[data-playtest-form]');watchAdminDraft(f);f.addEventListener('submit',async e=>{e.preventDefault();if(busyForms.has(f))return;const playtest=Object.fromEntries(new FormData(f).entries());await saveForm(f,()=>call('save_playtest',{playtest}),async()=>{await loadPlaytests();await dashboard();},'Playtest enregistré.');})
}
async function loadExtensions(){
  const d=await call('list_extensions'),box=document.querySelector('[data-admin-extension-list]'),signals=document.querySelector('[data-extension-signals]');
  box.innerHTML=(d.extensions||[]).map(e=>`<article class="admin-management-row"><div><strong>${escapeHtml(e.title)}</strong><span>${escapeHtml(e.projects?.name||'')} · ${escapeHtml(e.status)}</span><p>${escapeHtml(e.description||'')}</p></div></article>`).join('')||'<p>Aucune extension.</p>';
  signals.innerHTML=(d.signals||[]).slice(0,100).map(s=>`<article class="extension-signal"><strong>${escapeHtml(s.game_slug)}</strong>${s.idea?`<p><b>Extension :</b> ${escapeHtml(s.idea)}</p>`:''}${s.favorite?`<p><b>Mécanique appréciée :</b> ${escapeHtml(s.favorite)}</p>`:''}${s.unclear?`<p><b>À clarifier :</b> ${escapeHtml(s.unclear)}</p>`:''}</article>`).join('')||'<p>Aucun signal partagé.</p>';
}
function bindExtension(){
  const f=document.querySelector('[data-extension-form]');watchAdminDraft(f);f.addEventListener('submit',async e=>{e.preventDefault();if(busyForms.has(f))return;const o=Object.fromEntries(new FormData(f).entries());o.is_public=f.elements.is_public.checked;await saveForm(f,()=>call('save_extension',{extension:o}),loadExtensions,'Extension enregistrée.');})
}
function reportModeLabel(v){return v==='solo'?'Solo':v==='duo'?'Duo':v==='multiplayer'?'Multijoueur':(v||'—')}
function reportDate(v){try{return new Date(v).toLocaleString('fr-CA',{dateStyle:'medium',timeStyle:'short'})}catch{return v||'—'}}
const REPORT_PAGE_SIZE=25;
function reportPage(rows,mode,query,page){
  const term=String(query||'').trim().toLowerCase();
  const visible=rows.filter(r=>(!mode||r.play_mode===mode)&&(!term||String(r.party_code||'').toLowerCase().includes(term)));
  const pages=Math.max(1,Math.ceil(visible.length/REPORT_PAGE_SIZE));
  const index=Math.max(0,Math.min(page,pages-1));
  const start=index*REPORT_PAGE_SIZE;
  return {index,pages,start,total:visible.length,items:visible.slice(start,start+REPORT_PAGE_SIZE)};
}
async function loadGameReports(){
  const box=document.querySelector('[data-admin-report-list]'),filter=document.querySelector('[data-report-filter]');
  const search=document.querySelector('[data-report-search]'),prev=document.querySelector('[data-report-prev]'),next=document.querySelector('[data-report-next]'),info=document.querySelector('[data-report-page]');
  let page=0,d;
  try{d=await callReports('list_game_reports');if(!Array.isArray(d.reports))throw new Error('REPORTS_UNAVAILABLE');}
  catch(error){box.textContent='Rapports indisponibles. Rechargez la page pour réessayer.';box.setAttribute('aria-busy','false');if(info)info.textContent='Données indisponibles.';throw error;}
  const rows=d.reports,s=d.summary||{};
  const counts={
    '[data-report-total]':s.count||0,
    '[data-report-resistance]':s.resistance_wins||0,
    '[data-report-network]':s.network_wins||0,
    '[data-report-ties]':s.ties||0
  };
  Object.entries(counts).forEach(([sel,val])=>{const n=document.querySelector(sel);if(n)n.textContent=String(val)});
  const render=()=>{
    const result=reportPage(rows,filter?.value,search?.value,page);
    page=result.index;
    if(prev)prev.disabled=page===0;
    if(next)next.disabled=page>=result.pages-1;
    if(info)info.textContent=result.total?`${result.start+1}–${result.start+result.items.length} sur ${result.total} · Page ${page+1}/${result.pages}`:'Aucun rapport correspondant.';
    box.innerHTML=result.items.map(r=>{
      const f=r.fields||{},who=r.owner?.pseudo||r.owner?.display_name||r.owner?.email||'Compte joueur';
      return `<article class="admin-management-row" style="align-items:flex-start">
        <div style="min-width:0">
          <strong>${escapeHtml(r.party_code||'Partie')}</strong>
          <span>${escapeHtml(reportDate(r.submitted_at))} · ${escapeHtml(reportModeLabel(r.play_mode))} · ${escapeHtml(String(r.human_player_count??'—'))} joueur(s) humain(s) · ${escapeHtml(String(r.round_count??'—'))} rondes</span>
          <p style="margin:.7rem 0 .2rem"><b>Gagnant :</b> ${escapeHtml(f.winner_final||'—')} · <b>Résistance :</b> ${escapeHtml(String(f.total_resistance??'—'))} · <b>Réseau-Mère :</b> ${escapeHtml(String(f.total_network??'—'))}</p>
          <p style="margin:.2rem 0;color:var(--muted)"><b>Rondes :</b> R ${escapeHtml(String(f.rounds_resistance??'—'))} · RM ${escapeHtml(String(f.rounds_network??'—'))} · égalités ${escapeHtml(String(f.rounds_tied??'—'))} · départage ${escapeHtml(f.tiebreak_required||'—')}</p>
          <p style="margin:.2rem 0;color:var(--muted)"><b>Transmis par :</b> ${escapeHtml(who)}${r.owner?.email&&who!==r.owner.email?` · ${escapeHtml(r.owner.email)}`:''}</p>
        </div>
      </article>`;
    }).join('')||'<p>Aucun rapport de fin de partie transmis pour ce filtre.</p>';
  };
  const reset=()=>{page=0;render();};
  if(filter){filter.disabled=false;filter.onchange=reset;}
  if(search){search.disabled=false;search.oninput=reset;}
  if(prev)prev.onclick=()=>{page--;render();};
  if(next)next.onclick=()=>{page++;render();};
  render();
  box.setAttribute('aria-busy','false');
}

async function analytics(){
  const d=(await call('analytics')).analytics||{},box=document.querySelector('[data-admin-analytics]');
  box.innerHTML=Object.entries(d).map(([g,a])=>`<article class="admin-analytics-card"><h3>${escapeHtml(g)}</h3><dl><div><dt>Contributions</dt><dd>${a.count}</dd></div><div><dt>Joueurs moyens</dt><dd>${a.average_players??'—'}</dd></div><div><dt>Durée moyenne</dt><dd>${a.average_duration?`${a.average_duration} min`:'—'}</dd></div><div><dt>Note moyenne</dt><dd>${a.average_rating??'—'}</dd></div></dl></article>`).join('')||'<p>Aucune contribution.</p>';
}
(async()=>{try{await requireSinjiraAdmin();startAdminChangeChannel();tabs();bindProject();bindUpload();bindPlaytest();bindExtension();await dashboard();await loadProjects();await Promise.all([loadDocs(),loadRequests(),loadUsers(),loadPlaytests(),loadExtensions(),loadGameReports(),analytics()]);setStatus(status,'Administration SINJIRA chargée.','success')}catch(x){if(x?.message!=='AUTH_REQUIRED'&&x?.message!=='ADMIN_REQUIRED')setStatus(status,x.message||'Erreur de chargement de l’administration.','error')}})();
