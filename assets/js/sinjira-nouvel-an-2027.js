(()=>{
  'use strict';
  const root=document.getElementById('sinjira-nouvel-an');
  if(!root)return;
  const target=Date.parse('2027-01-01T05:00:00Z');
  const cells=['days','hours','minutes','seconds'].map(k=>root.querySelector('[data-ny="'+k+'"]'));
  const status=root.querySelector('[data-ny-status]');
  if(cells.some(x=>!x)||!status)return;
  const pending='En attente de validation officielle du PDF. Aucun téléchargement disponible.';
  const reached='La date cible est atteinte. Le PDF reste en attente de validation officielle. Aucun téléchargement disponible.';
  let timer;
  function tick(){
    const s=Math.max(0,Math.ceil((target-Date.now())/1000));
    [Math.floor(s/86400),Math.floor(s/3600)%24,Math.floor(s/60)%60,s%60].forEach((n,i)=>{
      const value=String(n).padStart(2,'0');
      if(cells[i].textContent!==value)cells[i].textContent=value;
    });
    const message=s===0?reached:pending;
    if(status.textContent!==message)status.textContent=message;
    if(s===0&&timer!==undefined){clearInterval(timer);timer=undefined;}
    else if(s>0&&timer===undefined){timer=setInterval(tick,1000);}
  }
  tick();
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)tick()});
})();
