// Coordination locale à la page. Aucun identifiant, stockage ou appel réseau.
let active = null;
let uncertain = false;
export function preorderOperationState() {
  return { kind: active, uncertain };
}
function publish() {
  for (const notice of document.querySelectorAll('[data-preorder-coordination]')) {
    notice.hidden = !active && !uncertain;
    notice.textContent = uncertain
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
    publish();
  };
}
