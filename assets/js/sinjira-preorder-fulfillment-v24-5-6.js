import {beginPreorderOperation,preorderOperationState} from './sinjira-preorder-operation-v1.mjs?v=1.0.0';
import './sinjira-preorder-cost-summary-v24-5-25.js?v=24.5.46';
import './sinjira-preorder-tax-estimate-v24-5-27.js?v=24.5.46';
import { escapeHtml, getCurrentUser, getSupabase, isSinjiraBackendConfigured } from './sinjira-supabase.js';

const PRODUCT_SLUG = 'sinjira-livre-01-la-cendre-du-jugement';
const roots = [...document.querySelectorAll('[data-preorder-fulfillment]')];
const s = getSupabase();
const rootStates = new WeakMap();
function state(root) {
  if (!rootStates.has(root)) rootStates.set(root, {
    estimateBusy: false, estimateVersion: 0, preferenceBusy: false,
    preferenceVersion: 0, preferenceReady: false, preferenceUncertain: false, baseline: null
  });
  return rootStates.get(root);
}
function preferenceSnapshot(n) {
  return JSON.stringify([n.method?.value || 'undecided', n.pickupSelect?.value || '']);
}
function lockPreference(n, st) {
  const shared = preorderOperationState();
  for (const field of [n.method, n.pickupSelect, n.savePreference]) {
    if (field) field.disabled = st.preferenceBusy || !st.preferenceReady || st.preferenceUncertain || !!shared.kind || shared.uncertain;
  }
  n.preferencePanel?.setAttribute('aria-busy', String(st.preferenceBusy));
}

function money(cents, currency = 'CAD') {
  if (!Number.isFinite(Number(cents))) return '—';
  try {
    return new Intl.NumberFormat('fr-CA', { style: 'currency', currency }).format(Number(cents) / 100);
  } catch {
    return `${(Number(cents) / 100).toFixed(2)} ${currency}`;
  }
}

function nodes(root) {
  return {
    estimator: root.querySelector('[data-pf-estimator]'),
    estimatorEmpty: root.querySelector('[data-pf-estimator-empty]'),
    zone: root.querySelector('[data-pf-zone]'),
    quantity: root.querySelector('[data-pf-quantity]'),
    estimateButton: root.querySelector('[data-pf-estimate]'),
    estimateResult: root.querySelector('[data-pf-estimate-result]'),
    pickupList: root.querySelector('[data-pf-pickup-list]'),
    pickupEmpty: root.querySelector('[data-pf-pickup-empty]'),
    preferencePanel: root.querySelector('[data-pf-preference-panel]'),
    preferenceAuth: root.querySelector('[data-pf-preference-auth]'),
    preferenceNoPreorder: root.querySelector('[data-pf-no-preorder]'),
    method: root.querySelector('[data-pf-method]'),
    pickupSelectWrap: root.querySelector('[data-pf-pickup-select-wrap]'),
    pickupSelect: root.querySelector('[data-pf-pickup-select]'),
    savePreference: root.querySelector('[data-pf-save-preference]'),
    preferenceStatus: root.querySelector('[data-pf-preference-status]')
  };
}

function show(node, visible = true) {
  if (node) node.hidden = !visible;
}

function status(node, message, kind = '') {
  if (!node) return;
  node.hidden = false;
  node.textContent = message;
  node.dataset.kind = kind;
}

async function rpc(name, args = {}) {
  const { data, error } = await s.rpc(name, args);
  if (error !== null || data === undefined) throw error || Error('RESPONSE_UNCONFIRMED');
  return data;
}

async function loadOptions() {
  return await rpc('product_preorder_fulfillment_options', { p_product_slug: PRODUCT_SLUG });
}

function renderZones(n, options) {
  const zones = Array.isArray(options?.shipping_zones) ? options.shipping_zones : [];
  if (!options?.shipping_estimates_enabled || !zones.length) {
    show(n.estimator, false);
    show(n.estimatorEmpty, true);
    return;
  }
  show(n.estimatorEmpty, false);
  show(n.estimator, true);
  if (n.zone) {
    n.zone.innerHTML = '<option value="">Choisir une zone</option>' + zones.map(z =>
      `<option value="${escapeHtml(z.zone_code)}">${escapeHtml(z.label)}</option>`
    ).join('');
  }
}

function renderPickups(n, options) {
  const points = Array.isArray(options?.pickup_points) ? options.pickup_points : [];
  if (!options?.pickup_points_enabled || !points.length) {
    show(n.pickupList, false);
    show(n.pickupEmpty, true);
  } else {
    show(n.pickupEmpty, false);
    show(n.pickupList, true);
    n.pickupList.innerHTML = points.map(p => `<article class="sinjira-pickup-point">
      <strong>${escapeHtml(p.label || 'Point de ramassage')}</strong>
      <span>${escapeHtml([p.public_address, p.city, p.region].filter(Boolean).join(' · '))}</span>
      ${p.pickup_window_text ? `<small><b>Disponibilité :</b> ${escapeHtml(p.pickup_window_text)}</small>` : ''}
      ${p.instructions ? `<small>${escapeHtml(p.instructions)}</small>` : ''}
    </article>`).join('');
  }
  if (n.pickupSelect) {
    n.pickupSelect.innerHTML = '<option value="">Lieu à confirmer plus tard</option>' + points.map(p =>
      `<option value="${escapeHtml(p.pickup_code)}">${escapeHtml(p.label)}${p.city ? ` — ${escapeHtml(p.city)}` : ''}</option>`
    ).join('');
  }
}

async function estimate(root) {
  const n = nodes(root), st = state(root);
  if (st.estimateBusy) return;
  const zone = String(n.zone?.value || '');
  const quantity = Number(n.quantity?.value || 1);
  if (!zone) {
    status(n.estimateResult, 'Choisissez une zone de livraison.', 'error');
    return;
  }
  if (!Number.isInteger(quantity) || quantity < 1 || quantity > 5) {
    status(n.estimateResult, 'Choisissez une quantité entre 1 et 5.', 'error'); return;
  }
  if (navigator.onLine === false) {
    status(n.estimateResult, 'Estimation indisponible hors connexion. Vos choix sont conservés.', 'info'); return;
  }
  const version = ++st.estimateVersion;
  st.estimateBusy = true;
  if (n.estimateButton) n.estimateButton.disabled = true;
  n.estimator?.setAttribute('aria-busy','true');
  status(n.estimateResult, 'Calcul de l’estimation en cours…', 'info');
  try {
    const data = await rpc('product_preorder_shipping_estimate', {
      p_product_slug: PRODUCT_SLUG,
      p_zone_code: zone,
      p_quantity: quantity
    });
    if (version !== st.estimateVersion || zone !== n.zone?.value || quantity !== Number(n.quantity?.value)) return;
    const row = Array.isArray(data) ? data[0] : data;
    if (!row) {
      status(n.estimateResult, 'Aucune estimation n’est publiée pour cette zone actuellement.', 'info');
      return;
    }
    if (row.zone_code !== zone || row.shipping_customer_pays !== true || row.estimate_nonbinding !== true ||
        !Number.isInteger(row.estimate_min_cents) || !Number.isInteger(row.estimate_max_cents) ||
        row.estimate_min_cents < 0 || row.estimate_max_cents < row.estimate_min_cents) {
      throw Error('ESTIMATE_UNCONFIRMED');
    }
    const min = money(row.estimate_min_cents, row.currency);
    const max = money(row.estimate_max_cents, row.currency);
    n.estimateResult.hidden = false;
    n.estimateResult.dataset.kind = 'success';
    n.estimateResult.innerHTML = `<strong>Estimation : ${escapeHtml(min)} à ${escapeHtml(max)}</strong><span>pour ${quantity} exemplaire(s), zone « ${escapeHtml(row.zone_label)} ». Les frais de livraison seront à la charge du client. Cette fourchette est indicative : le coût final devra être affiché et confirmé avant tout futur achat.</span>${row.estimate_note ? `<small>${escapeHtml(row.estimate_note)}</small>` : ''}`;
  } catch {
    if (version === st.estimateVersion) status(n.estimateResult, 'Impossible de confirmer l’estimation. Réessayez sans modifier vos choix.', 'error');
  } finally {
    st.estimateBusy = false;
    n.estimator?.setAttribute('aria-busy','false');
    if (n.estimateButton) n.estimateButton.disabled = false;
  }
}

async function loadPreference(root, user, options) {
  const n = nodes(root), st = state(root);
  const version = ++st.preferenceVersion;
  st.preferenceReady = false;
  lockPreference(n, st);
  if (!user) {
    show(n.preferenceAuth, true);
    show(n.preferencePanel, false);
    show(n.preferenceNoPreorder, false);
    return false;
  }
  show(n.preferenceAuth, false);
  show(n.preferenceNoPreorder, false);
  try {
    const current = await rpc('product_preorder_fulfillment_status', { p_product_slug: PRODUCT_SLUG });
    if (version !== st.preferenceVersion) return false;
    if (current === null) {
      show(n.preferencePanel, false);
      show(n.preferenceNoPreorder, true);
      return true;
    }
    if (!['shipping','pickup','undecided'].includes(current?.fulfillment_preference)) throw Error('PREFERENCE_UNCONFIRMED');
    if (n.method) n.method.value = current.fulfillment_preference;
    if (n.pickupSelect) n.pickupSelect.value = current.pickup_code || '';
    togglePickupChoice(n, options);
    st.baseline = preferenceSnapshot(n);
    st.preferenceReady = true;
    show(n.preferencePanel, true);
    lockPreference(n, st);
    return true;
  } catch {
    if (version === st.preferenceVersion) {
      status(n.preferenceStatus, 'Impossible de vérifier la préférence de réception. Rechargez la page avant de modifier votre choix.', 'error');
      lockPreference(n, st);
    }
    return false;
  }
}

function togglePickupChoice(n, options) {
  const pickup = n.method?.value === 'pickup';
  show(n.pickupSelectWrap, pickup);
  if (pickup && !options?.pickup_points_enabled && n.pickupSelect) n.pickupSelect.value = '';
}

async function savePreference(root, options) {
  const n = nodes(root), st = state(root);
  if (!st.preferenceReady || st.preferenceBusy || st.preferenceUncertain || preorderOperationState().kind || preorderOperationState().uncertain) return;
  if (navigator.onLine === false) {
    status(n.preferenceStatus, 'Enregistrement non lancé : connexion Internet indisponible. Votre choix est conservé.', 'info'); return;
  }
  const method = String(n.method?.value || 'undecided');
  const pickupCode = method === 'pickup' ? String(n.pickupSelect?.value || '') : '';
  if (!['shipping','pickup','undecided'].includes(method)) return;
  const finish = beginPreorderOperation('preference');
  if (!finish) return;
  st.preferenceBusy = true;
  lockPreference(n, st);
  let confirmed = false;
  status(n.preferenceStatus, 'Enregistrement de la préférence en cours…', 'info');
  try {
    const ok = await rpc('product_preorder_set_fulfillment_preference', {
      p_product_slug: PRODUCT_SLUG,
      p_fulfillment_preference: method,
      p_pickup_code: pickupCode || null
    });
    if (ok !== true) throw Error('PREFERENCE_UNCONFIRMED');
    confirmed = true;
    if (st.preferenceUncertain || !await loadPreference(root, await getCurrentUser(), options) || !st.preferenceReady) {
      throw Error('PREFERENCE_REFRESH_UNCONFIRMED');
    }
    const message = method === 'shipping'
      ? 'Préférence enregistrée : livraison. Les frais de livraison seront à votre charge et devront être confirmés avant tout futur achat.'
      : method === 'pickup'
        ? 'Préférence enregistrée : ramassage sur place. Aucun frais de livraison ne sera associé au ramassage; le lieu et la plage de retrait devront être confirmés lorsqu’ils seront publiés.'
        : 'Préférence enregistrée : vous déciderez plus tard entre livraison et ramassage.';
    status(n.preferenceStatus, message, 'success');
  } catch {
    st.preferenceUncertain = true;
    status(n.preferenceStatus, confirmed
      ? 'Préférence enregistrée, mais relecture non confirmée. Rechargez la page avant toute autre modification.'
      : 'Enregistrement non confirmé. Votre choix est conservé; rechargez la page pour vérifier son état.', 'error');
  } finally {
    st.preferenceBusy = false;
    finish(st.preferenceUncertain);
    lockPreference(n, st);
    if (confirmed && !st.preferenceUncertain) window.dispatchEvent(new Event('sinjira:preorder-preference-updated'));
  }
}

async function initRoot(root, user) {
  const n = nodes(root);
  let options;
  try {
    options = await loadOptions();
  } catch (error) {
    status(n.estimateResult, 'Les options de livraison sont temporairement indisponibles.', 'error');
    return;
  }
  renderZones(n, options || {});
  renderPickups(n, options || {});
  n.estimateButton?.addEventListener('click', () => estimate(root));
  for (const field of [n.zone, n.quantity]) field?.addEventListener('change', () => {
    state(root).estimateVersion++;
    status(n.estimateResult, 'Choix modifié. Demandez une nouvelle estimation.', 'info');
  });
  n.method?.addEventListener('change', () => togglePickupChoice(n, options || {}));
  n.savePreference?.addEventListener('click', () => savePreference(root, options || {}));
  window.addEventListener('sinjira:preorder-operation-state', () => lockPreference(n, state(root)));
  window.addEventListener('sinjira:preorder-updated', async () => {
    const st = state(root);
    if (st.preferenceUncertain) return;
    if (st.preferenceBusy || (st.preferenceReady && preferenceSnapshot(n) !== st.baseline)) {
      st.preferenceVersion++;
      st.preferenceUncertain = true;
      lockPreference(n, st);
      status(n.preferenceStatus, 'La réservation a changé. Votre choix reste affiché; rechargez la page avant de l’enregistrer.', 'info');
      return;
    }
    st.preferenceReady = false;
    lockPreference(n, st);
    try { await loadPreference(root, await getCurrentUser(), options || {}); }
    catch { status(n.preferenceStatus, 'Vérification indisponible. Rechargez la page.', 'error'); }
  });
  await loadPreference(root, user, options || {});
}

if (roots.length) {
  if (!isSinjiraBackendConfigured()) {
    for (const root of roots) status(nodes(root).estimateResult, 'Le service de livraison est temporairement indisponible.', 'error');
  } else {
    const user = await getCurrentUser();
    for (const root of roots) await initRoot(root, user);
  }
}
