/* Accueil public : la lecture et la navigation ne déclenchent pas
 * inutilement la personnalisation de session. Le lien Compte reste natif. */
(function(){
  'use strict';
  var root=document.documentElement;
  var selector='[data-sinjira-session-nav]';
  // Le lien existe dans le HTML natif avant ce script defer. Éviter les
  // écouteurs sur document pour les interactions sans rapport avec le compte.
  var accountLinks=document.querySelectorAll(selector);
  var loaded=false;
  var timer=null;
  var events=['pointerdown','focusin'];
  var pageActive=true;
  function canLoad(){
    return pageActive&&document.visibilityState!=='hidden'&&navigator.onLine!==false;
  }
  function cancelTimer(){
    if(timer!==null){window.clearTimeout(timer);timer=null;}
  }
  function syncOffline(){
    root.classList.toggle('offline',!navigator.onLine);
  }
  syncOffline();
  window.addEventListener('online',syncOffline);
  window.addEventListener('offline',syncOffline);
  function loadSession(){
    if(loaded)return;
    if(!canLoad()){cancelTimer();return;}
    loaded=true;
    cancelTimer();
    document.removeEventListener('visibilitychange',reconcile);
    window.removeEventListener('online',reconcile);
    window.removeEventListener('offline',reconcile);
    window.removeEventListener('pagehide',suspend);
    window.removeEventListener('pageshow',resume);
    Array.prototype.forEach.call(accountLinks,function(link){
      events.forEach(function(type){link.removeEventListener(type,onIntent,true);});
    });
    window.removeEventListener('load',arm);
    import('./v19-session.js?v=24.5.1').catch(function(){});
  }
  function isAccountTarget(target){
    return target instanceof Element && !!target.closest(selector);
  }
  function onIntent(event){
    if(isAccountTarget(event.target))loadSession();
  }
  function arm(){
    if(!loaded&&timer===null&&canLoad())timer=window.setTimeout(loadSession,60000);
  }
  function reconcile(){
    if(loaded)return;
    if(!canLoad()){cancelTimer();return;}
    if(document.readyState==='complete')arm();
  }
  function suspend(){pageActive=false;cancelTimer();}
  function resume(){pageActive=true;syncOffline();reconcile();}
  document.addEventListener('visibilitychange',reconcile);
  window.addEventListener('online',reconcile);
  window.addEventListener('offline',reconcile);
  window.addEventListener('pagehide',suspend);
  window.addEventListener('pageshow',resume);
  Array.prototype.forEach.call(accountLinks,function(link){
    events.forEach(function(type){
      link.addEventListener(type,onIntent,{capture:true,passive:true});
    });
  });
  if(isAccountTarget(document.activeElement))loadSession();
  if(!loaded){
    if(document.readyState==='complete')arm();
    else window.addEventListener('load',arm,{once:true});
  }
}());
