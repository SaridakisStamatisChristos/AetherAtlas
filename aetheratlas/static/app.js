const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=atlas-session]').content;
let doc,revision,frame=0,selected=0,generation=0,undo=[],redo=[],busy=false,play=false,job=null,picked=null,drag=null,mode=null,previewPending=false,previewController=null,dropped=0,selectedKey=null;
const clone=x=>JSON.parse(JSON.stringify(x));
const message=x=>{$('status').textContent=String(x);};
async function api(url,method='GET',body,signal){
  const res=await fetch(url,{method,signal,headers:{'X-Atlas-Session':token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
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
 $('projection').value=s.map.projection;$('projection-parameters').value=JSON.stringify(s.map.projection_parameters||{});$('extent').value=JSON.stringify(s.map.extent);$('meridian').value=s.map.central_meridian;
 $('scrub').max=doc.settings.frames-1;$('scrub').value=frame;$('clock').textContent=(frame+1)+' / '+doc.settings.frames+' · '+(frame/doc.settings.fps).toFixed(2)+'s';
 options($('scene-select'),doc.scenes,s.id);$('layers').replaceChildren();
 s.layers.forEach((v,i)=>{const row=document.createElement('div');row.className='layer'+(i===selected?' active':'');row.tabIndex=0;
 const check=document.createElement('input');check.type='checkbox';check.checked=v.visible;check.setAttribute('aria-label','Visibility '+v.id);
 check.onclick=e=>{e.stopPropagation();edit(p=>p.scenes.find(z=>z.id===s.id).layers[i].visible=check.checked);};
 const label=document.createElement('span');label.textContent=(v.label||v.id)+' · '+v.type;const lock=document.createElement('button');lock.type='button';lock.textContent=v.locked?'Locked':'Lock';lock.setAttribute('aria-label',(v.locked?'Unlock ':'Lock ')+v.id);lock.setAttribute('aria-pressed',String(!!v.locked));lock.onclick=e=>{e.stopPropagation();edit(p=>{p.scenes.find(z=>z.id===s.id).layers[i].locked=!v.locked;});};row.append(check,label,lock);row.onclick=()=>{selected=i;updateUI();};row.onkeydown=e=>{if(e.key==='Enter'){selected=i;updateUI();}};$('layers').append(row);});
 $('up').disabled=!l||l.locked||selected===0||s.layers[selected-1]?.locked;$('down').disabled=!l||l.locked||selected>=s.layers.length-1||s.layers[selected+1]?.locked;$('remove').disabled=!l||l.locked;for(const id of ['layer-label','layer-status','layer-json','apply-layer'])$(id).disabled=!l||l.locked;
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
 const keys=t?.keys||[];let at=keys.findIndex(k=>k.frame>=frame);if(at<0)at=keys.length;const start=Math.max(0,at-30),end=Math.min(keys.length,start+60);
 $('key-summary').textContent=keys.length+' keys'+(keys.length>60?' · showing '+(start+1)+'–'+end+' around playhead':'');
 for(const k of keys.slice(start,end)){const node=document.createElement('button');node.className='key';node.textContent=k.frame+': '+k.value;node.onclick=()=>{selectedKey={scene:s.id,target,frame:k.frame};setFrame(k.frame);$('track-value').value=k.value;$('easing').value=k.easing;};$('keys').append(node);}
 renderRuler();
}
function renderRuler(){
 const svg=$('ruler'),ns='http://www.w3.org/2000/svg',N=doc.settings.frames,x=f=>8+984*f/N;
 svg.replaceChildren();
 function node(tag,attrs,label){const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(label)e.textContent=label;svg.append(e);return e;}
 node('rect',{x:0,y:0,width:1000,height:52,fill:'#101a25',rx:4});
 for(const s of doc.scenes){node('rect',{x:x(s.start_frame),y:16,width:Math.max(.5,x(s.end_frame)-x(s.start_frame)),height:12,fill:s.id===scene().id?'#987442':'#39516a',stroke:'#101a25'});}
 for(let i=0;i<=6;i++){const f=Math.round(i*N/6),px=x(f);node('line',{x1:px,y1:10,x2:px,y2:16,stroke:'#91a5b7'});node('text',{x:px,y:9,fill:'#aabccd','font-size':9,'text-anchor':i===0?'start':i===6?'end':'middle'},(f/doc.settings.fps).toFixed(1)+'s');}
 const t=scene().tracks.find(t=>t.target===$('track-target').value);
 const buckets=new Set();for(const k of t?.keys||[]){const px=x(k.frame),bucket=Math.floor(px/5);if(buckets.has(bucket))continue;buckets.add(bucket);node('path',{d:'M'+px+' 30l4 4 -4 4 -4 -4z',fill:'#e5b970'});}
 for(const s of doc.scenes){const track=s.tracks.find(t=>t.target==='history.year');for(const e of s.events||[]){const k=track?.keys.find(k=>k.value===e.year);if(k)node('circle',{cx:x(k.frame),cy:44,r:3,fill:'#88c5d1'});}}
 node('line',{x1:x(frame),y1:11,x2:x(frame),y2:50,stroke:'#fff','stroke-width':1.5});
}
$('ruler').onclick=e=>{const b=$('ruler').getBoundingClientRect();setFrame(Math.round(((e.clientX-b.left)/b.width*1000-8)/984*doc.settings.frames));};
async function preview(){
 if(previewPending){dropped++;$('drops').textContent=dropped+' superseded frames';if(play)return;previewController?.abort();}
 previewPending=true;const g=++generation,rev=revision,f=frame;
 const controller=new AbortController();previewController=controller;
 try{const response=await api('/api/preview?'+new URLSearchParams({frame:String(f),revision:rev}),'GET',undefined,controller.signal);
 const blob=await response.blob();if(g!==generation||rev!==revision||f!==frame)return;
 const url=URL.createObjectURL(blob),old=$('preview').src;$('preview').src=url;if(old.startsWith('blob:'))URL.revokeObjectURL(old);
 const info=await (await api('/api/inspect?'+new URLSearchParams({frame:String(f),revision:rev}),'GET',undefined,controller.signal)).json();
 if(g===generation&&f===frame&&rev===revision){message('Frame '+f+' · '+info.year_label+' · '+info.hidden_labels.length+' hidden labels · '+info.warnings.length+' warnings');
 const lines=[info.year_label+' · '+info.projection,'Sources: '+info.source_ids.join(', '),...Object.entries(info.evaluated_tracks||{}).map(([k,v])=>k+': '+Number(v).toFixed(5)),...(info.claim_legend||[]).map(v=>'Claim: '+v.group+' / '+v.status),...(info.symbol_legend||[]).map(v=>'Symbol: '+v.layer+' / '+v.unit),...info.warnings];
 $('frame-detail').textContent=lines.join('\n');}
 }catch(e){if(g===generation&&e.name!=='AbortError')message(e.message);}finally{if(g===generation){previewPending=false;previewController=null;if(f!==frame||rev!==revision)preview();}}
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
const editLayer=fn=>editScene(s=>{if(s.layers[selected]?.locked)throw Error('Unlock layer before editing');if(s.layers[selected])fn(s.layers[selected]);});
async function timelineCommand(command){if(busy)return false;busy=true;try{
 const before=clone(doc);const res=await(await api('/api/timeline','POST',{revision,command:{scene:scene().id,frame,...command}})).json();
 undo.push(before);if(undo.length>32)undo.shift();redo=[];doc=res.project;revision=res.revision;updateUI();preview();return true;
 }catch(e){message(e.message);return false;}finally{busy=false;}}
async function parseRaw(id){const rev=revision;const value=(await(await api('/api/parse','POST',{text:$(id).value})).json()).value;if(rev!==revision)throw Error('Project changed while parsing; retry');return value;}
function setKey(s,target,value,easing='linear',at=frame){let t=s.tracks.find(t=>t.target===target);if(!t){t={target,keys:[]};s.tracks.push(t);}t.keys=t.keys.filter(k=>k.frame!==at);t.keys.push({frame:at,value,easing});t.keys.sort((a,b)=>a.frame-b.frame);}
$('reload').onclick=()=>load().catch(e=>message(e.message));$('save').onclick=()=>commit(clone(doc),false);$('validate').onclick=async()=>{try{const v=await(await api('/api/inspect?'+q())).json();message('Validated current frame · '+v.source_ids.join(', ')+' · '+v.warnings.join('; '));}catch(e){message(e.message);}};
$('undo').onclick=async()=>{const p=undo.pop();if(!p)return;const now=clone(doc);if(await commit(p,false)){redo.push(now);updateUI();}else undo.push(p);};
$('redo').onclick=async()=>{const p=redo.pop();if(!p)return;const now=clone(doc);if(await commit(p,false)){undo.push(now);updateUI();}else redo.push(p);};
$('theme').onchange=()=>edit(p=>p.settings.theme=$('theme').value);
$('title').onchange=()=>edit(p=>p.title=$('title').value);
$('year').onchange=()=>editScene(s=>s.year=Number($('year').value));
$('projection').onchange=()=>editScene(s=>{s.map.projection=$('projection').value;s.map.projection_parameters={};});
$('projection-parameters').onchange=()=>{try{const v=JSON.parse($('projection-parameters').value);editScene(s=>s.map.projection_parameters=v);}catch(e){message(e.message);}};
$('extent').onchange=()=>{try{const v=JSON.parse($('extent').value);editScene(s=>s.map.extent=v);}catch(e){message(e.message);}};
$('meridian').onchange=()=>editScene(s=>s.map.central_meridian=Number($('meridian').value));
$('layer-label').onchange=()=>editLayer(l=>l.label=$('layer-label').value);
$('layer-status').onchange=()=>editLayer(l=>l.status=$('layer-status').value);
$('apply-layer').onclick=async()=>{try{const sid=scene().id,lid=layer()?.id,v=await parseRaw('layer-json');edit(p=>{const s=p.scenes.find(s=>s.id===sid),i=s.layers.findIndex(l=>l.id===lid);if(i<0||s.layers[i].locked)throw Error('Layer missing or locked');s.layers[i]=v;});}catch(e){message(e.message);}};
$('apply-project').onclick=async()=>{try{commit(await parseRaw('project-json'));}catch(e){message(e.message);}};
$('source-select').onchange=()=>{const source=doc.sources.find(s=>s.id===$('source-select').value);$('source-json').value=JSON.stringify(source,null,2);};
$('apply-source').onclick=async()=>{try{const old=$('source-select').value,v=await parseRaw('source-json');edit(p=>{p.sources[p.sources.findIndex(s=>s.id===old)]=v;});}catch(e){message(e.message);}};
$('new-source').onclick=()=>{const id=prompt('Unique source ID');const title=prompt('Actual source title');const rights=prompt('Rights / license');const locator=prompt('Source locator (URL or archive reference)');if(id&&title&&rights&&locator)edit(p=>p.sources.push({id,title,rights,locator}));};
$('scene-select').onchange=()=>setFrame(doc.scenes.find(s=>s.id===$('scene-select').value).start_frame);
$('up').onclick=()=>{const i=selected;if(i>0&&!layer()?.locked&&!scene().layers[i-1].locked){selected--;editScene(s=>[s.layers[i-1],s.layers[i]]=[s.layers[i],s.layers[i-1]]);}};
$('down').onclick=()=>{const i=selected;if(i<scene().layers.length-1&&!layer()?.locked&&!scene().layers[i+1].locked){selected++;editScene(s=>[s.layers[i+1],s.layers[i]]=[s.layers[i],s.layers[i+1]]);}};
$('remove').onclick=()=>{const l=layer();if(l&&!l.locked&&confirm('Remove layer '+l.id+'?'))editScene(s=>{s.layers.splice(selected,1);s.tracks=s.tracks.filter(t=>!t.target.startsWith(l.id+'.'));});};
$('import').onclick=async()=>{try{const file=$('import-file').files[0];if(!file)throw Error('Select a local GeoJSON file');if(file.size>9*1024*1024)throw Error('UI import cap 9 MiB; use CLI for larger files');const data=await file.text();const before=clone(doc);const res=await(await api('/api/import','POST',{geojson:data,id:$('import-id').value,source:$('import-source').value,role:$('import-role').value,revision})).json();undo.push(before);redo=[];doc=res.project;revision=res.revision;updateUI();preview();message('Dataset imported');}catch(e){message(e.message);}};
$('import-srt').onclick=async()=>{if(busy)return;busy=true;try{const file=$('srt-file').files[0];if(!file||file.size>1024*1024)throw Error('Select UTF-8 SRT under 1 MiB');const replace=doc.scenes.some(s=>s.overlays.some(o=>o.type==='caption'));if(replace&&!confirm('Replace existing captions throughout film?'))return;
 const before=clone(doc);const res=await(await api('/api/captions','POST',{revision,srt:await file.text(),source:$('import-source').value,replace})).json();
 undo.push(before);if(undo.length>32)undo.shift();redo=[];doc=res.project;revision=res.revision;updateUI();preview();message('Captions imported at exact frame boundaries');}catch(e){message(e.message);}finally{busy=false;}};
$('add-dataset').onclick=()=>{const d=doc.datasets.find(d=>d.id===$('dataset-select').value);if(!d)return;const id=prompt('New layer ID',d.id+'-layer');if(id)editScene(s=>s.layers.push({id,type:'geometry',dataset:d.id,role:d.role,source_ids:d.source_ids,status:d.role==='illustrative'?'illustrative':'unknown'}));};
$('track-target').onchange=()=>{selectedKey=null;refreshKeys();};
$('key').onclick=()=>timelineCommand({action:'set',target:$('track-target').value,value:Number($('track-value').value),easing:$('easing').value});
$('delete-key').onclick=()=>timelineCommand({action:'delete',target:$('track-target').value});
$('move-key').onclick=async()=>{if(!selectedKey||selectedKey.scene!==scene().id){message('Select a key on this scene first');return;}if(await timelineCommand({action:'move',target:selectedKey.target,old:selectedKey.frame}))selectedKey=null;};
$('split-scene').onclick=()=>{const s=scene();if(frame<=s.start_frame||frame>=s.end_frame){message('Choose a frame inside the scene');return;}const id=prompt('New scene ID',s.id+'-next');if(id)timelineCommand({action:'split',new_id:id});};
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
 if(Math.hypot(dx,dy)>8){const result=await(await api('/api/pan?'+q()+'&dx='+dx+'&dy='+dy)).json();await timelineCommand({action:'set-center',lon:result.lon,lat:result.lat,easing:'linear'});return;}
 picked=await(await api('/api/pick?'+q()+'&x='+p.x+'&y='+p.y)).json();$('pick').textContent=picked.longitude.toFixed(5)+', '+picked.latitude.toFixed(5)+' · '+picked.features.map(f=>f.feature).join(', ');
 if(mode==='point'){mode=null;const label=prompt('Point label');if(label===null)return;const source=prompt('Existing source ID',doc.sources[0]?.id);if(!source)return;
 editScene(s=>{let l=s.layers.find(z=>z.id==='authored-points');if(!l){l={id:'authored-points',type:'points',status:'illustrative',source_ids:[source],points:[]};s.layers.push(l);}if(l.locked)throw Error('Unlock authored point layer before editing');l.source_ids=[...new Set([...l.source_ids,source])];l.points.push({id:'point-'+Date.now(),coordinates:[picked.longitude,picked.latitude],label});});}
 else if(mode==='route'){mode=null;if(layer()?.type!=='route'){message('Select an existing route layer first');return;}editLayer(l=>l.route.push([picked.longitude,picked.latitude]));}
 else if(picked.features.length){const i=scene().layers.findIndex(l=>l.id===picked.features[0].layer);if(i>=0){selected=i;updateUI();}}
 }catch(e){message(e.message);}};
for(const format of ['png','svg'])$(format).onclick=()=>{const a=document.createElement('a');a.href='/api/still?'+q()+'&format='+format;a.download='atlas-'+frame+'.'+format;a.click();};
async function startExport(resume){try{const overwrite=!resume&&confirm('Overwrite any existing output with this profile? Cancel means no overwrite.');const res=await(await api('/api/export','POST',{revision,profile:$('profile').value,resume,overwrite})).json();job=res.id;poll();}catch(e){message(e.message);}}
async function poll(){if(!job)return;try{const rec=await(await api('/api/jobs/'+job)).json();$('progress').max=rec.total_frames;$('progress').value=rec.completed_frames;$('job').textContent=rec.state+' · '+rec.completed_frames+'/'+rec.total_frames+' frames · '+(rec.output||rec.error||'');if(['queued','running'].includes(rec.state))setTimeout(poll,700);}catch(e){message(e.message);}}
$('export').onclick=()=>startExport(false);$('resume').onclick=()=>startExport(true);$('cancel').onclick=async()=>{if(job){try{await api('/api/jobs/'+job+'/cancel','POST',{});poll();}catch(e){message(e.message);}}};
window.addEventListener('keydown',e=>{if(['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName)||e.target.isContentEditable)return;if(e.code==='Space'){e.preventDefault();toggle();}if(e.key==='ArrowRight')setFrame(frame+1);if(e.key==='ArrowLeft')setFrame(frame-1);if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();$('save').click();}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();(e.shiftKey?$('redo'):$('undo')).click();}});
load().catch(e=>message(e.message));