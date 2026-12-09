(function () {
  'use strict';

  var doc = document;
  var root = doc.documentElement;

  function hasClass(node, className) {
    return node && (' ' + (node.className || '') + ' ').indexOf(' ' + className + ' ') !== -1;
  }

  function addClass(node, className) {
    if (!node || hasClass(node, className)) return;
    node.className = ((node.className || '') + ' ' + className).replace(/^\s+|\s+$/g, '');
  }

  function removeClass(node, className) {
    if (!node) return;
    node.className = (' ' + (node.className || '') + ' ')
      .replace(' ' + className + ' ', ' ')
      .replace(/^\s+|\s+$/g, '');
  }

  function closestAnchor(node, boundary) {
    while (node && node !== boundary) {
      if (String(node.tagName || '').toLowerCase() === 'a') return node;
      node = node.parentNode;
    }
    return null;
  }

  function appendCompatStylesheet() {
    if (doc.querySelector('link[data-sinjira-browser-compat]')) return;
    var link = doc.createElement('link');
    link.rel = 'stylesheet';
    link.href = '/assets/css/browser-compat-v24-4-22.css?v=24.4.22';
    link.setAttribute('data-sinjira-browser-compat', '');
    doc.head.appendChild(link);
  }

  function appendAssistantAssets() {
    if (root.getAttribute('data-disable-sinjira-assistant') === 'true') return;
    if (!doc.querySelector('link[data-sinjira-assistant-style]')) {
      var assistantStyle = doc.createElement('link');
      assistantStyle.rel = 'stylesheet';
      assistantStyle.href = '/assets/css/sinjira-assistant.css?v=24.4.50';
      assistantStyle.setAttribute('data-sinjira-assistant-style', '');
      doc.head.appendChild(assistantStyle);
    }
    if (!doc.querySelector('script[data-sinjira-assistant-script]')) {
      var assistantScript = doc.createElement('script');
      assistantScript.src = '/assets/js/sinjira-assistant.js?v=24.4.50';
      assistantScript.defer = true;
      assistantScript.setAttribute('data-sinjira-assistant-script', '');
      doc.head.appendChild(assistantScript);
    }
  }

  function appendPwaAssets() {
    if (doc.querySelector('script[data-sinjira-pwa-install]')) return;
    var pwaScript = doc.createElement('script');
    pwaScript.src = '/assets/js/sinjira-pwa-install.js?v=24.4.104';
    pwaScript.defer = true;
    pwaScript.setAttribute('data-sinjira-pwa-install', '');
    // Conserver l'invite éventuellement émise pendant le chargement du module.
    // Pas de preventDefault avant que le module ait confirmé son éligibilité.
    var pwaStarted = false;
    var homeTimer = null;
    var homeIdle = null;
    var homeEligible = false;
    var homeSuspended = false;
    var homeGeneration = 0;
    var path = window.location.pathname;
    var isHome = path === '/' || path === '/index.html';
    function homeVisible() {
      return !homeSuspended && doc.visibilityState !== 'hidden';
    }
    function cancelHomePwa() {
      homeGeneration += 1;
      if (homeTimer !== null) { window.clearTimeout(homeTimer); homeTimer = null; }
      if (homeIdle !== null) {
        if (typeof window.cancelIdleCallback === 'function') window.cancelIdleCallback(homeIdle);
        homeIdle = null;
      }
    }
    function startPwa() {
      if (pwaStarted) return;
      pwaStarted = true;
      cancelHomePwa();
      doc.removeEventListener('visibilitychange', scheduleHomePwa);
      window.removeEventListener('load', onHomeLoad);
      window.removeEventListener('pagehide', suspendHomePwa);
      window.removeEventListener('pageshow', resumeHomePwa);
      doc.head.appendChild(pwaScript);
    }
    function suspendHomePwa() {
      homeSuspended = true;
      cancelHomePwa();
    }
    function resumeHomePwa() {
      homeSuspended = false;
      if (doc.readyState === 'complete') homeEligible = true;
      scheduleHomePwa();
    }
    function scheduleHomePwa() {
      if (pwaStarted) return;
      if (!homeVisible()) { cancelHomePwa(); return; }
      if (pwaScript.sinjiraPendingInstallPrompt) { startPwa(); return; }
      if (!homeEligible || homeTimer !== null || homeIdle !== null) return;
      var generation = homeGeneration;
      homeTimer = window.setTimeout(function () {
        if (generation !== homeGeneration) return;
        homeTimer = null;
        if (pwaStarted || !homeVisible()) return;
        if (typeof window.requestIdleCallback === 'function') {
          homeIdle = window.requestIdleCallback(function () {
            if (generation !== homeGeneration) return;
            homeIdle = null;
            if (homeVisible()) startPwa();
          }, {timeout: 1500});
        } else {
          startPwa();
        }
      }, 1200);
    }
    function onHomeLoad() {
      homeEligible = true;
      scheduleHomePwa();
    }
    function captureInstallPrompt(event) {
      pwaScript.sinjiraPendingInstallPrompt = event;
      // Une vraie proposition du navigateur reste prioritaire sur le délai.
      if (!isHome || homeVisible()) startPwa();
    }
    function releaseInstallPrompt() {
      window.removeEventListener('beforeinstallprompt', captureInstallPrompt);
      delete pwaScript.sinjiraPendingInstallPrompt;
      delete pwaScript.sinjiraReleaseInstallPrompt;
    }
    pwaScript.sinjiraReleaseInstallPrompt = releaseInstallPrompt;
    window.addEventListener('beforeinstallprompt', captureInstallPrompt);
    pwaScript.addEventListener('load', releaseInstallPrompt, {once:true});
    pwaScript.addEventListener('error', releaseInstallPrompt, {once:true});
    if (isHome) {
      // L'accueil public doit afficher son contenu avant les fonctions
      // facultatives. Le prompt natif est capturé dès maintenant.
      doc.addEventListener('visibilitychange', scheduleHomePwa);
      window.addEventListener('pagehide', suspendHomePwa);
      window.addEventListener('pageshow', resumeHomePwa);
      if (doc.readyState === 'complete') onHomeLoad();
      else window.addEventListener('load', onHomeLoad, {once:true});
    } else {
      startPwa();
    }
  }

  appendCompatStylesheet();
  appendAssistantAssets();
  appendPwaAssets();

  var toggle = doc.querySelector('[data-menu-toggle]');
  var nav = doc.querySelector('[data-main-nav]');
  if (toggle && nav) {
    // Un seul point de synchronisation entre l'état, la présentation et
    // l'intitulé accessible du bouton (sur toutes les pages du portail).
    function setNavOpen(open) {
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      toggle.setAttribute('aria-label', open ? 'Fermer le menu' : 'Ouvrir le menu');
      if (open) addClass(nav, 'open');
      else removeClass(nav, 'open');
    }

    setNavOpen(false);
    // Sans JavaScript le menu demeure visible. Avec JavaScript, la navigation
    // compacte n'est masquée qu'après initialisation de sa commande accessible.
    toggle.addEventListener('click', function () {
      setNavOpen(toggle.getAttribute('aria-expanded') !== 'true');
    });

    nav.addEventListener('click', function (event) {
      if (closestAnchor(event.target, nav)) setNavOpen(false);
    });

    // Échap ferme le menu et ramène le focus sur sa commande.
    doc.addEventListener('keydown', function (event) {
      if (event.key !== 'Escape' || toggle.getAttribute('aria-expanded') !== 'true') return;
      setNavOpen(false);
      toggle.focus();
    });

    // Un toucher hors du menu ne doit pas le laisser recouvrir le contenu.
    doc.addEventListener('pointerdown', function (event) {
      if (toggle.getAttribute('aria-expanded') !== 'true') return;
      if (toggle.contains(event.target) || nav.contains(event.target)) return;
      setNavOpen(false);
    });

    // Une navigation mobile ne doit pas rester ouverte lorsque le focus
    // clavier sort du menu : elle masquerait sinon la page suivante.
    doc.addEventListener('focusin', function (event) {
      if (toggle.getAttribute('aria-expanded') !== 'true') return;
      if (toggle.contains(event.target) || nav.contains(event.target)) return;
      setNavOpen(false);
    });

    // L'ergonomie SINJIRA V1 conserve le menu compact sur tablette.
    // Les pages historiques qui n'adoptent pas cette version gardent 821px.
    window.addEventListener('resize', function () {
      var isUnified = doc.body &&
        doc.body.getAttribute('data-sinjira-ux') === 'v1';
      var desktopQuery = isUnified ? '(min-width: 1021px)' : '(min-width: 821px)';
      if (window.matchMedia(desktopQuery).matches &&
          toggle.getAttribute('aria-expanded') === 'true') setNavOpen(false);
    });
    // N'exposer le bouton qu'une fois toutes ses commandes installées.
    if (doc.body && doc.body.getAttribute('data-sinjira-ux') === 'v1') {
      doc.documentElement.setAttribute('data-sinjira-nav-ready', 'true');
      doc.documentElement.setAttribute('data-sinjira-nav-initialized', 'true');
    }
    toggle.removeAttribute('hidden');
  }


  // Navigation du compte : rendre visibles les rubriques hors écran.
  // Le défilement natif fonctionne toujours sans JavaScript, par glissement
  // tactile ou navigation clavier entre les liens.
  var accountScroll = doc.querySelector(
    'body.account-page[data-sinjira-ux="v1"] .account-nav-scroll'
  );
  if (accountScroll && accountScroll.querySelector('.account-nav') &&
      !accountScroll.hasAttribute('data-sinjira-account-scroll-ready')) {
    var accountNav = accountScroll.querySelector('.account-nav');
    var frame = doc.createElement('div');
    frame.className = 'sinjira-account-nav-frame';
    frame.setAttribute('role', 'group');
    frame.setAttribute('aria-label', 'Parcourir les rubriques du compte');
    accountScroll.setAttribute('data-sinjira-account-scroll-ready', '');
    if (!accountScroll.id) accountScroll.id = 'sinjira-account-nav-scroll';
    var back = doc.createElement('button');
    var forward = doc.createElement('button');
    function makeScrollButton(button, left) {
      button.type = 'button';
      button.className = 'sinjira-account-nav-arrow';
      button.textContent = left ? '‹' : '›';
      button.setAttribute('aria-label', left ?
        'Rubriques précédentes du compte' : 'Rubriques suivantes du compte');
      button.setAttribute('aria-controls', accountScroll.id);
      button.hidden = true;
    }
    makeScrollButton(back, true);
    makeScrollButton(forward, false);
    accountScroll.parentNode.insertBefore(frame, accountScroll);
    frame.appendChild(back);
    frame.appendChild(accountScroll);
    frame.appendChild(forward);

    function focusAccountControl(element) {
      if (!element) return;
      try { element.focus({preventScroll:true}); } catch (_) { element.focus(); }
    }
    function scrollLimits() {
      var focused = doc.activeElement;
      var max = Math.max(0, accountScroll.scrollWidth - accountScroll.clientWidth);
      var mobile = window.matchMedia('(max-width: 1020px)').matches;
      var show = mobile && max > 2;
      frame.classList.toggle('is-scrollable', show);
      max = Math.max(0, accountScroll.scrollWidth - accountScroll.clientWidth);
      var atStart = accountScroll.scrollLeft <= 2;
      var atEnd = accountScroll.scrollLeft >= max - 2;
      if (focused === back && (!show || atStart)) {
        if (show && !atEnd) {
          forward.hidden = false; forward.disabled = false; focusAccountControl(forward);
        } else focusAccountControl(accountNav.querySelector('a[aria-current="page"]') || accountNav.querySelector('a:not([hidden])'));
      } else if (focused === forward && (!show || atEnd)) {
        if (show && !atStart) {
          back.hidden = false; back.disabled = false; focusAccountControl(back);
        } else focusAccountControl(accountNav.querySelector('a[aria-current="page"]') || accountNav.querySelector('a:not([hidden])'));
      }
      back.hidden = !show;
      forward.hidden = !show;
      back.disabled = !show || atStart;
      forward.disabled = !show || atEnd;
    }
    function slideAccount(direction) {
      var distance = Math.max(160, Math.round(accountScroll.clientWidth * .7));
      var max = Math.max(0, accountScroll.scrollWidth - accountScroll.clientWidth);
      var target = Math.max(0, Math.min(max,
        accountScroll.scrollLeft + direction * distance));
      var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      // "instant" n'est pas un ScrollBehavior interoperable sur tous les
      // moteurs : "auto" respecte la preference sans bloquer WebKit.
      // WebKit peut encore reporter un scrollTo({behavior:'auto'}) et
      // désactiver la flèche opposée pendant le geste suivant.
      // L'affectation directe garantit l'absence d'animation lorsque la
      // préférence système demande explicitement moins de mouvement.
      if (reduce) {
        accountScroll.scrollLeft = target;
      } else {
        accountScroll.scrollTo({ left: target, behavior: 'smooth' });
      }
      scrollLimits();
      window.requestAnimationFrame(scrollLimits);
    }
    back.addEventListener('click', function () { slideAccount(-1); });
    forward.addEventListener('click', function () { slideAccount(1); });
    // Le passage bureau -> mobile doit également replacer la rubrique
    // active dans la zone visible (elle pouvait rester hors écran).
    function revealAccountTab(currentTab) {
      if (!window.matchMedia('(max-width: 1020px)').matches || !currentTab) return;
      var activeRect = currentTab.getBoundingClientRect();
      var viewportRect = accountScroll.getBoundingClientRect();
      if (activeRect.left >= viewportRect.left + 2 &&
          activeRect.right <= viewportRect.right - 2) return;
      accountScroll.scrollLeft += activeRect.left - viewportRect.left -
        Math.max(0, Math.round((accountScroll.clientWidth - activeRect.width) / 2));
    }
    function revealCurrentTab() {
      var focused = doc.activeElement;
      revealAccountTab(accountNav.contains(focused) && focused.matches('a,button') ?
        focused : accountNav.querySelector('a[aria-current="page"]'));
    }
    accountNav.addEventListener('focusin', function(event) {
      var tab = event.target.closest('a,button');
      if (tab) revealAccountTab(tab);
    });
    accountScroll.addEventListener('scroll', scrollLimits, { passive: true });
    function alignCurrentAfterLayout() {
      scrollLimits();
      revealCurrentTab();
      scrollLimits();
    }
    window.addEventListener('resize', function () {
      alignCurrentAfterLayout();
      // WebKit peut finaliser la largeur effective des onglets au frame
      // suivant une modification de taille.
      window.requestAnimationFrame(alignCurrentAfterLayout);
    });
    // L'affichage initial est calculé dès que le menu est monté.
    // Ne pas le refaire à window.load : les images peuvent finir de charger
    // après que l'utilisateur a déjà fait défiler les rubriques.
    revealCurrentTab();
    scrollLimits();
    if (typeof ResizeObserver !== 'undefined') {
      new ResizeObserver(scrollLimits).observe(accountNav);
    }
    var adminTab = accountNav.querySelector('[data-admin-nav]');
    if (adminTab && typeof MutationObserver !== 'undefined') {
      new MutationObserver(scrollLimits).observe(adminTab, {
        attributes: true, attributeFilter: ['hidden']
      });
    }
  }

  var core = doc.querySelector('[data-core-preview]');
  if (core) {
    var coreImage = core.querySelector('img');
    var nodeList = doc.querySelectorAll('.orbit-node[data-core-src]');
    var nodes = Array.prototype.slice.call(nodeList);
    var defaultSrc = core.getAttribute('data-default-src') || (coreImage ? coreImage.getAttribute('src') : '') || '';
    var defaultAlt = core.getAttribute('data-default-alt') || (coreImage ? coreImage.getAttribute('alt') : '') || 'Benoit Cantin';
    var changeTimer = null;

    function swap(src, alt, active) {
      if (!coreImage || !src) return;
      if (changeTimer) window.clearTimeout(changeTimer);
      if (active) addClass(core, 'is-project-preview');
      else removeClass(core, 'is-project-preview');
      addClass(coreImage, 'is-changing');
      changeTimer = window.setTimeout(function () {
        coreImage.src = src;
        coreImage.alt = alt || '';
        removeClass(coreImage, 'is-changing');
      }, 80);
    }

    function showCore(node) {
      swap(
        node ? node.getAttribute('data-core-src') : '',
        (node && (node.getAttribute('data-core-alt') || node.getAttribute('aria-label'))) || '',
        true
      );
    }

    function resetCore() {
      swap(defaultSrc, defaultAlt, false);
    }

    var supportsPointer = 'onpointerenter' in window;
    for (var i = 0; i < nodes.length; i += 1) {
      (function (node) {
        node.addEventListener(supportsPointer ? 'pointerenter' : 'mouseenter', function () { showCore(node); });
        node.addEventListener(supportsPointer ? 'pointerleave' : 'mouseleave', resetCore);
        node.addEventListener('focus', function () { showCore(node); });
        node.addEventListener('blur', resetCore);
      }(nodes[i]));
    }
  }

  var yearNodes = doc.querySelectorAll('[data-year]');
  for (var y = 0; y < yearNodes.length; y += 1) {
    yearNodes[y].textContent = new Date().getFullYear();
  }

  var disabledDownloads = doc.querySelectorAll('[data-disabled-download]');
  for (var d = 0; d < disabledDownloads.length; d += 1) {
    disabledDownloads[d].addEventListener('click', function (event) {
      event.preventDefault();
    });
  }

  var pendingForms = doc.querySelectorAll('[data-pending-form]');
  for (var f = 0; f < pendingForms.length; f += 1) {
    (function (form) {
      var action = form.getAttribute('action') || '';
      if (action.indexOf('https://formspree.io/f/') === 0) return;
      form.addEventListener('submit', function (event) {
        event.preventDefault();
        if (event.stopImmediatePropagation) event.stopImmediatePropagation();
        window.alert('Ce formulaire n’est pas encore configuré. Aucune donnée n’a été transmise.');
      }, true);
    }(pendingForms[f]));
  }

  var moduleProbe = doc.createElement('script');
  var supportsModules = 'noModule' in moduleProbe;
  if (supportsModules) {
    var currentPath = String(window.location.pathname || '/').replace(/\/+$/, '') || '/';
    var runtimes = [];
    var legacyStatusSelector = '[data-private-profile-status],[data-social-status],[data-fracture-status],[data-fracture-access-status],[data-character-network-lock],[data-relation-status],[data-market-account-status],[data-token-ledger],[data-token-balance]';
    var isRegistry = currentPath.indexOf('/projets/sinjira/registre') === 0;
    var isAccount = currentPath === '/compte' || currentPath.indexOf('/compte/') === 0;
    var isAdmin = currentPath.indexOf('/admin/sinjira') === 0;
    var isFracture = currentPath.indexOf('/projets/sinjira/jeux/fracture-du-reseau-mere') === 0;
    var hasLegacyStatus = Boolean(doc.querySelector(legacyStatusSelector));

    if (isRegistry) {
      runtimes.push(['v2431Runtime', '/assets/js/v24-3-1-runtime.js?v=24.4.12']);
    }
    if (isAdmin || currentPath.indexOf('/compte/reseau-personnage') === 0 || hasLegacyStatus) {
      runtimes.push(['v2432Runtime', '/assets/js/v24-3-2-runtime.js?v=24.4.12']);
    }
    if (isAccount || isAdmin || isFracture || hasLegacyStatus) {
      runtimes.push(['v2433Runtime', '/assets/js/v24-3-3-runtime.js?v=24.4.12']);
    }

    function runtimeSelector(key) {
      return 'script[data-' + key.replace(/[A-Z]/g, function (match) {
        return '-' + match.toLowerCase();
      }) + ']';
    }

    for (var r = 0; r < runtimes.length; r += 1) {
      var key = runtimes[r][0];
      var src = runtimes[r][1];
      if (doc.querySelector(runtimeSelector(key))) continue;
      var runtime = doc.createElement('script');
      runtime.type = 'module';
      runtime.src = src;
      runtime.setAttribute('data-' + key.replace(/[A-Z]/g, function (match) {
        return '-' + match.toLowerCase();
      }), '');
      doc.head.appendChild(runtime);
    }
  } else {
    addClass(root, 'sinjira-legacy-browser');
  }

  // V24.4.22 — diagnostic local, privé et compatible avec des moteurs plus anciens.
  // Aucun message utilisateur, stack trace, query-string ni contenu de formulaire n’est transmis.
  var RUNTIME_VERSION = '24.4.22';
  var cryptoObject = window.crypto || window.msCrypto;
  var requestId = cryptoObject && typeof cryptoObject.randomUUID === 'function'
    ? cryptoObject.randomUUID()
    : 's-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
  var storageKey = 'sinjira-runtime-errors';
  root.setAttribute('data-runtime-request-id', requestId);

  function safeSource(source) {
    if (!source) return '';
    try {
      if (typeof window.URL === 'function') {
        return new window.URL(String(source), window.location.href).pathname.slice(0, 160);
      }
      var parser = doc.createElement('a');
      parser.href = String(source);
      return (parser.pathname || '').slice(0, 160);
    } catch (error) {
      return '';
    }
  }

  function readErrors() {
    try {
      var parsed = JSON.parse(window.sessionStorage.getItem(storageKey) || '[]');
      return Array.isArray(parsed) ? parsed.slice(-7) : [];
    } catch (error) {
      return [];
    }
  }

  function recordError(category, source) {
    var entry = {
      version: RUNTIME_VERSION,
      requestId: requestId,
      category: category,
      source: safeSource(source || ''),
      at: new Date().toISOString()
    };
    var recent = readErrors();
    recent.push(entry);
    recent = recent.slice(-8);
    try {
      window.sessionStorage.setItem(storageKey, JSON.stringify(recent));
    } catch (error) {
      // Le diagnostic reste facultatif si le stockage de session est bloqué.
    }
    if (window.console && typeof window.console.warn === 'function') {
      window.console.warn('[SINJIRA runtime]', {
        requestId: requestId,
        category: category,
        source: entry.source
      });
    }
  }

  window.addEventListener('error', function (event) {
    recordError('runtime-error', event && event.filename ? event.filename : '');
  });
  window.addEventListener('unhandledrejection', function () {
    recordError('unhandled-rejection');
  });

  var runtimeApi = {
    version: RUNTIME_VERSION,
    requestId: requestId,
    recentErrors: function () {
      var source = readErrors();
      var copy = [];
      for (var i = 0; i < source.length; i += 1) {
        copy.push({
          version: source[i].version,
          requestId: source[i].requestId,
          category: source[i].category,
          source: source[i].source,
          at: source[i].at
        });
      }
      return copy;
    }
  };
  window.__SINJIRA_RUNTIME__ = Object.freeze ? Object.freeze(runtimeApi) : runtimeApi;
}());