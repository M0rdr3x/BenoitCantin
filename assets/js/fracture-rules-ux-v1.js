/* Impression locale du manuel; aucun accès à une session ou au réseau. */
(function(){
  'use strict';
  var button=document.querySelector('[data-fracture-print]');
  if(!button||typeof window.print!=='function')return;
  button.addEventListener('click',function(){window.print();});
  button.hidden=false;
}());
