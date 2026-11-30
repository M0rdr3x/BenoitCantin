import {getSupabase} from './sinjira-social-common.js?v=24.4.42';

const EDITABLE_TABLES=new Set([
  'social_real_posts',
  'social_real_comments',
  'social_character_posts',
  'social_character_comments'
]);

function allowedTable(table){
  if(!EDITABLE_TABLES.has(table))throw new Error('SOCIAL_CONTENT_TABLE_NOT_ALLOWED');
  return table;
}

export function editedSuffix(row={}){
  const created=Date.parse(row.created_at||'');
  const updated=Date.parse(row.updated_at||'');
  return Number.isFinite(created)&&Number.isFinite(updated)&&updated-created>1000?' · modifié':'';
}

// Une mutation sans ligne retournée n'est pas une confirmation.
function requireChangedRow(result,id){
  if(result?.error!==null||!Array.isArray(result.data)||result.data.length!==1||result.data[0]?.id!==id){
    throw Error('CONTENT_CHANGE_UNCONFIRMED');
  }
}

function requestContentAction({mode,current,max,label,canProceed,write}){
  const dialog=document.createElement('dialog');
  if(typeof dialog.showModal!=='function')return Promise.reject(Error('CONTENT_DIALOG_UNAVAILABLE'));
  dialog.className='social-report-dialog';
  dialog.dataset.selfContentDialog='';
  dialog.setAttribute('aria-labelledby','social-self-content-title');
  dialog.setAttribute('aria-describedby','social-self-content-help');
  dialog.innerHTML='<form class="social-report-card" method="dialog"><h2 id="social-self-content-title"></h2><p id="social-self-content-help"></p><label data-edit-field>Texte<textarea name="body" rows="6"></textarea></label><p data-content-feedback role="status" aria-live="polite" aria-atomic="true"></p><button class="btn btn-primary" type="submit"></button><button class="btn btn-secondary" type="button" data-content-cancel autofocus>Annuler</button></form>';
  const form=dialog.querySelector('form'),input=form.elements.body;
  const submit=form.querySelector('[type="submit"]'),cancel=form.querySelector('[data-content-cancel]');
  const feedback=form.querySelector('[data-content-feedback]');
  const editing=mode==='edit';
  dialog.querySelector('h2').textContent=editing?'Modifier '+label:'Supprimer '+label+' ?';
  dialog.querySelector('#social-self-content-help').textContent=editing
    ?'Modifiez le texte, puis confirmez. Maximum '+max+' caractères.'
    :'Cette action est définitive. Annuler ne transmet aucune demande.';
  input.value=editing?String(current||''):'';
  input.maxLength=editing?max:1;
  input.required=editing;input.disabled=!editing;
  form.querySelector('[data-edit-field]').hidden=!editing;
  // Le style de label existant utilise display:grid; ne pas révéler un champ de suppression.
  if(!editing)form.querySelector('[data-edit-field]').remove();
  submit.textContent=editing?'Enregistrer la modification':'Confirmer la suppression';
  let busy=false,confirmed=false,uncertain=false;
  return new Promise((resolve,reject)=>{
    cancel.addEventListener('click',()=>{if(!busy)dialog.close();});
    dialog.addEventListener('cancel',event=>{if(busy)event.preventDefault();});
    dialog.addEventListener('close',()=>{
      input.value='';dialog.remove();
      if(uncertain)reject(Error('CONTENT_CHANGE_UNCONFIRMED'));
      else resolve(confirmed);
    },{once:true});
    form.addEventListener('submit',async event=>{
      event.preventDefault();
      if(busy||confirmed||uncertain||submit.disabled)return;
      const body=editing?input.value.trim():'';
      if(editing&&(!body||body.length>max)){
        feedback.textContent='Vérifiez le texte avant de continuer.';input.focus();return;
      }
      if(!canProceed()){
        feedback.textContent='Ce contenu a changé ou n’est plus disponible. Annulez et vérifiez le fil avant de poursuivre.';
        submit.disabled=true;cancel.focus();return;
      }
      if(navigator.onLine===false){
        feedback.textContent='Connexion Internet indisponible. Votre texte est conservé. Réessayez après reconnexion.';return;
      }
      if(editing&&body===String(current||'').trim()){dialog.close();return;}
      busy=true;submit.disabled=true;cancel.disabled=true;input.readOnly=true;
      form.setAttribute('aria-busy','true');
      feedback.textContent='Opération en cours…';
      try{
        await write(body);
        confirmed=true;
      }catch{
        uncertain=true;
        feedback.textContent=editing
          ?'Modification non confirmée. Copiez votre texte avant de fermer, puis rechargez la page pour vérifier le résultat.'
          :'Suppression non confirmée. Fermez cette fenêtre et rechargez la page pour vérifier le résultat.';
      }finally{
        busy=false;cancel.disabled=false;form.setAttribute('aria-busy','false');
      }
      if(confirmed)dialog.close();
      else{cancel.textContent='Fermer';cancel.focus();}
    });
    document.body.appendChild(dialog);
    try{dialog.showModal();(editing?input:cancel).focus();}
    catch{dialog.remove();reject(Error('CONTENT_DIALOG_UNAVAILABLE'));}
  });
}

export async function editOwnContent({table,id,current,max,label='ce contenu',canProceed=()=>true}){
  allowedTable(table);
  return requestContentAction({mode:'edit',current,max,label,canProceed,write:async body=>{
    const result=await getSupabase().from(table).update({body}).eq('id',id).eq('body',current).select('id');
    requireChangedRow(result,id);
  }});
}

export async function deleteOwnContent({table,id,current,label='ce contenu',canProceed=()=>true}){
  allowedTable(table);
  return requestContentAction({mode:'delete',current,max:1,label,canProceed,write:async()=>{
    const result=await getSupabase().from(table).delete().eq('id',id).eq('body',current).select('id');
    requireChangedRow(result,id);
  }});
}
