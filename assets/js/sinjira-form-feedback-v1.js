/* Aide locale à la validation native. Aucun accès aux valeurs saisies. */
(function(){
  'use strict';
  function initialize(){
    var form=document.querySelector('form[data-login-form],form[data-signup-form],form[data-forgot-form],form[data-reset-form]');
    if(!form||form.hasAttribute('data-sinjira-feedback-ready'))return;
    form.setAttribute('data-sinjira-feedback-ready','');
    var active=new Map(),sequence=0;
    // Regrouper les annonces des champs invalides sans déplacer le focus natif.
    var summary=document.createElement('p');
    summary.className='sinjira-form-processing sinjira-validation-summary';
    summary.setAttribute('role','status');
    summary.setAttribute('aria-atomic','true');
    // Le résumé ne doit pas déplacer les champs au-dessus d’un clic en cours.
    var summaryQueued=false;
    function queueSummary(){
      if(summaryQueued)return;
      summaryQueued=true;
      Promise.resolve().then(function(){
        summaryQueued=false;
        var count=active.size;
        var text=count===0?'':count===1
          ?'Un champ doit être corrigé. Consultez le message associé.'
          :count+' champs doivent être corrigés. Consultez les messages associés.';
        if(summary.textContent!==text)summary.textContent=text;
      });
    }
    // Une région distincte de la zone aria-busy annonce réellement l'attente.
    // Le module Auth reste seul responsable du verrouillage et des résultats.
    var processing=document.createElement('p');
    processing.className='sinjira-form-processing';
    processing.setAttribute('role','status');
    processing.setAttribute('aria-atomic','true');
    form.insertAdjacentElement('afterend',processing);
    processing.insertAdjacentElement('afterend',summary);
    var result=document.querySelector('[data-account-status]');
    var pending=false,slow=false,slowTimer=null;
    function busy(){return form.getAttribute('aria-busy')==='true';}
    function finishProcessing(){
      pending=false;slow=false;
      if(slowTimer!==null){window.clearTimeout(slowTimer);slowTimer=null;}
      processing.textContent='';
    }
    function syncProcessing(){
      if(!busy()){finishProcessing();return;}
      if(!pending)return;
      // L'état réseau est indicatif : aucune relance, aucun déverrouillage.
      var text=navigator.onLine===false
        ?'Votre appareil semble hors ligne. Attendez le résultat avant de réessayer.'
        :slow
          ?'Le traitement prend plus de temps que prévu. Attendez le résultat avant de réessayer.'
          :'Traitement en cours… Veuillez patienter.';
      if(processing.textContent!==text)processing.textContent=text;
      if(!slow&&slowTimer===null){
        slowTimer=window.setTimeout(function(){
          slowTimer=null;slow=true;syncProcessing();
        },10000);
      }
    }
    window.addEventListener('online',syncProcessing);
    window.addEventListener('offline',syncProcessing);
    window.addEventListener('pagehide',finishProcessing);
    form.addEventListener('submit',function(event){
      if(busy()){
        event.preventDefault();
        event.stopImmediatePropagation();
        return;
      }
      // Laisser les gestionnaires Auth effectuer leurs validations normales.
      pending=true;slow=false;
      window.setTimeout(syncProcessing,0);
    },true);
    if(typeof MutationObserver!=='undefined'){
      new MutationObserver(syncProcessing).observe(form,{attributes:true,attributeFilter:['aria-busy']});
      if(result)new MutationObserver(function(){
        // Un résultat peut laisser le formulaire verrouillé (récupération
        // terminée ou vérification refusée) sans requête encore en cours.
        if(!result.hidden&&result.textContent.trim())finishProcessing();
      }).observe(result,{attributes:true,attributeFilter:['hidden','data-status-type'],childList:true,subtree:true,characterData:true});
    }
    function message(field){
      var v=field.validity;
      if(v.valueMissing)return 'Ce champ est obligatoire.';
      if(v.typeMismatch)return field.type==='email'?'Entrez une adresse courriel valide.':'Vérifiez le format demandé.';
      if(v.tooShort)return 'La saisie est trop courte. Vérifiez la longueur minimale.';
      if(v.tooLong)return 'La saisie est trop longue.';
      if(v.rangeUnderflow||v.rangeOverflow||v.stepMismatch)return 'Vérifiez les limites indiquées pour ce champ.';
      if(v.patternMismatch||v.badInput)return 'Vérifiez le format demandé.';
      return 'Vérifiez ce champ avant de continuer.';
    }
    function eligible(field){
      return field&&field.matches&&field.matches('input,select,textarea')&&field.willValidate;
    }
    function clear(field){
      var entry=active.get(field);
      if(!entry)return;
      var ids=(field.getAttribute('aria-describedby')||'').split(/\s+/).filter(function(id){return id&&id!==entry.note.id;});
      if(ids.length)field.setAttribute('aria-describedby',ids.join(' '));
      else field.removeAttribute('aria-describedby');
      if(entry.previousInvalid===null)field.removeAttribute('aria-invalid');
      else field.setAttribute('aria-invalid',entry.previousInvalid);
      field.removeAttribute('data-sinjira-invalid');
      entry.note.remove();
      active.delete(field);
      queueSummary();
    }
    function show(field){
      if(!eligible(field))return;
      var entry=active.get(field);
      if(!entry){
        var note=document.createElement('span'),id;
        do{id='sinjira-validation-'+(++sequence);}while(document.getElementById(id));
        note.id=id;note.className='sinjira-field-error';
        entry={note:note,previousInvalid:field.getAttribute('aria-invalid')};
        active.set(field,entry);
        // Un message placé dans un label englobant modifierait le nom
        // accessible d'une case à cocher et la disposition de son libellé.
        var wrappingLabel=field.closest('label');
        (wrappingLabel||field).insertAdjacentElement('afterend',note);
        var described=field.getAttribute('aria-describedby')||'';
        field.setAttribute('aria-describedby',(described+' '+id).trim());
      }
      var text=message(field);
      if(entry.note.textContent!==text)entry.note.textContent=text;
      field.setAttribute('aria-invalid','true');
      field.setAttribute('data-sinjira-invalid','');
      queueSummary();
    }
    function refresh(event){
      var field=event.target;
      if(!active.has(field))return;
      if(!eligible(field)||field.validity.valid)clear(field);
      else show(field);
    }
    form.addEventListener('invalid',function(event){show(event.target);},true);
    form.addEventListener('input',refresh);
    form.addEventListener('change',refresh);
    form.addEventListener('reset',function(event){
      // Respecter une réinitialisation annulée par un autre gestionnaire.
      Promise.resolve().then(function(){if(!event.defaultPrevented)active.forEach(function(_,field){clear(field);});});
    });
    if(typeof MutationObserver!=='undefined'){
      new MutationObserver(function(){
        active.forEach(function(_,field){
          if(!form.contains(field)||!eligible(field)||field.validity.valid)clear(field);
          else show(field);
        });
      }).observe(form,{subtree:true,childList:true,attributes:true,
        attributeFilter:['disabled','required','type','pattern','min','max','step','minlength','maxlength','readonly','multiple']});
    }
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',initialize,{once:true});
  else initialize();
}());
