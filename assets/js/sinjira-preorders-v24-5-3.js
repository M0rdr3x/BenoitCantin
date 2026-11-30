import {beginPreorderOperation,preorderOperationState} from './sinjira-preorder-operation-v1.mjs?v=1.0.1';
import {
  escapeHtml,
  formatDate,
  getCurrentUser,
  getSupabase,
  isSinjiraBackendConfigured,
  setStatus
} from './sinjira-supabase.js';

const PRODUCT_SLUG = 'sinjira-livre-01-la-cendre-du-jugement';
const DISCLOSURE_VERSION = 'preorder-disclosure-v24.5.31';
const FORMAT_LABELS = {
  digital: 'Numérique',
  paper: 'Papier',
  both: 'Papier + numérique',
  undecided: 'Je déciderai plus tard'
};
const FULFILLMENT_LABELS = {
  shipping: 'Livraison — frais à ma charge',
  pickup: 'Ramassage sur place — 0 $ de frais de livraison',
  undecided: 'Je déciderai plus tard'
};

const roots = [...document.querySelectorAll('[data-preorder-root]')];
const readyRoots = new WeakSet();
let reservationBusy = false;
let reservationUncertain = false;
let reservationRefreshing = false;

const receiptSnapshots = new WeakMap();
function validReceipt(preorder) {
  return !!preorder && /^PR-[0-9A-F]{16}$/.test(preorder.reservation_reference || '') &&
    ['reserved','cancelled'].includes(preorder.status) &&
    preorder.payment_status === 'not_collected' && preorder.financial_commitment === false &&
    Number.isInteger(preorder.quantity) && preorder.quantity >= 1 && preorder.quantity <= 5 &&
    Object.hasOwn(FORMAT_LABELS,preorder.preferred_format) &&
    Object.hasOwn(FULFILLMENT_LABELS,preorder.fulfillment_preference);
}
function receiptBlocked(root) {
  const shared = preorderOperationState();
  return reservationBusy || !!shared.kind || shared.uncertain || reservationUncertain ||
    reservationRefreshing || !readyRoots.has(root);
}
function syncReservationActions() {
  for (const root of roots) {
    const n = rootNodes(root);
    const blocked = receiptBlocked(root);
    for (const control of [n.submit,n.cancel]) if (control) control.disabled = blocked;
    const print = n.state?.querySelector('[data-preorder-print]');
    if (print) print.disabled = blocked || !validReceipt(receiptSnapshots.get(n.state));
  }
}
window.addEventListener('sinjira:preorder-operation-state', syncReservationActions);

function canChangeReservation(root, nodes) {
  if (reservationBusy || reservationRefreshing || !readyRoots.has(root) || preorderOperationState().kind) return false;
  if (reservationUncertain || preorderOperationState().uncertain) {
    setStatus(nodes.status, 'État de réservation à vérifier. Rechargez la page avant toute nouvelle opération.','info');
    return false;
  }
  if (navigator.onLine === false) {
    setStatus(nodes.status, 'Opération non lancée : connexion Internet indisponible. Votre saisie est conservée dans cet onglet.','info');
    return false;
  }
  return true;
}

function lockReservation() {
  reservationBusy = true;
  const controls = new Map();
  for (const root of roots) {
    const nodes = rootNodes(root);
    for (const control of [...(nodes.form?.elements || []), nodes.cancel].filter(Boolean)) {
      if (!controls.has(control)) controls.set(control, control.disabled);
      control.disabled = true;
    }
    nodes.form?.setAttribute('aria-busy','true');
  }
  return () => {
    for (const [control, disabled] of controls) control.disabled = disabled || reservationUncertain;
    for (const root of roots) rootNodes(root).form?.setAttribute('aria-busy','false');
    reservationBusy = false;
  };
}

function rootNodes(root) {
  return {
    auth: root.querySelector('[data-preorder-auth]'),
    login: root.querySelector('[data-preorder-login]'),
    form: root.querySelector('[data-preorder-form]'),
    format: root.querySelector('[data-preorder-format]'),
    quantity: root.querySelector('[data-preorder-quantity]'),
    contact: root.querySelector('[data-preorder-contact]'),
    disclosure: root.querySelector('[data-preorder-disclosure]'),
    submit: root.querySelector('[data-preorder-submit]'),
    state: root.querySelector('[data-preorder-state]'),
    cancel: root.querySelector('[data-preorder-cancel]'),
    status: root.querySelector('[data-preorder-status]')
  };
}

function loginHref() {
  const next = encodeURIComponent(`${location.pathname}${location.search}${location.hash}`);
  return `/compte/connexion.html?next=${next}`;
}

async function readPreorder() {
  const { data, error } = await getSupabase().rpc('product_preorder_my_status', {
    p_product_slug: PRODUCT_SLUG
  });
  if (error !== null || data === undefined) throw error || Error('READ_UNCONFIRMED');
  return Array.isArray(data) ? (data[0] || null) : (data || null);
}

function printableDisclosure(preorder) {
  return preorder.disclosure_version && preorder.disclosure_acknowledged_at
    ? `${preorder.disclosure_version} — confirmé le ${formatDate(preorder.disclosure_acknowledged_at)}`
    : 'Confirmation non enregistrée pour cette ancienne réservation';
}

async function copyReservationReference(reference, button, statusNode) {
  const value = String(reference || '').trim();
  if (!/^PR-[0-9A-F]{16}$/.test(value)) {
    if (statusNode) statusNode.textContent = 'Référence indisponible.';
    return;
  }

  const previous = button?.textContent || 'Copier la référence';
  if (button) button.disabled = true;
  try {
    if (navigator.clipboard?.writeText && window.isSecureContext) {
      await navigator.clipboard.writeText(value);
    } else {
      const field = document.createElement('textarea');
      field.value = value;
      field.setAttribute('readonly', '');
      field.style.position = 'fixed';
      field.style.opacity = '0';
      field.style.pointerEvents = 'none';
      document.body.appendChild(field);
      field.select();
      const copied = document.execCommand('copy');
      field.remove();
      if (!copied) throw new Error('COPY_NOT_AVAILABLE');
    }
    if (button) button.textContent = 'Référence copiée';
    if (statusNode) statusNode.textContent = 'Référence de réservation copiée.';
  } catch (error) {
    console.warn('[SINJIRA preorder copy]', error);
    if (statusNode) statusNode.textContent = 'Impossible de copier automatiquement. Sélectionnez la référence affichée ci-dessus.';
  } finally {
    window.setTimeout(() => {
      if (button) {
        button.disabled = false;
        button.textContent = previous;
      }
      if (statusNode?.textContent === 'Référence de réservation copiée.') statusNode.textContent = '';
    }, 1800);
  }
}

function printPreorderConfirmation(preorder) {
  if (!validReceipt(preorder)) return;
  const printWindow = window.open('', '_blank', 'width=850,height=900');
  if (!printWindow) {
    window.alert('Votre navigateur a bloqué la fenêtre d’impression. Autorisez les fenêtres temporaires pour imprimer cette confirmation.');
    return;
  }
  printWindow.opener = null;

  const reserved = preorder.status === 'reserved';
  const format = FORMAT_LABELS[preorder.preferred_format] || 'À déterminer';
  const fulfillment = FULFILLMENT_LABELS[preorder.fulfillment_preference] || 'Je déciderai plus tard';
  const generatedAt = new Intl.DateTimeFormat('fr-CA', { dateStyle: 'long', timeStyle: 'short' }).format(new Date());
  const disclosure = printableDisclosure(preorder);

  printWindow.document.open();
  printWindow.document.write(`<!doctype html>
<html lang="fr-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Confirmation de réservation ${escapeHtml(preorder.reservation_reference)}</title>
<style>
@page{size:auto;margin:18mm}*{box-sizing:border-box}body{margin:0;color:#111;font:15px/1.5 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:#fff}.sheet{max-width:760px;margin:0 auto}.brand{font-size:13px;letter-spacing:.12em;text-transform:uppercase}.title{margin:.35rem 0 0;font-size:28px}.subtitle{margin:.25rem 0 1.5rem;color:#444}.badge{display:inline-block;padding:.3rem .65rem;border:1px solid #222;border-radius:999px;font-weight:700}.notice{margin:1.25rem 0;padding:1rem;border:2px solid #222;border-radius:10px}.notice strong{display:block;margin-bottom:.25rem}dl{display:grid;grid-template-columns:minmax(170px,1fr) 2fr;margin:1.25rem 0;border-top:1px solid #bbb}dt,dd{margin:0;padding:.65rem 0;border-bottom:1px solid #ddd}dt{font-weight:700;padding-right:1rem}code{font:700 16px ui-monospace,SFMono-Regular,Menlo,monospace}.fine{font-size:12px;color:#444}dt,dd,code{min-width:0;overflow-wrap:anywhere}@media(max-width:480px){dl{grid-template-columns:minmax(0,1fr)}dt{border-bottom:0;padding-bottom:0}dd{padding-top:.2rem}.title{font-size:22px}}@media print{.notice,dt,dd{break-inside:avoid}}
</style></head><body><main class="sheet">
<div class="brand">SINJIRA™ · Livre I</div>
<h1 class="title">Confirmation de réservation</h1>
<p class="subtitle">La Cendre du Jugement</p>
<span class="badge">${reserved ? 'Réservation active' : 'Réservation annulée'}</span>
<div class="notice"><strong>Aucun paiement et aucune commande.</strong>Cette confirmation atteste uniquement l’état de la réservation dans SINJIRA™ selon la dernière lecture confirmée dans cette page. Elle peut devenir obsolète après une modification dans un autre appareil. Elle ne constitue ni une facture, ni un reçu de paiement, ni une promesse de prix. Pour une expédition physique, les frais de livraison seront à la charge du client. Un ramassage sur place, lorsqu’il sera disponible, ajoutera 0 $ de frais de livraison.</div>
<dl>
<dt>Référence</dt><dd><code>${escapeHtml(preorder.reservation_reference)}</code></dd>
<dt>Roman</dt><dd>${escapeHtml(preorder.product_name || 'SINJIRA™ — Livre I')}</dd>
<dt>Format souhaité</dt><dd>${escapeHtml(format)}</dd>
<dt>Quantité</dt><dd>${Number(preorder.quantity || 1)}</dd>
<dt>Réception souhaitée</dt><dd>${escapeHtml(fulfillment)}</dd>
<dt>État</dt><dd>${reserved ? 'Réservée' : 'Annulée'}</dd>
<dt>Paiement</dt><dd>Aucun paiement — aucun engagement financier</dd>
<dt>Conditions de réservation</dt><dd>${escapeHtml(disclosure)}</dd>
<dt>Réservation créée</dt><dd>${escapeHtml(formatDate(preorder.created_at))}</dd>
<dt>Dernière mise à jour</dt><dd>${escapeHtml(formatDate(preorder.updated_at))}</dd>
</dl>
<p class="fine">Référence indépendante : elle n’est ni un UUID, ni un identifiant technique du compte, ni un numéro de commande. Aucune adresse de livraison, adresse de facturation ou donnée bancaire n’est incluse dans ce document.</p>
<p class="fine">Document généré localement dans votre navigateur le ${escapeHtml(generatedAt)}. SINJIRA™ n’enregistre pas la création, l’impression ou l’enregistrement PDF de cette copie locale.</p>
</main></body></html>`);
  printWindow.document.close();
  printWindow.focus();
  window.setTimeout(() => printWindow.print(), 50);
}

function renderState(nodes, preorder, preserveDraft = false) {
  if (nodes.disclosure) nodes.disclosure.checked = false;
  if (!nodes.state) return;
  receiptSnapshots.delete(nodes.state);
  if (!preorder) {
    nodes.state.hidden = true;
    if (nodes.cancel) nodes.cancel.hidden = true;
    if (nodes.submit) nodes.submit.textContent = 'Réserver ma précommande';
    return;
  }

  const reserved = preorder.status === 'reserved';
  nodes.state.hidden = false;
  nodes.state.dataset.state = reserved ? 'reserved' : 'cancelled';
  const format = FORMAT_LABELS[preorder.preferred_format] || 'À déterminer';
  const fulfillment = FULFILLMENT_LABELS[preorder.fulfillment_preference] || 'Je déciderai plus tard';
  const title = reserved ? 'Précommande réservée' : 'Précommande annulée';
  const payment = preorder.payment_status === 'not_collected' && preorder.financial_commitment === false
    ? 'Aucun paiement — aucun engagement financier'
    : 'État financier à vérifier';
  const reference = preorder.reservation_reference || 'Référence en cours de génération';
  const disclosure = preorder.disclosure_version && preorder.disclosure_acknowledged_at
    ? `${escapeHtml(preorder.disclosure_version)} — confirmé le ${escapeHtml(formatDate(preorder.disclosure_acknowledged_at))}`
    : 'Confirmation non enregistrée pour cette ancienne réservation';

  nodes.state.innerHTML = `
    <strong>${title}</strong>
    <dl>
      <dt>Référence de réservation</dt><dd><code>${escapeHtml(reference)}</code></dd>
      <dt>Roman</dt><dd>${escapeHtml(preorder.product_name || 'SINJIRA™ — Livre I')}</dd>
      <dt>Format souhaité</dt><dd>${escapeHtml(format)}</dd>
      <dt>Quantité</dt><dd>${Number(preorder.quantity || 1)}</dd>
      <dt>Réception souhaitée</dt><dd>${escapeHtml(fulfillment)}</dd>
      <dt>État</dt><dd>${reserved ? 'Réservée' : 'Annulée'}</dd>
      <dt>Paiement</dt><dd>${payment}</dd>
      <dt>Conditions de réservation</dt><dd>${disclosure}</dd>
      <dt>Réservation créée</dt><dd>${escapeHtml(formatDate(preorder.created_at))}</dd>
      <dt>Dernière mise à jour</dt><dd>${escapeHtml(formatDate(preorder.updated_at))}</dd>
    </dl>
    <div class="sinjira-preorder-actions">
      <button class="btn btn-secondary" data-preorder-copy type="button">Copier la référence</button>
      <button class="btn btn-secondary" data-preorder-print type="button">Imprimer / enregistrer en PDF</button>
      <span class="sr-only" data-preorder-copy-status role="status" aria-live="polite"></span>
    </div>
    <p><small>Cette référence identifie seulement votre réservation SINJIRA™. Elle n’est ni un numéro de commande ni un identifiant technique de votre compte. Copier la référence et générer la confirmation imprimable se font uniquement dans votre navigateur.</small></p>`;

  const copyButton = nodes.state.querySelector('[data-preorder-copy]');
  const copyStatus = nodes.state.querySelector('[data-preorder-copy-status]');
  copyButton?.addEventListener('click', () => copyReservationReference(preorder.reservation_reference, copyButton, copyStatus));
  receiptSnapshots.set(nodes.state,preorder);
  const print = nodes.state.querySelector('[data-preorder-print]');
  if (print) {
    print.disabled = !validReceipt(preorder);
    print.addEventListener('click', () => {
      const root = nodes.state.closest('[data-preorder-root]');
      if (!root || receiptBlocked(root) || !validReceipt(preorder) || receiptSnapshots.get(nodes.state) !== preorder) {
        setStatus(nodes.status,'Confirmation non disponible : vérifiez l’état de votre réservation avant d’imprimer.','info');
        return;
      }
      printPreorderConfirmation(preorder);
    });
  }
  if (!validReceipt(preorder)) {
    const note = document.createElement('p');
    note.textContent = 'Confirmation imprimable indisponible : les renseignements de réservation doivent être vérifiés.';
    nodes.state.appendChild(note);
  }

  if (!preserveDraft) {
    if (nodes.format) nodes.format.value = preorder.preferred_format || 'undecided';
    if (nodes.quantity) nodes.quantity.value = String(preorder.quantity || 1);
    if (nodes.contact) nodes.contact.checked = preorder.contact_when_sales_open !== false;
  }
  if (nodes.cancel) nodes.cancel.hidden = !reserved;
  if (nodes.submit) nodes.submit.textContent = reserved ? 'Mettre à jour ma précommande' : 'Réactiver ma précommande';
}

async function refreshRoot(root, user = null, preserveDraft = false) {
  const nodes = rootNodes(root);
  const currentUser = user || await getCurrentUser();

  if (!currentUser) {
    readyRoots.delete(root);
    if (nodes.auth) nodes.auth.hidden = false;
    if (nodes.login) nodes.login.href = loginHref();
    if (nodes.form) nodes.form.hidden = true;
    if (nodes.state) { nodes.state.hidden = true; receiptSnapshots.delete(nodes.state); }
    if (nodes.cancel) nodes.cancel.hidden = true;
    syncReservationActions();
    return;
  }

  readyRoots.delete(root);
  syncReservationActions();
  const preorder = await readPreorder();
  renderState(nodes, preorder, preserveDraft);
  if (nodes.auth) nodes.auth.hidden = true;
  if (nodes.form) nodes.form.hidden = false;
  readyRoots.add(root);
  syncReservationActions();
}

async function refreshAll(user = null, preserveDraft = false) {
  for (const root of roots) await refreshRoot(root, user, preserveDraft);
}

// La confirmation imprimable doit refléter la préférence enregistrée.
// Conserver les champs de réservation, mais redemander le consentement.
window.addEventListener('sinjira:preorder-preference-updated', async () => {
  if (!roots.length || reservationUncertain || reservationRefreshing) return;
  reservationRefreshing = true;
  syncReservationActions();
  try {
    await refreshAll(null, true);
    for (const root of roots) setStatus(rootNodes(root).status,
      'Confirmation actualisée. Vos choix de réservation sont conservés; confirmez à nouveau les conditions avant de les enregistrer.', 'info');
  } catch {
    reservationUncertain = true;
    for (const root of roots) setStatus(rootNodes(root).status,
      'Confirmation de réservation non actualisée. Rechargez la page avant de poursuivre ou d’imprimer.', 'error');
  } finally {
    reservationRefreshing = false;
    syncReservationActions();
  }
});

function announcePreorderUpdate() {
  window.dispatchEvent(new CustomEvent('sinjira:preorder-updated'));
}

async function reserve(root, event) {
  event.preventDefault();
  const nodes = rootNodes(root);
  if (!canChangeReservation(root, nodes)) return;
  const quantity = Number(nodes.quantity?.value || 1);
  const preferredFormat = String(nodes.format?.value || 'undecided');
  const contactWhenSalesOpen = nodes.contact?.checked !== false;

  if (!Number.isInteger(quantity) || quantity < 1 || quantity > 5) {
    setStatus(nodes.status, 'Choisissez une quantité entre 1 et 5.', 'error');
    return;
  }

  if (!Object.prototype.hasOwnProperty.call(FORMAT_LABELS, preferredFormat)) {
    setStatus(nodes.status, 'Choisissez un format valide.', 'error');
    return;
  }

  if (!nodes.disclosure?.checked) {
    setStatus(nodes.status, 'Confirmez d’abord que vous avez compris les conditions de cette réservation sans paiement, y compris les frais de livraison à votre charge.', 'error');
    nodes.disclosure?.focus();
    return;
  }

  const finish = beginPreorderOperation('reservation');
  if (!finish) return;
  const release = lockReservation();
  let confirmed = false;
  setStatus(nodes.status, 'Réservation en cours…','info');
  try {
    const { error } = await getSupabase().rpc('product_preorder_reserve_confirmed', {
      p_product_slug: PRODUCT_SLUG,
      p_preferred_format: preferredFormat,
      p_quantity: quantity,
      p_contact_when_sales_open: contactWhenSalesOpen,
      p_disclosure_version: DISCLOSURE_VERSION,
      p_disclosure_acknowledged: true
    });
    if (error !== null) throw error || Error('RESERVATION_UNCONFIRMED');
    confirmed = true;
    await refreshAll();
    announcePreorderUpdate();
    setStatus(nodes.status, 'Votre précommande est réservée. Aucun paiement n’a été prélevé; toute future commande devra être confirmée séparément.', 'success');
  } catch (error) {
    const disclosureRequired = !confirmed && String(error?.message || '').includes('PREORDER_DISCLOSURE_REQUIRED');
    reservationUncertain = !disclosureRequired;
    setStatus(nodes.status, confirmed
      ? 'Réservation confirmée, mais actualisation impossible. Rechargez la page avant toute nouvelle opération.'
      : disclosureRequired
        ? 'La réservation exige la confirmation du texte de transparence actuel. Relisez l’avertissement et confirmez-le avant de continuer.'
        : 'Réservation non confirmée. Votre saisie est conservée; rechargez la page pour vérifier son état avant de réessayer.', 'error');
  } finally {
    release();
    finish(reservationUncertain);
    syncReservationActions();
  }
}

async function cancel(root) {
  const nodes = rootNodes(root);
  if (!canChangeReservation(root, nodes) || nodes.cancel?.hidden) return;
  if (!confirm('Annuler votre réservation de précommande du Livre I ? Aucun paiement n’a été prélevé.')) return;
  if (!canChangeReservation(root, nodes)) return;
  const finish = beginPreorderOperation('reservation');
  if (!finish) return;
  const release = lockReservation();
  let confirmed = false;
  setStatus(nodes.status, 'Annulation en cours…','info');
  try {
    const { data, error } = await getSupabase().rpc('product_preorder_cancel', {
      p_product_slug: PRODUCT_SLUG
    });
    if (error !== null || typeof data !== 'boolean') throw error || Error('CANCELLATION_UNCONFIRMED');
    confirmed = true;
    await refreshAll();
    announcePreorderUpdate();
    setStatus(nodes.status, data ? 'Votre précommande a été annulée.' : 'Aucune précommande active à annuler.', data ? 'success' : 'info');
  } catch {
    reservationUncertain = true;
    setStatus(nodes.status, confirmed
      ? 'Annulation confirmée, mais actualisation impossible. Rechargez la page avant toute nouvelle opération.'
      : 'Annulation non confirmée. Rechargez la page pour vérifier votre réservation avant de réessayer.', 'error');
  } finally {
    release();
    finish(reservationUncertain);
    syncReservationActions();
  }
}

if (roots.length) {
  if (!isSinjiraBackendConfigured()) {
    for (const root of roots) {
      const nodes = rootNodes(root);
      if (nodes.form) nodes.form.hidden = true;
      setStatus(nodes.status, 'Le service de précommande SINJIRA™ est temporairement indisponible.', 'error');
    }
  } else {
    const user = await getCurrentUser();
    for (const root of roots) {
      const nodes = rootNodes(root);
      nodes.form?.addEventListener('submit', event => reserve(root, event));
      nodes.cancel?.addEventListener('click', () => cancel(root));
    }
    try {
      await refreshAll(user);
      syncReservationActions();
    } catch (error) {
      console.error('[SINJIRA preorder load]', error);
      for (const root of roots) setStatus(rootNodes(root).status, error?.message || 'Impossible de charger votre précommande.', 'error');
    }
  }
}
