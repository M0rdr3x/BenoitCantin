/* Navigation des univers : commandes de défilement pour les rubriques masquées.
 * Aucun suivi, aucune requête réseau ni dépendance externe. */
(function () {
  'use strict';
  function init() {
    document.querySelectorAll('nav.universe-subnav').forEach(function (nav) {
      if (nav.hasAttribute('data-universe-controls-ready')) return;
      var strip = nav.querySelector('.container');
      if (!strip || strip.querySelectorAll('a').length < 2) return;
      nav.setAttribute('data-universe-controls-ready', 'true');

      function arrow(direction, name, glyph) {
        var button = document.createElement('button');
        button.type = 'button';
        button.className = 'universe-scroll-button';
        button.setAttribute('aria-label', name);
        button.setAttribute('aria-controls', strip.id);
        button.textContent = glyph;
        button.hidden = true;
        button.addEventListener('click', function () {
          var distance = Math.max(120, Math.round(strip.clientWidth * .75));
          var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
          if(button.disabled)return;
          if(reduced)strip.scrollLeft+=direction*distance;
          else strip.scrollBy({left:direction*distance,behavior:'smooth'});
          update();
          window.requestAnimationFrame(update);
        });
        return button;
      }

      // Une cible stable permet au lecteur d'écran d'associer les boutons au ruban.
      if (!strip.id) strip.id = 'sinjira-universe-links';
      var previous = arrow(-1, 'Rubriques précédentes de SINJIRA', '‹');
      var next = arrow(1, 'Rubriques suivantes de SINJIRA', '›');
      nav.insertBefore(previous, strip);
      nav.appendChild(next);

      function focusWithoutScroll(link){
        if(!link)return;
        try{link.focus({preventScroll:true});}catch(_){link.focus();}
      }
      function update() {
        var focused=document.activeElement;
        // Mesurer avant les modifications de présentation; les flèches
        // réduisent ensuite la largeur disponible pour les rubriques.
        var overflow = strip.scrollWidth - strip.clientWidth > 3;
        nav.classList.toggle('has-universe-scroll', overflow);
        var atStart=strip.scrollLeft<=3;
        var atEnd=strip.scrollLeft+strip.clientWidth>=strip.scrollWidth-3;
        // Déplacer le focus AVANT de désactiver ou masquer sa commande.
        if(focused===previous&&(!overflow||atStart)){
          if(overflow&&!atEnd){next.hidden=false;next.disabled=false;focusWithoutScroll(next);}
          else focusWithoutScroll(strip.querySelector('a[aria-current="page"]')||strip.querySelector('a'));
        }else if(focused===next&&(!overflow||atEnd)){
          if(overflow&&!atStart){previous.hidden=false;previous.disabled=false;focusWithoutScroll(previous);}
          else focusWithoutScroll(strip.querySelector('a[aria-current="page"]')||strip.querySelector('a'));
        }
        previous.hidden = !overflow;
        next.hidden = !overflow;
        previous.disabled = !overflow||atStart;
        next.disabled = !overflow||atEnd;
      }

      function revealLink(link) {
        if(!link)return;
        var viewport=strip.getBoundingClientRect();
        var rect=link.getBoundingClientRect();
        if(rect.width>viewport.width-4||rect.left<viewport.left+2)
          strip.scrollLeft+=rect.left-viewport.left-2;
        else if(rect.right>viewport.right-2)
          strip.scrollLeft+=rect.right-viewport.right+2;
      }
      function revealActive() {
        var focused=document.activeElement;
        var link=strip.contains(focused)&&focused.matches('a')?focused:strip.querySelector('a[aria-current="page"]');
        revealLink(link);
      }
      strip.addEventListener('focusin',function(event){
        var link=event.target.closest('a');
        if(link){revealLink(link);update();}
      });
      // Navigation complémentaire au clavier, sans modifier l'ordre Tab
      // ni intercepter les raccourcis du navigateur avec modificateurs.
      strip.addEventListener('keydown',function(event){
        if(event.defaultPrevented||event.isComposing||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
        if(event.key!=='Home'&&event.key!=='End')return;
        if(!event.target.closest('a'))return;
        var links=strip.querySelectorAll('a');
        var target=links[event.key==='Home'?0:links.length-1];
        if(!target)return;
        event.preventDefault();
        focusWithoutScroll(target);revealLink(target);update();
      });
      strip.addEventListener('scroll', update, { passive: true });
      function resize(){
        // Recalculer la largeur naturelle lors d'un changement de viewport.
        // Ne pas déplacer le focus pendant un simple défilement.
        nav.classList.remove('has-universe-scroll');
        update();revealActive();update();
      }
      window.addEventListener('resize', function(){
        resize();window.requestAnimationFrame(resize);
      }, { passive: true });
      window.addEventListener('pageshow',function(event){
        if(event.persisted){resize();window.requestAnimationFrame(resize);}
      });
      if (typeof ResizeObserver === 'function') {
        // update() changes arrow visibility and thus the observed strip width.
        // Defer layout writes outside the ResizeObserver delivery cycle and
        // coalesce notifications into a single update per animation frame.
        var observerFramePending = false;
        var observer = new ResizeObserver(function () {
          if (observerFramePending) return;
          observerFramePending = true;
          window.requestAnimationFrame(function () {
            observerFramePending = false;
            if (strip.isConnected) update();
          });
        });
        observer.observe(strip);
      }
      resize();
    });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
}());
