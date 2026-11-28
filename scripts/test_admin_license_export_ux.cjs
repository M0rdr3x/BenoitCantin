const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../assets/js/v24-admin-licenses.js'),'utf8').replace(/^import[^\n]+\n/,'');
async function fixture({allowed=true}={}){
 const fields=[{name:'product_slug',value:'fixture'},{name:'batch_code',value:'FIXTURE'},{name:'quantity',value:'2'},{}];
 const handlers={},status={focus(){}},check={},out={value:''},note={},download={addEventListener(n,f){handlers.download=f}};
 const form={elements:fields,setAttribute(){},addEventListener(n,f){handlers[n]=f}};
 const nodes={'[data-admin-license-form]':form,'[data-admin-license-status]':status,'[data-admin-license-check]':check,'[data-admin-license-output]':out,'[data-admin-license-download]':download,'[data-admin-license-export-note]':note};
 const calls=[];let resolve,accept=true;
 await vm.runInNewContext('(async()=>{'+source+'})()',{
 document:{querySelector:s=>nodes[s]},requireUser:async()=>({}),getSupabase:()=>({functions:{invoke:async(name,{body})=>{
 assert.equal(name,'admin-license-codes');
 if(body.action==='health')return {data:{ok:allowed}};
 calls.push(body);return new Promise(r=>resolve=r);
 }}}),setStatus(n,m,k){n.textContent=m;n.kind=k},confirm:()=>accept,FormData:class{constructor(f){this.f=f}get(n){return this.f.elements.find(x=>x.name===n&&!x.disabled)?.value}}
 });
 return {fields,status,out,download,calls,submit:()=>handlers.submit({preventDefault(){}}),complete:v=>resolve(v),setAccept:v=>accept=v};
}
(async()=>{
 const a=await fixture();assert.equal(a.fields[0].disabled,false);
 const pending=a.submit();assert.equal(a.fields[0].disabled,true);await a.submit();assert.equal(a.calls.length,1);
 a.complete({data:{ok:true,batch:{batch_code:'FIXTURE'},codes:['FAKE-A','FAKE-B']}});await pending;
 assert.match(a.out.value,/FAKE-A/);assert.equal(a.download.disabled,false);assert.equal(a.fields[0].disabled,false);
 a.setAccept(false);await a.submit();assert.equal(a.calls.length,1);
 a.setAccept(true);const second=a.submit();a.complete({error:Error('network')});await second;
 assert.equal(a.fields[0].disabled,true);assert.match(a.out.value,/FAKE-A/);assert.equal(a.download.disabled,false);
 await a.submit();assert.equal(a.calls.length,2);
 const b=await fixture({allowed:false});assert.equal(b.fields[0].disabled,true);await b.submit();assert.equal(b.calls.length,0);
 console.log('OK licences: autorisation, doublon, conservation de l’export et résultat incertain.');
})().catch(e=>{console.error(e);process.exitCode=1});
