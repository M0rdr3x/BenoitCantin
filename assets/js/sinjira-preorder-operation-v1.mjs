// Coordination locale et avis inter-onglets. Aucun identifiant, stockage ou appel réseau.
let active = null;
let uncertain = false;
let externalChange = false;
let channel = null;
try {
  if (typeof BroadcastChannel === 'function') {
    channel = new BroadcastChannel('sinjira-preorder-change-v1');
    channel.addEventListener('message', event => {
      if (event.data !== 'change-possible') return;
      externalChange = true;
      uncertain = true;
      publish();
    });
  }
} catch { /* Le verrou de la page reste disponible sans BroadcastChannel. */ }
export function preorderOperationState() {
  return { kind: active, uncertain };
}
function publish() {
  for (const notice of document.querySelectorAll('[data-preorder-coordination]')) {
    notice.hidden = !active && !uncertain;
    notice.textContent = externalChange
      ? 'État à vérifier : une modification est possible dans un autre onglet. Vos choix restent affichés. Rechargez la page avant toute opération ou impression.'
      : uncertain
      ? 'État à vérifier : rechargez la page avant toute nouvelle réservation ou modification de réception.'
      : active ? 'Une opération de réservation ou de réception est en cours. Attendez sa confirmation.' : '';
  }
  window.dispatchEvent(new Event('sinjira:preorder-operation-state'));
}
export function beginPreorderOperation(kind) {
  if (active || uncertain || !['reservation','preference'].includes(kind)) return null;
  active = kind;
  publish();
  let released = false;
  return (unconfirmed = false) => {
    if (released) return;
    released = true;
    uncertain ||= unconfirmed === true;
    active = null;
    // Même une réponse perdue peut correspondre à une modification serveur.
    try { channel?.postMessage('change-possible'); } catch {}
    publish();
  };
}
