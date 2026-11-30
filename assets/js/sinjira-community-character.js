import {getSupabase,requireCommunityUser,escapeHtml,formatDate,socialStatus,socialErrorStatus} from './sinjira-social-common.js?v=24.4.79';
import {editOwnContent,deleteOwnContent,editedSuffix} from './sinjira-social-self-content.js?v=24.4.98';
import {openSocialReport} from './sinjira-social-safety-v24-4-79.js?v=24.4.101';

const UI_VERSION='24.4.101';
const feed=document.querySelector('[data-character-feed]');
const form=document.querySelector('[data-character-post-form]');
const status=document.querySelector('[data-social-status]');
const identity=document.querySelector('[data-character-identity]');
const lock=document.querySelector('[data-character-network-lock]');
let user,me;
let posting=false;
let reacting=false;
let editingContent=false;
let refreshRequired=false;
let composerReady=false;
let loadGeneration=0;

function portrait(profile={}){
  const path=String(profile.portrait_path||'').trim();
  return path.startsWith('/')?path:'/assets/media/sinjira-emblem.webp';
}

function fail(error,fallback='Action impossible dans le Réseau personnage.'){
  socialErrorStatus(status,error,fallback);
}

async function charMap(ids){
  if(!ids.length)return new Map();
  const {data,error}=await getSupabase()
    .from('character_social_profiles')
    .select('character_id,public_name,portrait_path,status')
    .in('character_id',[...new Set(ids)]);
  if(error)throw error;
  const rows=Array.isArray(data)?data:[];
  return new Map(rows.map(row=>[row.character_id,row]));
}

function syncPostingControls(){
  for(const target of [form,...feed.querySelectorAll('[data-comment-form]')]){
    const locked=posting||reacting||editingContent||refreshRequired||!composerReady;
    target.querySelector('[name="body"]').disabled=!composerReady;
    target.querySelector('[name="body"]').readOnly=locked;
    target.querySelector('[type="submit"]').disabled=locked;
  }
  for(const button of feed.querySelectorAll('[data-like],[data-edit],[data-delete],[data-edit-comment],[data-delete-comment]')){
    button.disabled=posting||reacting||editingContent||refreshRequired||!composerReady;
  }
  for(const button of feed.querySelectorAll('[data-report],[data-report-comment]')){
    button.disabled=posting||reacting||editingContent||!composerReady;
  }
}
function submissionFeedback(target,message,type='info'){
  const local=target?.querySelector('[data-post-feedback]');
  if(local){local.textContent=message;local.dataset.statusType=type;}
  socialStatus(status,message,type);
}
async function submitText(target,write){
  if(posting||refreshRequired||!composerReady)return;
  if(reacting||editingContent||target.isConnected===false)return;
  const input=target.querySelector('[name="body"]');
  const body=String(input.value||'').trim();
  if(!body)return;
  if(navigator.onLine===false){
    submissionFeedback(target,'Envoi non lancé : connexion Internet indisponible. Votre texte reste dans cet onglet.','info');return;
  }
  const postId=target.closest('[data-post]')?.dataset.post;
  posting=true;syncPostingControls();
  target.setAttribute('aria-busy','true');
  submissionFeedback(target,'Envoi en cours…');
  let confirmed=false;
  try{
    const result=await write(body);
    const error=result?.error;
    // Seuls les refus explicites de validation/autorisation autorisent
    // une nouvelle tentative sans vérification préalable du fil.
    if(error&&['42501','23514','22023','23502'].includes(error.code)){
      fail(error,'Impossible de publier. Votre texte est conservé.');
      submissionFeedback(target,status?.textContent||'Envoi refusé. Votre texte est conservé.','error');
      return;
    }
    if(error!==null)throw Error('PUBLICATION_UNCONFIRMED');
    confirmed=true;
    // Si le fil a été reconstruit pendant la requête, effacer également
    // la copie du brouillon correspondant, jamais les autres commentaires.
    target.reset();
    if(postId){
      for(const card of feed.querySelectorAll('[data-post]')){
        if(card.dataset.post===postId)card.querySelector('[data-comment-form]')?.reset();
      }
    }
    await load();
    submissionFeedback(target,'Publication enregistrée.','success');
  }catch(error){
    refreshRequired=true;
    submissionFeedback(target,confirmed?'Publication enregistrée, mais le fil ne peut pas être actualisé. Rechargez la page.':'Envoi non confirmé. Votre texte est conservé; vérifiez le fil avant de réessayer après actualisation.','error');
  }finally{
    posting=false;target.setAttribute('aria-busy','false');syncPostingControls();
  }
}
async function toggleReaction(button,id,read,write){
  if(posting||reacting||editingContent||refreshRequired||!composerReady||!button?.isConnected)return;
  if(navigator.onLine===false){
    socialStatus(status,'Réaction non modifiée : connexion Internet indisponible.','info');return;
  }
  const displayed=button.getAttribute('aria-pressed');
  if(displayed!=='true'&&displayed!=='false')return;
  const restoreFocus=document.activeElement===button;
  reacting=true;syncPostingControls();
  button.setAttribute('aria-busy','true');
  socialStatus(status,'Vérification de votre réaction…','info');
  let attempted=false,confirmed=false;
  try{
    const result=await read();
    if(result?.error!==null||(result.data!==null&&result.data?.post_id!==id)){
      throw Error('REACTION_READ_UNCONFIRMED');
    }
    const liked=result.data!==null;
    // Un état modifié ailleurs ne doit pas inverser l'intention affichée.
    if(liked!==(displayed==='true')||!button.isConnected){
      await load();
      socialStatus(status,'Réaction actualisée. Vérifiez son état avant de réessayer.','info');return;
    }
    if(navigator.onLine===false){
      socialStatus(status,'Réaction non modifiée : connexion Internet indisponible.','info');return;
    }
    attempted=true;
    const mutation=await write(liked);
    if(mutation?.error!==null)throw Error('REACTION_UNCONFIRMED');
    confirmed=true;
    await load();
    socialStatus(status,liked?'Réaction retirée.':'Réaction enregistrée.','success');
  }catch{
    // Une lecture échouée ne transmet aucune mutation. Une écriture
    // ambiguë ou une relecture échouée exige une vérification préalable.
    if(attempted)refreshRequired=true;
    socialStatus(status,confirmed?'Réaction enregistrée, mais actualisation impossible. Rechargez la page.':
      attempted?'Réaction non confirmée. Rechargez la page pour vérifier son état avant de réessayer.':
      'Impossible de vérifier votre réaction. Aucune modification lancée.','error');
  }finally{
    reacting=false;button.removeAttribute('aria-busy');syncPostingControls();
    if(restoreFocus&&(!document.activeElement||document.activeElement===document.body||document.activeElement===document.documentElement||document.activeElement===button)){
      const card=[...feed.querySelectorAll('[data-post]')].find(node=>node.dataset.post===id);
      const next=card?.querySelector('[data-like]');
      if(next?.isConnected&&!next.disabled)next.focus({preventScroll:true});
    }
  }
}
async function runContentAction(button,action,perform){
  if(posting||reacting||editingContent||refreshRequired||!composerReady||!button?.isConnected)return;
  const postId=button.closest('[data-post]')?.dataset.post;
  const commentId=button.closest('[data-comment]')?.dataset.comment;
  const selector=commentId?(action==='edit'?'[data-edit-comment]':'[data-delete-comment]'):
    (action==='edit'?'[data-edit]':'[data-delete]');
  editingContent=true;syncPostingControls();
  let confirmed=false;
  try{
    confirmed=await perform(()=>button.isConnected);
    if(!confirmed)return;
    await load();
    socialStatus(status,action==='edit'?'Modification enregistrée.':'Suppression confirmée.','success');
  }catch(error){
    if(error?.message==='CONTENT_DIALOG_UNAVAILABLE'){
      socialStatus(status,'Fenêtre de confirmation indisponible dans ce navigateur. Aucune modification lancée.','error');
    }else{
      refreshRequired=true;
      socialStatus(status,confirmed?'Opération confirmée, mais actualisation impossible. Rechargez la page.':
        'Opération non confirmée. Vérifiez le fil après actualisation avant toute nouvelle tentative.','error');
    }
  }finally{
    editingContent=false;syncPostingControls();
    if(!document.activeElement||document.activeElement===document.body||document.activeElement===document.documentElement||document.activeElement===button){
      const card=[...feed.querySelectorAll('[data-post]')].find(node=>node.dataset.post===postId);
      const scope=commentId?[...(card?.querySelectorAll('[data-comment]')||[])].find(node=>node.dataset.comment===commentId):card;
      const next=scope?.querySelector(selector);
      const fallback=card?.querySelector('[data-comment-form] input')||form.querySelector('[name="body"]');
      const target=next?.isConnected&&!next.disabled?next:fallback;
      if(target?.isConnected&&!target.disabled)target.focus({preventScroll:true});
    }
  }
}
async function load(){
  const generation=++loadGeneration;
  const s=getSupabase();
  const {data:postData,error}=await s.from('social_character_posts').select('*').order('created_at',{ascending:false}).limit(60);
  if(error!==null||!Array.isArray(postData))throw error||Error('FEED_READ_UNCONFIRMED');
  const posts=postData;
  const postIds=posts.map(row=>row.id);
  const charIds=posts.map(row=>row.character_id);
  const [commentsResult,likesResult]=await Promise.all([
    postIds.length?s.from('social_character_comments').select('*').in('post_id',postIds).order('created_at'):Promise.resolve({data:[],error:null}),
    postIds.length?s.from('social_character_likes').select('*').in('post_id',postIds):Promise.resolve({data:[],error:null})
  ]);
  if(commentsResult.error!==null||!Array.isArray(commentsResult.data))throw commentsResult.error||Error('COMMENTS_READ_UNCONFIRMED');
  if(likesResult.error!==null||!Array.isArray(likesResult.data))throw likesResult.error||Error('REACTIONS_READ_UNCONFIRMED');
  const comments=commentsResult.data;
  const likes=likesResult.data;
  charIds.push(...comments.map(row=>row.character_id));
  const cmap=await charMap(charIds);

  if(generation!==loadGeneration)return;
  const drafts=new Map([...feed.querySelectorAll('[data-post]')].map(card=>[card.dataset.post,card.querySelector('[data-comment-form] input')?.value||'']));
  const focused=document.activeElement;
  const focusedInput=focused?.matches('[data-comment-form] input')&&feed.contains(focused)?focused:null;
  const focusedId=focusedInput?.closest('[data-post]')?.dataset.post;
  const selection=focusedInput?[focusedInput.selectionStart,focusedInput.selectionEnd,focusedInput.selectionDirection]:null;
  feed.innerHTML=posts.map(post=>{
    const profile=cmap.get(post.character_id)||{};
    const postComments=comments.filter(row=>row.post_id===post.id);
    const postLikes=likes.filter(row=>row.post_id===post.id);
    const liked=postLikes.some(row=>row.user_id===user.id);
    const ownPost=post.user_id===user.id;
    const postControls=ownPost
      ?'<span><button class="btn btn-secondary btn-small" data-edit>Modifier</button> <button class="btn btn-secondary btn-small" data-delete>Supprimer</button></span>'
      :'<button class="btn btn-secondary btn-small" data-report>Signaler</button>';
    const commentHtml=postComments.slice(-4).map(comment=>{
      const cp=cmap.get(comment.character_id)||{};
      const ownComment=comment.user_id===user.id;
      const controls=ownComment
        ?'<span><button class="link-button" data-edit-comment>Modifier</button> <button class="link-button" data-delete-comment>Supprimer</button></span>'
        :'<button class="link-button" data-report-comment>Signaler</button>';
      return `<div class="v20-comment" data-comment="${escapeHtml(comment.id)}"><strong>${escapeHtml(cp.public_name||'Personnage')}</strong><p>${escapeHtml(comment.body)}</p><small>${escapeHtml(formatDate(comment.created_at)+editedSuffix(comment))}</small>${controls}</div>`;
    }).join('');
    return `<article class="v20-social-card" data-post="${escapeHtml(post.id)}">
      <div class="v20-social-meta"><div class="v20-social-identity"><img class="v20-social-avatar character" src="${escapeHtml(portrait(profile))}" alt=""><div><span class="v20-social-name">${escapeHtml(profile.public_name||'Personnage SINJIRA')}</span><time class="v20-social-time">${escapeHtml(formatDate(post.created_at)+editedSuffix(post))} · rôle-play</time></div></div>${postControls}</div>
      <p class="v20-social-body">${escapeHtml(post.body)}</p>
      <div class="v20-social-actions"><button class="btn btn-secondary btn-small" type="button" data-like aria-label="Réaction à la publication" aria-pressed="${liked}">${liked?'♥':'♡'} ${postLikes.length}</button><span>${postComments.length} commentaire(s)</span></div>
      <div class="v20-comments">${commentHtml}</div>
      <form class="v20-comment-form" data-comment-form method="post"><input name="body" aria-label="Répondre en personnage" maxlength="1000" placeholder="Répondre en personnage…" required><button class="btn btn-secondary btn-small" type="submit">Envoyer</button><p data-post-feedback role="status" aria-live="polite" aria-atomic="true"></p></form>
    </article>`;
  }).join('')||'<article class="v20-social-card"><h2>Le Réseau des personnages est prêt</h2><p>Les personnages approuvés peuvent commencer à interagir ici.</p></article>';
  for(const card of feed.querySelectorAll('[data-post]')){
    const input=card.querySelector('[data-comment-form] input');
    if(input&&drafts.has(card.dataset.post))input.value=drafts.get(card.dataset.post);
  }
  bind(posts,comments);
  syncPostingControls();
  if(focusedInput&&!focusedInput.isConnected&&(!document.activeElement||document.activeElement===document.body||document.activeElement===document.documentElement)){
    const card=[...feed.querySelectorAll('[data-post]')].find(node=>node.dataset.post===focusedId);
    const next=card?.querySelector('[data-comment-form] input');
    if(next&&!next.disabled){
      next.focus({preventScroll:true});
      if(selection?.[0]!==null&&selection?.[1]!==null)next.setSelectionRange(...selection);
    }
  }
}

async function reportTarget({button,targetType,targetId,label}){
  if(posting||reacting||editingContent||!composerReady||!button?.isConnected)return;
  editingContent=true;syncPostingControls();
  try{
    const result=await openSocialReport({
      network:'character',targetType,targetId,label,statusNode:status,
      canProceed:()=>button.isConnected,
      onDone:async({blocked})=>{if(blocked)await load();}
    });
    if(result?.uncertain)refreshRequired=true;
  }finally{
    editingContent=false;syncPostingControls();
    if(!document.activeElement||document.activeElement===document.body||document.activeElement===document.documentElement||document.activeElement===button){
      const next=button.isConnected&&!button.disabled?button:form.querySelector('[name="body"]');
      if(next?.isConnected&&!next.disabled)next.focus({preventScroll:true});
    }
  }
}

function bind(posts,comments){
  feed.querySelectorAll('[data-post]').forEach(card=>{
    const id=card.dataset.post;
    const post=posts.find(row=>row.id===id);

    card.querySelector('[data-edit]')?.addEventListener('click',event=>{
      if(!post)return;
      return runContentAction(event.currentTarget,'edit',canProceed=>editOwnContent({table:'social_character_posts',id,current:post.body,max:3000,label:'cette publication de votre personnage',canProceed}));
    });

    card.querySelector('[data-delete]')?.addEventListener('click',event=>{
      if(!post)return;
      return runContentAction(event.currentTarget,'delete',canProceed=>deleteOwnContent({table:'social_character_posts',id,current:post.body,label:'cette publication de votre personnage',canProceed}));
    });

    card.querySelector('[data-report]')?.addEventListener('click',event=>{
      if(post)reportTarget({button:event.currentTarget,targetType:'post',targetId:id,label:'cette publication en personnage'});
    });

    card.querySelector('[data-like]')?.addEventListener('click',event=>{
      const s=getSupabase();
      return toggleReaction(event.currentTarget,id,
        ()=>s.from('social_character_likes').select('post_id').eq('post_id',id).eq('user_id',user.id).maybeSingle(),
        liked=>liked
          ?s.from('social_character_likes').delete().eq('post_id',id).eq('user_id',user.id)
          :s.from('social_character_likes').insert({post_id:id,user_id:user.id,character_id:me.character_id}));
    });

    card.querySelectorAll('[data-comment]').forEach(commentCard=>{
      const comment=comments.find(row=>row.id===commentCard.dataset.comment);
      commentCard.querySelector('[data-edit-comment]')?.addEventListener('click',event=>{
        if(!comment)return;
        return runContentAction(event.currentTarget,'edit',canProceed=>editOwnContent({table:'social_character_comments',id:comment.id,current:comment.body,max:1000,label:'ce commentaire de votre personnage',canProceed}));
      });
      commentCard.querySelector('[data-delete-comment]')?.addEventListener('click',event=>{
        if(!comment)return;
        return runContentAction(event.currentTarget,'delete',canProceed=>deleteOwnContent({table:'social_character_comments',id:comment.id,current:comment.body,label:'ce commentaire de votre personnage',canProceed}));
      });
      commentCard.querySelector('[data-report-comment]')?.addEventListener('click',event=>{
        if(comment)reportTarget({button:event.currentTarget,targetType:'comment',targetId:comment.id,label:'ce commentaire en personnage'});
      });
    });

    card.querySelector('[data-comment-form]')?.addEventListener('submit',async event=>{
      event.preventDefault();
      await submitText(event.currentTarget,body=>getSupabase().from('social_character_comments').insert({post_id:id,user_id:user.id,character_id:me.character_id,body}));
    });
  });
}

async function getMyCharacter(){
  const {data,error}=await getSupabase().from('character_social_profiles').select('character_id,user_id,public_name,public_description,portrait_path,status').eq('user_id',user.id).maybeSingle();
  if(error)throw error;
  return data||null;
}

async function isCurrentUserOwner(){
  const {data,error}=await getSupabase().rpc('is_sinjira_owner',{p_user_id:user.id});
  if(error)throw error;
  return data===true;
}

async function tryOwnerRepair(){
  const {data,error}=await getSupabase().rpc('ensure_sinjira_owner_character');
  if(error)throw error;
  if(!data?.ok)throw new Error(data?.code||'OWNER_CHARACTER_REPAIR_FAILED');
  return data;
}

function showLocked(owner){
  form.hidden=true;
  lock.hidden=false;
  identity.innerHTML=owner
    ?'<strong>Mode personnage — synchronisation indisponible</strong><p>AbyssTime est reconnu par votre compte, mais le profil social n’a pas pu être confirmé.</p>'
    :'<strong>Mode personnage — verrouillé</strong><p>Votre personnage doit être approuvé et visible avant d’utiliser ce réseau.</p>';
  lock.innerHTML=owner
    ?'<div class="v20-character-lock"><h2>Synchronisation AbyssTime interrompue</h2><p>La réparation automatique V24.4.20 couvre la fiche personnage, le profil social et le Monde parallèle. Rechargez la page; si le problème persiste, l’état serveur sera signalé par les contrôles de production.</p><a class="btn btn-primary" href="mon-personnage.html">Voir Mon personnage</a></div>'
    :'<div class="v20-character-lock"><h2>Réseau personnage verrouillé</h2><p>Vous devez d’abord avoir votre unique personnage SINJIRA approuvé et visible dans votre compte.</p><a class="btn btn-primary" href="mon-personnage.html">Voir Mon personnage</a></div>';
}

(async()=>{
  try{
    user=await requireCommunityUser();
    const owner=await isCurrentUserOwner();
    me=await getMyCharacter();
    let repair=null;
    if(!me&&owner){repair=await tryOwnerRepair();me=await getMyCharacter();}
    if(!me){showLocked(owner);return;}

    identity.innerHTML=`<strong>Mode personnage — ${escapeHtml(me.public_name)}</strong><p>Ici vous écrivez uniquement en tant que votre personnage SINJIRA. Cet espace est du rôle-play et ne modifie jamais le canon officiel.${repair?.repair_version?` Synchronisation ${escapeHtml(repair.repair_version)} confirmée.`:''}</p>`;
    lock.hidden=true;

    form.addEventListener('submit',async event=>{
      event.preventDefault();
      await submitText(form,body=>getSupabase().from('social_character_posts').insert({user_id:user.id,character_id:me.character_id,body}));
    });

    await load();
    composerReady=true;syncPostingControls();
    form.hidden=false;
    socialStatus(status,`Réseau personnage prêt · interface ${UI_VERSION}.`,'success');
  }catch(error){
    if(error?.message!=='RULES_REQUIRED'&&error?.message!=='Connexion requise'){
      fail(error,'Le Réseau personnage n’a pas pu terminer sa vérification. Rechargez la page pour réessayer.');
      if(identity)identity.innerHTML='<strong>Mode personnage — indisponible</strong><p>Le service personnage n’a pas pu terminer la vérification.</p>';
    }
  }
})();
