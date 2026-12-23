/* SINJIRA : sous-navigation d'authentification progressive et accessible.
 * Aucun contact avec Auth, Supabase, cookie, stockage ou données saisies.
 * Sans JavaScript, les liens restent défilables au doigt et au clavier.
 */
(function () {
  'use strict';
  function initialize() {
    var nav = document.querySelector(
      'body.account-page[data-sinjira-form-ux="v1"] .universe-subnav'
    );
    if (!nav || nav.hasAttribute('data-sinjira-auth-nav-ready')) return;
    var scroll = nav.querySelector('.container');
    if (!scroll || scroll.querySelectorAll('a').length < 2) return;
    if (!scroll.id) scroll.id = 'sinjira-auth-links';
    var back = document.createElement('button');
    var forward = document.createElement('button');
    function setup(button, preceding) {
      button.type = 'button';
      button.className = 'sinjira-auth-nav-arrow';
      button.textContent = preceding ? '‹' : '›';
      button.setAttribute('aria-label', preceding ?
        'Liens précédents de connexion' : 'Liens suivants de connexion');
      button.setAttribute('aria-controls', scroll.id);
      button.hidden = true;
    }
    setup(back, true);
    setup(forward, false);
    nav.insertBefore(back, scroll);
    nav.appendChild(forward);
    nav.setAttribute('data-sinjira-auth-nav-ready', '');
    function focusSafely(element) {
      if(!element)return;
      try{element.focus({preventScroll:true});}catch(_){element.focus();}
    }
    function refresh() {
      var focused=document.activeElement;
      // Calculer le besoin de flèches sans dépendre de leur affichage :
      // la grille réduisait elle-même la zone défilante sur WebKit.
      var links = scroll.querySelectorAll('a');
      var styles = window.getComputedStyle(scroll);
      var gap = parseFloat(styles.columnGap) || 0;
      var total = Math.max(0, links.length - 1) * gap;
      Array.prototype.forEach.call(links, function (link) {
        total += link.getBoundingClientRect().width;
      });
      // La largeur native .container est calc(100% - 40px).
      var available = Math.max(0, nav.clientWidth - 40);
      var active = window.matchMedia('(max-width: 680px)').matches &&
        total > available + 2;
      // Calculer les bornes APRES l'application de la grille.
      // Déplacer le focus avant de masquer ou désactiver son bouton.
      nav.classList.toggle('is-scrollable', active);
      var max=Math.max(0,scroll.scrollWidth-scroll.clientWidth);
      if(active&&max<=2){
        active=false;nav.classList.remove('is-scrollable');
        max=Math.max(0,scroll.scrollWidth-scroll.clientWidth);
      }
      var atStart=scroll.scrollLeft<=2;
      var atEnd=scroll.scrollLeft>=max-2;
      if(focused===back&&(!active||atStart)){
        if(active&&!atEnd){forward.hidden=false;forward.disabled=false;focusSafely(forward);}
        else focusSafely(scroll.querySelector('a[aria-current="page"]')||scroll.querySelector('a'));
      }else if(focused===forward&&(!active||atEnd)){
        if(active&&!atStart){back.hidden=false;back.disabled=false;focusSafely(back);}
        else focusSafely(scroll.querySelector('a[aria-current="page"]')||scroll.querySelector('a'));
      }
      back.hidden = !active;
      forward.hidden = !active;
      back.disabled = !active || atStart;
      forward.disabled = !active || atEnd;
    }
    function revealLink(link) {
      if (!window.matchMedia('(max-width: 680px)').matches || !link) return;
      var box = scroll.getBoundingClientRect();
      var tab = link.getBoundingClientRect();
      if (tab.left >= box.left + 2 && tab.right <= box.right - 2) return;
      var max = Math.max(0, scroll.scrollWidth - scroll.clientWidth);
      var center = tab.left - box.left + scroll.scrollLeft -
        Math.max(0,(scroll.clientWidth - tab.width) / 2);
      scroll.scrollLeft = Math.max(0, Math.min(max, center));
    }
    function revealActive(){
      var focused=document.activeElement;
      revealLink(scroll.contains(focused)&&focused.matches('a')?focused:scroll.querySelector('a[aria-current="page"]'));
    }
    scroll.addEventListener('focusin',function(event){
      var link=event.target.closest('a');
      if(link)revealLink(link);
    });
    function slide(direction) {
      var max = Math.max(0, scroll.scrollWidth - scroll.clientWidth);
      var delta = Math.max(110, Math.round(scroll.clientWidth * .75));
      var target = Math.max(0, Math.min(max, scroll.scrollLeft + delta * direction));
      var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      if(reduce)scroll.scrollLeft=target;
      else scroll.scrollTo({left:target,behavior:'smooth'});
      refresh();window.requestAnimationFrame(refresh);
    }
    back.addEventListener('click', function () { slide(-1); });
    forward.addEventListener('click', function () { slide(1); });
    scroll.addEventListener('scroll', refresh, {passive: true});
    function onLayoutChange() {
      refresh();
      window.requestAnimationFrame(function () {
        refresh();
        revealActive();
        refresh();
        // Safari peut disposer les flex items au frame suivant.
        window.requestAnimationFrame(refresh);
      });
    }
    window.addEventListener('resize', onLayoutChange);
    // La restauration depuis le cache de navigation peut modifier la position
    // du ruban sans déclencher resize. Conserver un lien focalisé lisible.
    window.addEventListener('pageshow', function (event) {
      if (event.persisted) onLayoutChange();
    });
    if (typeof ResizeObserver !== 'undefined') {
      // Un changement de taille des caractères peut élargir les liens sans
      // modifier la largeur du conteneur. Observer aussi les liens eux-mêmes.
      var observer = new ResizeObserver(refresh);
      observer.observe(scroll);
      scroll.querySelectorAll('a').forEach(function (link) {
        observer.observe(link);
      });
    }
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(onLayoutChange);
    }
    onLayoutChange();
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initialize, {once: true});
  } else {
    initialize();
  }
})();
