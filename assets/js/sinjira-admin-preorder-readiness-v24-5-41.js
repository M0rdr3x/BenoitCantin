import { getSupabase, escapeHtml, friendlyBackendMessage } from './sinjira-supabase.js';

const s = getSupabase();
const PRODUCT_SLUG = 'sinjira-livre-01-la-cendre-du-jugement';
let authorized=false, busy=false;

function statusNode() { return document.querySelector('[data-readiness-status]'); }
function setStatus(message, kind = '') {
  const node = statusNode();
  if (!node) return;
  node.hidden = false;
  node.textContent = message;
  node.dataset.kind = kind;
}
function yesNo(value) { return value ? 'Prêt' : 'À compléter'; }
function locked(value) { return value === false ? 'désactivé' : value === true ? 'ERREUR — activé' : 'Non vérifié'; }
function validChecklist(data) {
  const flags=['ready_for_future_manual_opening','commercial_plan_published','paper_price_published','digital_price_published','release_date_published','terms_ready','availability_ready','shipping_estimate_ready','pickup_ready','tax_estimate_ready','paper_fulfillment_ready','sales_enabled','checkout_enabled','payment_enabled','external_fulfillment_enabled','auto_conversion_allowed','external_carrier_api_enabled','external_shipping_purchase_enabled','shipping_customer_pays','taxes_calculated_by_sinjira'];
  const counts=['published_shipping_zones','published_pickup_points','published_tax_profiles','pickup_shipping_charge_cents'];
  return !!data && typeof data==='object' && data.product_slug===PRODUCT_SLUG && flags.every(k=>typeof data[k]==='boolean') && counts.every(k=>Number.isSafeInteger(data[k])&&data[k]>=0) && Array.isArray(data.blockers) && data.blockers.every(v=>typeof v==='string');
}
function clearChecklist(message){
  document.querySelector('[data-readiness-title]').textContent='État non vérifié';
  document.querySelector('[data-readiness-summary]').textContent=message;
  document.querySelector('[data-readiness-grid]').replaceChildren();
  document.querySelector('[data-readiness-blockers]').textContent='Blocages non vérifiés.';
  document.querySelector('[data-readiness-locks]').textContent='Verrous non vérifiés.';
}
function item(label, ready, detail = '') {
  return `<div class="readiness-item"><span>${escapeHtml(label)}</span><strong>${escapeHtml(yesNo(Boolean(ready)))}</strong>${detail ? `<small>${escapeHtml(detail)}</small>` : ''}</div>`;
}
async function requireAdminAal2() {
  const { data: { user }, error } = await s.auth.getUser();
  if (error || !user) throw new Error('AUTH_REQUIRED');
  const { data: isAdmin, error: adminError } = await s.rpc('is_sinjira_admin', { p_user_id: user.id });
  if (adminError || !isAdmin) throw new Error('ADMIN_REQUIRED');
  const { data: aal, error: aalError } = await s.auth.mfa.getAuthenticatorAssuranceLevel();
  if (aalError) throw aalError;
  if (aal?.currentLevel !== 'aal2') throw new Error('MFA_REQUIRED');
}
function render(data) {
  const locksOk=['sales_enabled','checkout_enabled','payment_enabled','external_fulfillment_enabled','auto_conversion_allowed','external_carrier_api_enabled','external_shipping_purchase_enabled','taxes_calculated_by_sinjira'].every(k=>data[k]===false) && data.shipping_customer_pays===true && data.pickup_shipping_charge_cents===0;
  const ready = data?.ready_for_future_manual_opening === true && locksOk && data.blockers.length===0;
  const title = document.querySelector('[data-readiness-title]');
  const summary = document.querySelector('[data-readiness-summary]');
  if (title) title.textContent = ready ? 'Préparation complète — ouverture toujours manuelle' : 'Préparation incomplète';
  if (summary) summary.textContent = ready
    ? 'Les prérequis préparatoires sont présents. Vente, checkout et paiement restent néanmoins interdits tant qu’une décision humaine séparée n’est pas prise.'
    : 'Un ou plusieurs prérequis doivent encore être complétés avant même d’envisager une future ouverture manuelle.';

  const grid = document.querySelector('[data-readiness-grid]');
  if (grid) grid.innerHTML = [
    item('Fiche commerciale publiée', data?.commercial_plan_published),
    item('Prix papier publié', data?.paper_price_published),
    item('Prix numérique publié', data?.digital_price_published),
    item('Date de sortie publiée', data?.release_date_published),
    item('Conditions prêtes', data?.terms_ready),
    item('Disponibilité / production prête', data?.availability_ready),
    item('Estimation livraison prête', data?.shipping_estimate_ready, `${Number(data?.published_shipping_zones || 0)} zone(s)`),
    item('Ramassage prêt', data?.pickup_ready, `${Number(data?.published_pickup_points || 0)} point(s)`),
    item('Fiscalité indicative prête', data?.tax_estimate_ready, `${Number(data?.published_tax_profiles || 0)} profil(s)`),
    item('Réception papier prête', data?.paper_fulfillment_ready)
  ].join('');

  const blockers = document.querySelector('[data-readiness-blockers]');
  const rows = Array.isArray(data?.blockers) ? data.blockers.filter(Boolean) : [];
  if (blockers) blockers.innerHTML = rows.length
    ? `<ul class="readiness-blockers">${rows.map((value) => `<li>${escapeHtml(value)}</li>`).join('')}</ul>`
    : ready ? '<p class="readiness-ok">Aucun blocage préparatoire détecté. Une autorisation humaine séparée demeure obligatoire avant toute ouverture.</p>' : '<p>Préparation non confirmée. Vérifiez les indicateurs et les verrous.</p>';

  const locks = document.querySelector('[data-readiness-locks]');
  if (locks) locks.innerHTML = [
    ['Ventes', locked(data?.sales_enabled)],
    ['Checkout', locked(data?.checkout_enabled)],
    ['Paiement', locked(data?.payment_enabled)],
    ['Livraison externe', locked(data?.external_fulfillment_enabled)],
    ['Conversion automatique', locked(data?.auto_conversion_allowed)],
    ['API transporteur', locked(data?.external_carrier_api_enabled)],
    ['Achat livraison externe', locked(data?.external_shipping_purchase_enabled)],
    ['Frais livraison', data?.shipping_customer_pays === true ? 'à la charge du client' : 'ERREUR'],
    ['Ramassage — frais livraison', data?.pickup_shipping_charge_cents === 0 ? '0 $' : 'ERREUR'],
    ['Taxes calculées par SINJIRA', data?.taxes_calculated_by_sinjira === false ? 'non' : 'ERREUR']
  ].map(([label, value]) => `<div><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`).join('');
  return locksOk;
}
async function load() {
  const button = document.querySelector('[data-readiness-refresh]');
  if (!authorized || busy) return;
  busy=true;
  if (button) button.disabled = true;
  const grid=document.querySelector('[data-readiness-grid]');
  grid?.setAttribute('aria-busy','true');
  clearChecklist('Actualisation en cours…');
  setStatus('Vérification de la checklist…','info');
  try {
    await requireAdminAal2();
    const { data, error } = await s.rpc('admin_preorder_sale_readiness', { p_product_slug: PRODUCT_SLUG });
    if (error) throw error;
    if (!validChecklist(data)) throw Error('INVALID_CHECKLIST');
    const locksOk=render(data);
    setStatus(locksOk?'Checklist actualisée. Verrous commerciaux vérifiés; aucune activation autorisée.':'Attention : un ou plusieurs verrous ne correspondent pas à l’état obligatoire. Vérification administrative requise.',locksOk?'success':'error');
  } catch (error) {
    clearChecklist('Impossible de confirmer les prérequis. Actualisez pour réessayer.');
    if(['AUTH_REQUIRED','ADMIN_REQUIRED','MFA_REQUIRED'].includes(error?.message)) authorized=false;
    setStatus('Checklist indisponible. Aucun état prêt ou verrou désactivé ne peut être confirmé.','error');
  } finally {
    busy=false;
    grid?.setAttribute('aria-busy','false');
    if (button) button.disabled = !authorized;
  }
}
async function init() {
  document.querySelector('[data-readiness-refresh]')?.addEventListener('click', load);
  try {
    await requireAdminAal2();
    authorized=true;
    await load();
  } catch (error) {
    if (error?.message === 'AUTH_REQUIRED') location.replace('/compte/connexion.html?next=/admin/sinjira/precommandes-readiness.html');
    else if (error?.message === 'ADMIN_REQUIRED') location.replace('/compte/index.html');
    else if (error?.message === 'MFA_REQUIRED') location.replace(`/compte/mfa.html?security=1&next=${encodeURIComponent('/admin/sinjira/precommandes-readiness.html')}`);
    else setStatus(friendlyBackendMessage(error?.message, 'Impossible de vérifier l’accès administrateur.'), 'error');
    clearChecklist('Accès administrateur non confirmé.');
    document.querySelector('[data-readiness-grid]')?.setAttribute('aria-busy','false');
  }
}

init();
