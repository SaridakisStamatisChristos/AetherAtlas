const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=atlas-session]').content;
let doc,revision,frame=0,selected=0,generation=0,undo=[],redo=[],busy=false,play=false,job=null,picked=null,drag=null,mode=null,previewPending=false,dropped=0,selectedKey=null;
const clone=x=>JSON.parse(JSON.stringify(x));
const message=x=>{$('status').textContent=String(x);};
async function api(url,method='GET',body){
  const res=await fetch(url,{method,headers:{'X-Atlas-Session':token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
  if(!res.ok){let detail;try{detail=(await res.json()).detail;}catch{detail=res.statusText;}throw Error(typeof detail==='string'?detail:JSON.stringify(detail));}
  return res;
}
const scene=()=>doc.scenes.find(s=>s.start_frame<=frame&&frame<s.end_frame)||doc.scenes[0];
const layer=()=>scene().layers[selected];
const q=()=>new URLSearchParams({frame:String(frame),revision}).toString();
function options(el,items,value){el.replaceChildren();for(const item of items){const opt=document.createElement('option');opt.value=typeof item==='string'?item:item.id;opt.textContent=typeof item==='string'?item:(item.title||item.id);el.append(opt);}if(value!==undefined)el.value=value;}
function updateUI(){
 if(!doc)return;
 const s=scene();selected=Math.min(selected,Math.max(0,s.layers.length-1));const l=layer();
 $('project-name').textContent=doc.title;$('title').value=doc.title;$('theme').value=doc.settings.theme;$('year').value=s.year;
 $('projection').value=s.map.projection;$('extent').value=JSON.stringify(s.map.extent);$('meridian').value=s.map.central_meridian;
 $('scrub').max=doc.settings.frames-1;$('scrub').value=frame;$('clock').textContent=(frame+1)+' / '+doc.settings.frames+' · '+(frame/doc.settings.fps).toFixed(2)+'s';
 options($('scene-select'),doc.scenes,s.id);$('layers').replaceChildren();
 s.layers.forEach((v,i)=>{const row=document.createElement('div');row.className='layer'+(i===selected?' active':'');row.tabIndex=0;
 const check=document.createElement('input');check.type='checkbox';check.checked=v.visible;check.setAttribute('aria-label','Visibility '+v.id);
 check.onclick=e=>{e.stopPropagation();edit(p=>p.scenes.find(z=>z.id===s.id).layers[i].visible=check.checked);};
 const label=document.createElement('span');label.textContent=(v.label||v.id)+' · '+v.type;row.append(check,label);row.onclick=()=>{selected=i;updateUI();};row.onkeydown=e=>{if(e.key==='Enter'){selected=i;updateUI();}};$('layers').append(row);});
 $('layer-label').value=l?.label||'';$('layer-status').value=l?.status||'illustrative';$('layer-json').value=l?JSON.stringify(l,null,2):'';
 $('sources').replaceChildren();for(const a of doc.sources){const node=document.createElement('div');node.className='source';node.textContent=a.title+' · '+a.rights;$('sources').append(node);}
 const sid=$('source-select').value;options($('source-select'),doc.sources,sid||doc.sources[0]?.id);options($('import-source'),doc.sources,$('import-source').value||doc.sources[0]?.id);
 options($('dataset-select'),doc.datasets,$('dataset-select').value||doc.datasets[0]?.id);
 const source=doc.sources.find(a=>a.id===$('source-select').value);$('source-json').value=source?JSON.stringify(source,null,2):'';
 const targets=['camera.zoom','camera.rotation','camera.center_lon','camera.center_lat','history.year',...s.layers.filter(x=>x.type==='route').map(x=>x.id+'.progress')];
 options($('track-target'),targets,$('track-target').value||targets[0]);refreshKeys();
 $('project-json').value=JSON.stringify(doc,null,2);$('cuts').replaceChildren();
 for(const a of doc.scenes){const k=document.createElement('button');k.className='cut';k.textContent=a.id+' · '+a.start_frame;k.onclick=()=>setFrame(a.start_frame);$('cuts').append(k);}
 $('events').replaceChildren();for(const event of s.events||[]){const node=document.createElement('button');node.className='key';node.textContent=event.year+' · '+event.title;const key=s.tracks.find(t=>t.target==='history.year')?.keys.find(k=>k.value===event.year);node.onclick=()=>key?setFrame(key.frame):message('Event year '+event.year+'; add a history.year key to select it');$('events').append(node);}
 $('undo').disabled=!undo.length;$('redo').disabled=!redo.length;
}
function refreshKeys(){const s=scene(),target=$('track-target').value,t=s.tracks.find(x=>x.target===target);$('keys').replaceChildren();
 for(const k of t?.keys||[]){const node=document.createElement('button');node.className='key';node.textContent=k.frame+': '+k.value;node.onclick=()=>{selectedKey={scene:s.id,target,frame:k.frame};setFrame(k.frame);$('track-value').value=k.value;$('easing').value=k.easing;};$('keys').append(node);}
}
async function preview(){
 if(previewPending){dropped++;$('drops').textContent=dropped+' superseded frames';return;}
 previewPending=true;const g=++generation,rev=revision,f=frame;
 try{const response=await api('/api/preview?'+new URLSearchParams({frame:String(f),revision:rev}));
 const blob=await response.blob();if(g!==generation||rev!==revision||f!==frame)return;
 const url=URL.createObjectURL(blob),old=$('preview').src;$('preview').src=url;if(old.startsWith('blob:'))URL.revokeObjectURL(old);
 const info=await (await api('/api/inspect?'+new URLSearchParams({frame:String(f),revision:rev}))).json();
 if(g===generation&&f===frame&&rev===revision){message('Frame '+f+' · '+info.year_label+' · '+info.hidden_labels.length+' hidden labels · '+info.warnings.length+' warnings');}
 }catch(e){if(g===generation)message(e.message);}finally{previewPending=false;if(f!==frame||rev!==revision)preview();}
}
function setFrame(v){frame=Math.max(0,Math.min(doc.settings.frames-1,v));updateUI();preview();}
async function load(){const res=await(await api('/api/project')).json();doc=res.project;revision=res.revision;undo=[];redo=[];frame=Math.min(frame,doc.settings.frames-1);updateUI();preview();}
async function commit(next,record=true){if(busy)return false;busy=true;try{
 const before=clone(doc);const res=await(await api('/api/project','PUT',{project:next,revision})).json();
 if(record){undo.push(before);if(undo.length>32)undo.shift();redo=[];}
 doc=res.project;revision=res.revision;frame=Math.min(frame,doc.settings.frames-1);updateUI();preview();return true;
 }catch(e){message(e.message);return false;}finally{busy=false;}}
function edit(fn){try{const p=clone(doc);fn(p);return commit(p);}catch(e){message(e.message);}}
const editScene=fn=>edit(p=>fn(p.scenes.find(s=>s.id===scene().id)));
const editLayer=fn=>editScene(s=>{if(s.layers[selected])fn(s.layers[selected]);});
function setKey(s,target,value,easing='linear',at=frame){let t=s.tracks.find(t=>t.target===target);if(!t){t={target,keys:[]};s.tracks.push(t);}t.keys=t.keys.filter(k=>k.frame!==at);t.keys.push({frame:at,value,easing});t.keys.sort((a,b)=>a.frame-b.frame);}
$('reload').onclick=()=>load().catch(e=>message(e.message));$('save').onclick=()=>commit(clone(doc),false);$('validate').onclick=async()=>{try{const v=await(await api('/api/inspect?'+q())).json();message('Validated current frame · '+v.source_ids.join(', ')+' · '+v.warnings.join('; '));}catch(e){message(e.message);}};
$('undo').onclick=async()=>{const p=undo.pop();if(!p)return;const now=clone(doc);if(await commit(p,false)){redo.push(now);updateUI();}else undo.push(p);};
$('redo').onclick=async()=>{const p=redo.pop();if(!p)return;const now=clone(doc);if(await commit(p,false)){undo.push(now);updateUI();}else redo.push(p);};
$('theme').onchange=()=>edit(p=>p.settings.theme=$('theme').value);
$('title').onchange=()=>edit(p=>p.title=$('title').value);
$('year').onchange=()=>editScene(s=>s.year=Number($('year').value));
$('projection').onchange=()=>editScene(s=>s.map.projection=$('projection').value);
$('extent').onchange=()=>{try{const v=JSON.parse($('extent').value);editScene(s=>s.map.extent=v);}catch(e){message(e.message);}};
$('meridian').onchange=()=>editScene(s=>s.map.central_meridian=Number($('meridian').value));
$('layer-label').onchange=()=>editLayer(l=>l.label=$('layer-label').value);
$('layer-status').onchange=()=>editLayer(l=>l.status=$('layer-status').value);
$('apply-layer').onclick=()=>{try{const v=JSON.parse($('layer-json').value);editScene(s=>s.layers[selected]=v);}catch(e){message(e.message);}};
$('apply-project').onclick=()=>{try{commit(JSON.parse($('project-json').value));}catch(e){message(e.message);}};
$('source-select').onchange=()=>{const source=doc.sources.find(s=>s.id===$('source-select').value);$('source-json').value=JSON.stringify(source,null,2);};
$('apply-source').onclick=()=>{try{const old=$('source-select').value,v=JSON.parse($('source-json').value);edit(p=>{p.sources[p.sources.findIndex(s=>s.id===old)]=v;});}catch(e){message(e.message);}};
$('new-source').onclick=()=>{const id=prompt('Unique source ID');const title=prompt('Actual source title');const rights=prompt('Rights / license');const locator=prompt('Source locator (URL or archive reference)');if(id&&title&&rights&&locator)edit(p=>p.sources.push({id,title,rights,locator}));};
$('scene-select').onchange=()=>setFrame(doc.scenes.find(s=>s.id===$('scene-select').value).start_frame);
$('up').onclick=()=>{const i=selected;if(i>0){selected--;editScene(s=>[s.layers[i-1],s.layers[i]]=[s.layers[i],s.layers[i-1]]);}};
$('down').onclick=()=>{const i=selected;if(i<scene().layers.length-1){selected++;editScene(s=>[s.layers[i+1],s.layers[i]]=[s.layers[i],s.layers[i+1]]);}};
$('remove').onclick=()=>{const l=layer();if(l&&confirm('Remove layer '+l.id+'?'))editScene(s=>{s.layers.splice(selected,1);s.tracks=s.tracks.filter(t=>!t.target.startsWith(l.id+'.'));});};
$('import').onclick=async()=>{try{const file=$('import-file').files[0];if(!file)throw Error('Select a local GeoJSON file');if(file.size>9*1024*1024)throw Error('UI import cap 9 MiB; use CLI for larger files');const data=await file.text();const before=clone(doc);const res=await(await api('/api/import','POST',{geojson:data,id:$('import-id').value,source:$('import-source').value,role:$('import-role').value,revision})).json();undo.push(before);redo=[];doc=res.project;revision=res.revision;updateUI();preview();message('Dataset imported');}catch(e){message(e.message);}};
$('add-dataset').onclick=()=>{const d=doc.datasets.find(d=>d.id===$('dataset-select').value);if(!d)return;const id=prompt('New layer ID',d.id+'-layer');if(id)editScene(s=>s.layers.push({id,type:'geometry',dataset:d.id,role:d.role,source_ids:d.source_ids,status:d.role==='illustrative'?'illustrative':'unknown'}));};
$('track-target').onchange=refreshKeys;$('key').onclick=()=>editScene(s=>setKey(s,$('track-target').value,Number($('track-value').value),$('easing').value));
$('delete-key').onclick=()=>editScene(s=>{const t=s.tracks.find(t=>t.target===$('track-target').value);if(t){t.keys=t.keys.filter(k=>k.frame!==frame);s.tracks=s.tracks.filter(k=>k.keys.length);}});
$('move-key').onclick=()=>{if(!selectedKey||selectedKey.scene!==scene().id){message('Select a key on this scene first');return;}const target=selectedKey.target,old=selectedKey.frame;editScene(s=>{const t=s.tracks.find(t=>t.target===target);const key=t?.keys.find(k=>k.frame===old);if(!key)throw Error('Selected key no longer exists');if(t.keys.some(k=>k.frame===frame&&k.frame!==old))throw Error('Target frame already has a key');key.frame=frame;t.keys.sort((a,b)=>a.frame-b.frame);if(['camera.center_lon','camera.center_lat'].includes(target)){const other=s.tracks.find(t=>t.target===(target==='camera.center_lon'?'camera.center_lat':'camera.center_lon'));if(other){const paired=other.keys.find(k=>k.frame===old);if(paired){paired.frame=frame;other.keys.sort((a,b)=>a.frame-b.frame);}}}});selectedKey=null;};
$('split-scene').onclick=()=>{const s=scene();if(frame<=s.start_frame||frame>=s.end_frame){message('Choose a frame inside the scene');return;}if(s.tracks.length||s.snapshot_fade_frames){message('Split requires a static scene; use the validated project editor to author explicit animation cuts');return;}const id=prompt('New scene ID',s.id+'-next');if(!id)return;edit(p=>{const i=p.scenes.findIndex(x=>x.id===s.id),left=p.scenes[i],right=clone(left);right.id=id;right.start_frame=frame;left.end_frame=frame;
 for(const [part,start,end] of [[left,left.start_frame,frame],[right,frame,right.end_frame]]){part.snapshot_fade_frames=0;part.tracks=part.tracks.map(t=>({...t,keys:t.keys.filter(k=>start<=k.frame&&k.frame<end)})).filter(t=>t.keys.length);part.overlays=part.overlays.filter(o=>o.start_frame<end&&o.end_frame>start).map(o=>({...o,start_frame:Math.max(o.start_frame,start),end_frame:Math.min(o.end_frame,end)}));}p.scenes.splice(i,1,left,right);});};
$('add-event').onclick=()=>{const id=prompt('Unique event ID');const y=prompt('Astronomical year',String(scene().year));const title=prompt('Event title');const source=prompt('Existing source ID',doc.sources[0]?.id);const status=prompt('Status: documented, approximate, disputed, illustrative, unknown','illustrative');if(id&&y!==null&&title&&source&&status)editScene(s=>s.events.push({id,year:Number(y),title,source_ids:[source],status,coordinates:picked?[picked.longitude,picked.latitude]:null}));};
function addOverlay(type){const id=prompt('Unique overlay ID',type+'-'+frame);const value=prompt('Overlay text');const end=prompt('Exclusive end frame',String(scene().end_frame));if(id&&value&&end)editScene(s=>s.overlays.push({id,type,text:value,start_frame:frame,end_frame:Number(end)}));}
$('add-caption').onclick=()=>addOverlay('caption');$('add-title').onclick=()=>addOverlay('title');
$('scrub').oninput=()=>setFrame(Number($('scrub').value));$('previous').onclick=()=>setFrame(frame-1);$('next').onclick=()=>setFrame(frame+1);
let timer=null,startTime=0,startFrame=0;
function toggle(){play=!play;$('play').textContent=play?'Pause':'Play';if(play){startTime=performance.now();startFrame=frame;timer=setInterval(()=>{const f=startFrame+Math.floor((performance.now()-startTime)*doc.settings.fps/1000);if(f>=doc.settings.frames){toggle();setFrame(doc.settings.frames-1);}else if(f!==frame)setFrame(f);},80);}else{clearInterval(timer);}}
$('play').onclick=toggle;
$('fit').onclick=()=>editScene(s=>s.tracks=s.tracks.filter(t=>!t.target.startsWith('camera.')));
function zoom(mult){const t=scene().tracks.find(t=>t.target==='camera.zoom'),k=t?.keys.filter(k=>k.frame<=frame).at(-1);editScene(s=>setKey(s,'camera.zoom',Math.max(.05,Math.min(100,(k?.value||1)*mult))));}
$('zoom-in').onclick=()=>zoom(1.2);$('zoom-out').onclick=()=>zoom(1/1.2);
$('point').onclick=()=>{mode='point';message('Click map to add a marker');};$('route').onclick=()=>{mode='route';message('Click map to append a waypoint to selected route');};
function coords(e){const rect=$('preview').getBoundingClientRect();return {x:(e.clientX-rect.left)*$('preview').naturalWidth/rect.width,y:(e.clientY-rect.top)*$('preview').naturalHeight/rect.height};}
$('preview').onpointerdown=e=>{drag=coords(e);$('preview').setPointerCapture(e.pointerId);};
$('preview').onpointerup=async e=>{if(!drag)return;const p=coords(e),dx=p.x-drag.x,dy=p.y-drag.y;drag=null;try{
 if(Math.hypot(dx,dy)>8){const result=await(await api('/api/pan?'+q()+'&dx='+dx+'&dy='+dy)).json();editScene(s=>{setKey(s,'camera.center_lon',result.lon);setKey(s,'camera.center_lat',result.lat);});return;}
 picked=await(await api('/api/pick?'+q()+'&x='+p.x+'&y='+p.y)).json();$('pick').textContent=picked.longitude.toFixed(5)+', '+picked.latitude.toFixed(5)+' · '+picked.features.map(f=>f.feature).join(', ');
 if(mode==='point'){mode=null;const label=prompt('Point label');if(label===null)return;const source=prompt('Existing source ID',doc.sources[0]?.id);if(!source)return;
 editScene(s=>{let l=s.layers.find(z=>z.id==='authored-points');if(!l){l={id:'authored-points',type:'points',status:'illustrative',source_ids:[source],points:[]};s.layers.push(l);}l.source_ids=[...new Set([...l.source_ids,source])];l.points.push({id:'point-'+Date.now(),coordinates:[picked.longitude,picked.latitude],label});});}
 else if(mode==='route'){mode=null;if(layer()?.type!=='route'){message('Select an existing route layer first');return;}editLayer(l=>l.route.push([picked.longitude,picked.latitude]));}
 else if(picked.features.length){const i=scene().layers.findIndex(l=>l.id===picked.features[0].layer);if(i>=0){selected=i;updateUI();}}
 }catch(e){message(e.message);}};
for(const format of ['png','svg'])$(format).onclick=()=>{const a=document.createElement('a');a.href='/api/still?'+q()+'&format='+format;a.download='atlas-'+frame+'.'+format;a.click();};
async function startExport(resume){try{const overwrite=!resume&&confirm('Overwrite any existing output with this profile? Cancel means no overwrite.');const res=await(await api('/api/export','POST',{revision,profile:$('profile').value,resume,overwrite})).json();job=res.id;poll();}catch(e){message(e.message);}}
async function poll(){if(!job)return;try{const rec=await(await api('/api/jobs/'+job)).json();$('progress').max=rec.total_frames;$('progress').value=rec.completed_frames;$('job').textContent=rec.state+' · '+rec.completed_frames+'/'+rec.total_frames+' frames · '+(rec.output||rec.error||'');if(['queued','running'].includes(rec.state))setTimeout(poll,700);}catch(e){message(e.message);}}
$('export').onclick=()=>startExport(false);$('resume').onclick=()=>startExport(true);$('cancel').onclick=async()=>{if(job){try{await api('/api/jobs/'+job+'/cancel','POST',{});poll();}catch(e){message(e.message);}}};
window.addEventListener('keydown',e=>{if(['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName)||e.target.isContentEditable)return;if(e.code==='Space'){e.preventDefault();toggle();}if(e.key==='ArrowRight')setFrame(frame+1);if(e.key==='ArrowLeft')setFrame(frame-1);if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();$('save').click();}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();(e.shiftKey?$('redo'):$('undo')).click();}});
load().catch(e=>message(e.message));