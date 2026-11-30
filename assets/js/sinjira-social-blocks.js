// L'ancien raccourci conserve la vérification communautaire avant de charger
// le même centre de gestion que la page Sécurité. Aucun accès direct aux profils.
import {requireCommunityUser,socialErrorStatus} from './sinjira-social-common.js?v=24.4.79';
(async()=>{
  try{
    await requireCommunityUser();
    await import('./sinjira-social-safety-center-v24-4-79.js?v=24.4.101');
  }catch(error){
    if(error?.message!=='RULES_REQUIRED'&&error?.message!=='Connexion requise'){
      socialErrorStatus(document.querySelector('[data-social-status]'),error,'La liste des blocages n’a pas pu être chargée.');
    }
  }
})();
