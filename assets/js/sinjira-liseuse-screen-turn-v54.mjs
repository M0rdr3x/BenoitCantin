/* SINJIRA V54 — navigation par écrans visibles sans conserver le texte privé.
 * Le PDF continue à définir le numéro de page; le défilement intrapage
 * reste suivi par le ratio V31 existant, y compris lorsque l'écran change.
 */
export function planReaderScreenTurn({direction,mode,scrollTop,scrollHeight,clientHeight}={}){
  const stepDirection=direction===1?1:direction===-1?-1:0;
  if(!stepDirection)return {kind:'none'};
  const nextPage={kind:'page',delta:stepDirection,end:stepDirection<0};
  if(mode!=='texte')return {...nextPage,end:false};

  const viewport=Number(clientHeight);
  const height=Number(scrollHeight);
  const current=Number(scrollTop);
  if(!Number.isFinite(viewport)||viewport<=0||
     !Number.isFinite(height)||!Number.isFinite(current))return nextPage;

  const max=Math.max(0,height-viewport);
  const top=Math.max(0,Math.min(max,current));
  if(max<=2)return nextPage;
  const stride=Math.max(1,Math.floor(viewport*.88));

  // Quelques pixels de tolérance évitent de bloquer le passage aux pages
  // PDF suivantes/précédentes sur les navigateurs à défilement fractionnaire.
  if(stepDirection>0&&top<max-2){
    return {kind:'scroll',top:Math.min(max,top+stride)};
  }
  if(stepDirection<0&&top>2){
    return {kind:'scroll',top:Math.max(0,top-stride)};
  }
  return nextPage;
}

/** Indique si une commande peut avancer/reculer dans la page ou le livre.
 * Ne reçoit aucun texte privé, seulement des dimensions et les numéros PDF. */
export function canTurnReaderScreen({direction,mode,scrollTop,scrollHeight,clientHeight,page,totalPages}={}){
  const plan=planReaderScreenTurn({direction,mode,scrollTop,scrollHeight,clientHeight});
  if(plan.kind==='scroll')return true;
  if(plan.kind!=='page')return false;
  const current=Number(page),total=Number(totalPages);
  return Number.isInteger(current)&&Number.isInteger(total)&&
    total>=1&&current>=1&&current<=total&&
    current+plan.delta>=1&&current+plan.delta<=total;
}

/** Raccourcis du lecteur : préserver le déplacement horizontal d'un PDF
 * agrandi et la sélection de texte. Aucun contenu transmis au planificateur. */
export function readerKeyboardTurnDirection({key,mode,scrollWidth,clientWidth,hasSelection}={}){
  if(hasSelection)return 0;
  if(key==='PageDown')return 1;
  if(key==='PageUp')return -1;
  if(key!=='ArrowLeft'&&key!=='ArrowRight')return 0;
  if(mode==='page'&&scrollWidth>clientWidth+8)return 0;
  return key==='ArrowRight'?1:-1;
}
