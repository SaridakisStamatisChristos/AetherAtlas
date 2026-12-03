const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=atlas-session]').content;
let lab=null,revision=null,undo=[],redo=[],busy=false,searchResult=null,pixel=null,mode='control',draft=[],rings=[],regionId=null,scanId=null,previewUrl=null;
const clone=x=>JSON.parse(JSON.stringify(x));
const pretty=x=>JSON.stringify(x,null,2);
const status=(s,error=false)=>{$('h-status').textContent=String(s);$('h-status').classList.toggle('error',error);};
const val=id=>$(id).value;
const num=id=>{if(val(id).trim()==='')throw Error('Missing numeric value: '+id);const n=Number(val(id));if(!Number.isFinite(n))throw Error('Invalid number: '+id);return n;};
const str=id=>{const v=val(id).trim();if(!v)throw Error('Required: '+id);return v;};
const scan=()=>lab?.scans.find(s=>s.id===scanId);
async function api(url,method='GET',body){
 const res=await fetch(url,{method,headers:{'X-Atlas-Session':token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
 if(!res.ok){let detail;try{detail=(await res.json()).detail;}catch{detail=res.statusText;}throw Error(typeof detail==='string'?detail:JSON.stringify(detail));}
 return res;
}
const json=async(url,method='GET',body)=>await(await api(url,method,body)).json();
function options(el,items,selected,empty=null){
 el.replaceChildren();
 if(empty!==null){const o=document.createElement('option');o.value='';o.textContent=empty;el.append(o);}
 for(const item of items){const o=document.createElement('option');o.value=item.id;o.textContent=item.title||item.label||item.id;el.append(o);}
 if(selected!==undefined&&[...el.options].some(o=>o.value===selected))el.value=selected;
}
function action(id,fn){
 $(id).onclick=async()=>{if(busy)return;busy=true;try{await fn();}catch(e){status(e.message,true);}finally{busy=false;}};
}
function apply(data,{keepRegion=false}={}){
 lab=data.lab;revision=data.revision;
 $('h-empty').hidden=true;$('h-main').hidden=false;
 $('h-title').textContent=lab.title;$('h-coverage').textContent=lab.coverage_note;
 $('h-counts').textContent=lab.sources.length+' sources\n'+lab.places.length+' places\n'+lab.assertions.length+' assertions\n'+lab.scans.length+' reference scans';
 $('h-json').value=pretty(lab);
 $('h-undo').disabled=!undo.length;$('h-redo').disabled=!redo.length;
 for(const id of ['h-scan-source','h-control-source'])options($(id),lab.sources,val(id));
 options($('h-scan'),lab.scans,scanId||undefined,'Select a scan');
 scanId=val('h-scan')||null;
 if(!keepRegion){regionId=null;rings=[];draft=[];}
 syncScan();
 $('h-resolution-list').replaceChildren();
 for(const r of lab.resolutions){const p=document.createElement('p');p.className='muted';p.textContent=r.id+' · '+r.place_id+'/'+r.alias_id+' · '+r.rationale;$('h-resolution-list').append(p);}
 // A new revision invalidates stale query/search output and comparison.
 searchResult=null;$('h-candidates').replaceChildren();$('h-candidate').replaceChildren();
 $('h-results').replaceChildren();$('h-audit-output').textContent='';$('h-fit-output').textContent='';
 if(previewUrl){URL.revokeObjectURL(previewUrl);previewUrl=null;}$('h-comparison').hidden=true;
}
async function load(reset=true){
 const d=await json('/api/history');
 if(reset){undo=[];redo=[];regionId=null;scanId=null;}
 if(!d.exists){$('h-empty').hidden=false;$('h-main').hidden=true;status('No lab yet. Create one or migrate explicit historical records.');return;}
 apply(d);if(!$('h-query').value||reset){
  $('h-query').value=pretty(lab.id==='athens-1896-v1'?{date:{earliest:{year:1896,month:4,day:6,calendar:'gregorian',original:'6 April 1896'},latest:{year:1896,month:4,day:15,calendar:'gregorian',original:'15 April 1896'}},bounds:[21.5,36.8,25.5,39.4]}:{});
 }status('Loaded lab revision '+revision.slice(0,12)+' · film unchanged');
}
async function commit(doc,keepRegion=false){
 const before=clone(lab);const d=await json('/api/history','PUT',{lab:doc,revision});
 undo.push(before);if(undo.length>24)undo.shift();redo=[];apply(d,{keepRegion});
 status('Saved and validated · '+revision.slice(0,12));
}
action('h-init',async()=>{const d=await json('/api/history/init','POST',{migrate:false});apply(d);$('h-query').value='{}';status('Empty lab created.');});
action('h-migrate',async()=>{const d=await json('/api/history/init','POST',{migrate:true});apply(d);$('h-query').value='{}';status('Migrated explicit v1 records without changing the film.');});
action('h-reload',()=>load());
action('h-save',()=>commit(JSON.parse(val('h-json'))));
action('h-undo',async()=>{if(!undo.length)return;const d=await json('/api/history','PUT',{lab:undo[undo.length-1],revision});redo.push(clone(lab));undo.pop();apply(d);status('Undo saved.');});
action('h-redo',async()=>{if(!redo.length)return;const d=await json('/api/history','PUT',{lab:redo[redo.length-1],revision});undo.push(clone(lab));redo.pop();apply(d);status('Redo saved.');});
function query(){return JSON.parse(val('h-query')||'{}');}
function node(tag,txt,cls){const e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;if(cls)e.className=cls;return e;}
function showReport(report){
 const dest=$('h-results');dest.replaceChildren();
 for(const group of report.views){
  const card=node('article',undefined,'account');card.append(node('h3',group.view.title),node('p',group.view.notes,'muted'));
  for(const row of group.claims){
   const a=row.assertion,part=node('div',undefined,'claim'+(a.dispute_group?' disputed':''));
   const object=a.literal??(row.object?.record.title||row.object?.record.label||a.object_id);
   part.append(node('strong',a.relation+' · '+object),node('small',row.date_match.toUpperCase()+' date / '+row.spatial_match+' region · '+a.status+' · '+a.confidence));
   part.append(node('small','Claim sources: '+(a.source_ids.join(', ')||'MISSING EVIDENCE')));
   if(a.notes)part.append(node('small',a.notes));
   for(const s of row.sources)part.append(node('small',s.id+' · '+s.title+' · '+s.locator));
   card.append(part);
  }dest.append(card);
 }
 if(!report.views.length)dest.append(node('p','No matching claims. Absence of records is not historical absence.','muted'));
}
action('h-query-run',async()=>{const r=await json('/api/history/query','POST',{query:query(),revision});showReport(r);status(r.claim_count+' attributed claims; no automatic truth labels.');});
action('h-audit',async()=>{const a=await json('/api/history/audit?'+new URLSearchParams({revision}));$('h-audit-output').textContent=pretty(a);status('Source audit · '+a.issues.length+' explicit gaps · '+a.region_overlap_warnings.length+' overlap warnings');});
async function renderComparison(format){
 const res=await api('/api/history/view','POST',{query:query(),revision,format});
 const blob=await res.blob(),url=URL.createObjectURL(blob);
 if(format==='png'){if(previewUrl)URL.revokeObjectURL(previewUrl);previewUrl=url;$('h-comparison').src=url;$('h-comparison').hidden=false;}
 else{const a=document.createElement('a');a.href=url;a.download='history-comparison.svg';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);}
 status('Rendered actual source comparison via Atlas.');
}
action('h-render',()=>renderComparison('png'));action('h-svg',()=>renderComparison('svg'));
action('h-search',async()=>{
 const q={name:str('h-search-name')};if(val('h-search-language').trim())q.language=val('h-search-language').trim();
 if($('h-search-filter').checked){const filters=query();if(filters.date)q.date=filters.date;if(filters.bounds)q.bounds=filters.bounds;}
 searchResult=await json('/api/history/search','POST',{query:q,revision});
 $('h-candidates').replaceChildren();const items=[];
 for(let i=0;i<searchResult.candidates.length;i++){
  const c=searchResult.candidates[i],row=node('div',undefined,'candidate');
  row.append(node('strong',c.name+' · '+c.place_id+'/'+c.alias_id),node('small',c.language+' · '+c.date_match+' · '+c.spatial_match),
   node('small',(c.coordinates?c.coordinates.join(', '):'Location unknown')+' · '+c.source_ids.join(', ')));
  $('h-candidates').append(row);items.push({id:String(i),label:c.place_id+' / '+c.name+' / '+c.date_match});
 }
 options($('h-candidate'),items,undefined,'Choose explicitly');
 status(searchResult.candidates.length+' candidates · '+(searchResult.ambiguous?'ambiguous':'unresolved')+' · no automatic merge');
});
action('h-confirm',async()=>{
 if(!searchResult||val('h-candidate')==='')throw Error('Search and deliberately choose a candidate first');
 const c=searchResult.candidates[Number(val('h-candidate'))];
 const d=await json('/api/history/confirm','POST',{query:searchResult.query,place_id:c.place_id,alias_id:c.alias_id,
  candidate_sha256:searchResult.candidate_sha256,rationale:str('h-rationale'),id:str('h-resolution-id'),revision});
 undo=[];redo=[];apply(d);status('Identity confirmation appended to audit. No entities merged.');
});
function fileBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onerror=()=>reject(Error('File read failed'));reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.readAsDataURL(file);});}
action('h-upload',async()=>{
 const file=$('h-scan-file').files[0];if(!file||file.size>6*1024*1024)throw Error('Select local scan up to 6 MiB; use CLI for larger originals');
 if(!$('h-rights-confirm').checked)throw Error('Explicit rights attestation required');
 const before=clone(lab),id=str('h-scan-id');
 const d=await json('/api/history/scan','POST',{base64:await fileBase64(file),id,title:str('h-scan-title'),source_id:str('h-scan-source'),
  rights_attestation:str('h-rights'),rights_confirmed:true,revision});
 undo.push(before);redo=[];scanId=id;apply(d);status('Original scan imported and hashed.');
});
const NS='http://www.w3.org/2000/svg';
function svg(tag,attrs){const el=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));return el;}
function regionPath(rs){return rs.map(r=>r.map((v,i)=>(i?'L':'M')+v.join(' ')).join('')+'Z').join('');}
function draw(){
 const stage=$('h-scan-stage'),s=scan();
 if(!s){stage.replaceChildren();stage.setAttribute('viewBox','0 0 640 360');stage.append(svg('rect',{width:640,height:360,fill:'#e1dfd7'}));return;}
 stage.setAttribute('viewBox','0 0 '+s.width+' '+s.height);
 const href='/api/history/scan/'+encodeURIComponent(s.id)+'?'+new URLSearchParams({revision});let image=stage.querySelector('image');
 if(!image||image.getAttribute('href')!==href){image=svg('image',{href,x:0,y:0,width:s.width,height:s.height,preserveAspectRatio:'none'});stage.replaceChildren(image);}
 else for(const child of [...stage.children])if(child!==image)child.remove();
 for(const r of lab.regions.filter(r=>r.scan_id===s.id&&r.id!==regionId))stage.append(svg('path',{d:regionPath(r.rings),class:'scan-poly'}));
 if(rings.length)stage.append(svg('path',{d:regionPath(rings),class:'scan-poly scan-selected'}));
 const radius=Math.max(s.width,s.height)/220;
 for(const c of s.controls)stage.append(svg('circle',{cx:c.pixel[0],cy:c.pixel[1],r:radius,class:c.holdout?'scan-holdout':'scan-point'}));
 if(draft.length)stage.append(svg('polyline',{points:draft.map(v=>v.join(',')).join(' '),class:'scan-draft'}));
 for(const v of draft)stage.append(svg('circle',{cx:v[0],cy:v[1],r:radius/2,class:'scan-vertex'}));
 for(const r of rings)for(const v of r.slice(0,-1))stage.append(svg('circle',{cx:v[0],cy:v[1],r:radius/2,class:'scan-vertex'}));
 $('h-region-output').textContent=rings.length+' rings · '+rings.reduce((n,r)=>n+r.length-1,0)+' vertices · '+draft.length+' draft points';
}
function syncScan(){
 const s=scan();$('h-scan-caption').textContent=s?s.title+' · '+s.width+' × '+s.height+' raw pixels':'No scan selected';
 $('h-controls').replaceChildren();options($('h-region'),lab.regions.filter(r=>r.scan_id===scanId),regionId||undefined,'New region');
 if(s){
  $('h-method').value=s.method;
  for(const c of s.controls){const btn=node('button',c.id+' · '+c.pixel.join(', ')+' → '+c.lonlat.join(', ')+(c.holdout?' · HOLDOUT':''),'scan-control');btn.onclick=()=>{$('h-control-id').value=c.id;pixel=c.pixel.slice();$('h-pixel').value=pixel.join(', ');$('h-lon').value=c.lonlat[0];$('h-lat').value=c.lonlat[1];$('h-holdout').checked=c.holdout;$('h-control-source').value=c.source_ids[0];};$('h-controls').append(btn);}
 }
 draw();
}
$('h-scan').onchange=()=>{scanId=val('h-scan')||null;regionId=null;rings=[];draft=[];pixel=null;$('h-pixel').value='';$('h-region-id').value='';$('h-region-title').value='';$('h-control-id').value='';syncScan();};
$('h-region').onchange=()=>{regionId=val('h-region')||null;const r=lab.regions.find(x=>x.id===regionId);rings=r?clone(r.rings):[];draft=[];$('h-region-id').value=r?.id||'';$('h-region-title').value=r?.title||'';draw();};
function setMode(m){mode=m;$('h-mode').textContent=({'control':'Pick control pixel','outer':'Draw outer ring','hole':'Draw interior hole','move':'Move selected vertex'})[m];}
$('h-control-mode').onclick=()=>setMode('control');
$('h-outer').onclick=()=>{draft=[];setMode('outer');draw();};
$('h-hole').onclick=()=>{if(!rings.length){status('Draw an outer ring first.',true);return;}draft=[];setMode('hole');draw();};
$('h-move-vertex').onclick=()=>setMode('move');
$('h-scan-stage').onclick=e=>{
 try{const s=scan();if(!s)return;const stage=$('h-scan-stage'),p=stage.createSVGPoint();p.x=e.clientX;p.y=e.clientY;const raw=p.matrixTransform(stage.getScreenCTM().inverse());
  if(raw.x<0||raw.x>s.width||raw.y<0||raw.y>s.height)return;
  const v=[Math.round(raw.x*1000)/1000,Math.round(raw.y*1000)/1000];$('h-pixel-status').textContent='Raw pixel '+v.join(', ');
  if(mode==='control'){pixel=v;$('h-pixel').value=v.join(', ');}
  else if(mode==='outer'||mode==='hole'){if(draft.length>=20000)throw Error('Draft vertex limit');draft.push(v);}
  else if(mode==='move'){const ri=num('h-ring-index'),vi=num('h-vertex-index');if(!Number.isInteger(ri)||!Number.isInteger(vi)||!rings[ri]||vi<0||vi>=rings[ri].length-1)throw Error('Select an existing ring and vertex');rings[ri][vi]=v;if(vi===0)rings[ri][rings[ri].length-1]=v.slice();}
  draw();
 }catch(e){status(e.message,true);}
};
action('h-close-ring',async()=>{if(!['outer','hole'].includes(mode)||draft.length<3)throw Error('Draw at least three positions first');const ring=[...draft,draft[0].slice()];if(mode==='outer')rings=[ring,...rings.slice(1)];else rings.push(ring);draft=[];draw();status('Draft ring closed; validate on save.');});
$('h-clear-draft').onclick=()=>{draft=[];draw();};
action('h-remove-hole',async()=>{const i=num('h-ring-index');if(!Number.isInteger(i)||i<1||i>=rings.length)throw Error('Select an existing interior ring');rings.splice(i,1);draw();status('Hole removed from draft; save to persist.');});
action('h-control-save',async()=>{const s=scan();if(!s||!pixel)throw Error('Select scan and pick raw pixel first');const doc=clone(lab),d=doc.scans.find(x=>x.id===s.id);
 const c={id:str('h-control-id'),pixel,lonlat:[num('h-lon'),num('h-lat')],holdout:$('h-holdout').checked,source_ids:[str('h-control-source')]};
 const i=d.controls.findIndex(x=>x.id===c.id);if(i<0)d.controls.push(c);else d.controls[i]=c;d.method=val('h-method');
 await commit(doc,true);
});
action('h-control-remove',async()=>{if(!scan())throw Error('Select scan');const doc=clone(lab),d=doc.scans.find(x=>x.id===scanId);d.controls=d.controls.filter(x=>x.id!==val('h-control-id'));await commit(doc,true);});
action('h-fit',async()=>{const s=scan();if(!s)throw Error('Select scan');if(s.method!==val('h-method')){const doc=clone(lab);doc.scans.find(x=>x.id===scanId).method=val('h-method');await commit(doc,true);}
 const report=await json('/api/history/fit','POST',{id:scanId,revision});$('h-fit-output').textContent=pretty(report);
 status(report.fit.count+' fitting controls · '+report.holdout.count+' held-out controls · approximate only');
});
action('h-region-save',async()=>{if(!scan()||!rings.length||draft.length)throw Error('Select scan and finish all draft rings');const before=clone(lab),id=str('h-region-id');
 const old=lab.regions.find(x=>x.id===id);if(old&&old.scan_id!==scanId)throw Error('Region ID already belongs to another scan');
 const d=await json('/api/history/digitize','POST',{region:{id,scan_id:scanId,title:str('h-region-title'),rings,notes:old?.notes||''},snap_pixels:num('h-snap'),revision});
 undo.push(before);redo=[];regionId=id;rings=clone(d.lab.regions.find(x=>x.id===id).rings);apply(d,{keepRegion:true});status('Valid region saved; original scan preserved. Run source audit for overlaps.');
});
function draftRecord(collection,value){const d=JSON.parse(val('h-json'));d[collection].push(value);$('h-json').value=pretty(d);$('h-json').focus();status('Draft added locally. Edit fields and validate/save before it becomes evidence.');}
action('h-link-region',async()=>{const r=lab.regions.find(x=>x.id===regionId);if(!r||!scan())throw Error('Save and select a region first');const s=scan();draftRecord('nodes',{id:'region-'+r.id,kind:'region-version',title:r.title,digitized_id:r.id,status:'approximate',source_ids:[...new Set([s.source_id,...s.controls.flatMap(c=>c.source_ids)])],notes:'Approximate digitization from declared scan; edit chronology and link an assertion.'});});
action('h-add-source',async()=>draftRecord('sources',{id:'new-source',title:'',rights:'',locator:''}));
action('h-add-place',async()=>draftRecord('places',{id:'new-place',label:'',coordinates:null,source_ids:[],aliases:[{id:'name',name:'',language:'und',source_ids:[]}]}));
action('h-add-node',async()=>draftRecord('nodes',{id:'new-node',kind:'event',title:'',status:'unknown',temporal:{kind:'unknown',original:''}}));
action('h-add-view',async()=>draftRecord('views',{id:'new-view',title:'',notes:''}));
action('h-add-claim',async()=>draftRecord('assertions',{id:'new-claim',view_id:lab.views[0]?.id||'',subject:'',relation:'',literal:'',status:'unknown',source_ids:[],temporal:{kind:'unknown',original:''}}));
load().catch(e=>status(e.message,true));
