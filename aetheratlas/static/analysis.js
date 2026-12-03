const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=atlas-session]').content;
let doc,revision,report,query,busy=false,url=null;
const status=(s,error=false)=>{$('i-status').textContent=String(s);$('i-status').classList.toggle('error',error);};
const val=id=>$(id).value;
async function api(path,method='GET',body){const res=await fetch(path,{method,headers:{'X-Atlas-Session':token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});if(!res.ok){let msg;try{msg=(await res.json()).detail;}catch{msg=res.statusText;}throw Error(typeof msg==='string'?msg:JSON.stringify(msg));}return res;}
const json=async(...args)=>(await api(...args)).json();
function action(id,fn){$(id).onclick=async()=>{if(busy)return;busy=true;try{await fn();}catch(e){status(e.message,true);}finally{busy=false;}};}
function options(id,values,selected,empty=null){const el=$(id);el.replaceChildren();if(empty!==null){const o=document.createElement('option');o.value='';o.textContent=empty;el.append(o);}for(const v of values){const o=document.createElement('option');o.value=String(v);o.textContent=String(v);el.append(o);}if([...el.options].some(o=>o.value===String(selected)))el.value=String(selected);}
function apply(d){doc=d.document;revision=d.revision;$('i-empty').hidden=true;$('i-main').hidden=false;$('i-title').textContent=doc.title;$('i-qualification').textContent=doc.qualification;$('i-document').value=JSON.stringify(doc,null,2);if(url)URL.revokeObjectURL(url);url=null;$('i-figure').hidden=true;$('i-detail').textContent='';}
async function load(){const d=await json('/api/analysis');if(!d.exists){$('i-empty').hidden=false;$('i-main').hidden=true;status('No quantitative document yet.');return;}apply(d);await refresh({});}
function cells(tr,values){for(const v of values){const td=document.createElement('td');td.textContent=v===null?'N/A':String(v);tr.append(td);}}
function drawTables(r){$('i-table').replaceChildren();$('i-series').replaceChildren();for(const row of r.rows){const tr=document.createElement('tr');tr.classList.toggle('selected',row.region===r.query.selected);const td=document.createElement('td'),btn=document.createElement('button');btn.textContent=row.region;btn.onclick=async()=>{if(busy)return;busy=true;try{await refresh({...query,selected:row.region});}catch(e){status(e.message,true);}finally{busy=false;}};td.append(btn);tr.append(td);cells(tr,[row.numerator,row.denominator,row.value,row.class,row.missing_reason||row.source_ids.join(', ')]);$('i-table').append(tr);}for(const row of r.series){const tr=document.createElement('tr');cells(tr,[row.time,row.value,row.missing_reason||row.source_ids.join(', ')]);$('i-series').append(tr);}}
async function render(){const res=await api('/api/analysis/figure','POST',{revision,query,format:'png'});const blob=await res.blob();if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(blob);$('i-figure').src=url;$('i-figure').hidden=false;}
async function refresh(q){$('i-figure').hidden=true;const r=await json('/api/analysis/query','POST',{revision,query:q});report=r;query=r.query;
 options('i-time',r.times,query.time);options('i-compare',r.times,query.compare_time??'','No comparison');
 const ids=doc.regions.features.map(f=>f.id).sort();options('i-filter',ids,query.regions.length===1?query.regions[0]:'','All regions');options('i-selected',query.regions,query.selected);
 $('i-scale').textContent='Unit: '+r.thematic.unit+' | fixed breaks '+r.thematic.bins.join(' · ')+' | chart range '+r.axis_range.join(' … ')+' | '+r.input_sha256.slice(0,12);
 drawTables(r);$('i-detail').textContent='';await render();status('Linked query: '+query.time+' · selected '+(query.selected??'none')+' · '+r.rows.length+' regions');}
function current(){const f=val('i-filter');return {time:Number(val('i-time')),compare_time:val('i-compare')===''?null:Number(val('i-compare')),regions:f?[f]:[],selected:val('i-selected')&&(f===''||f===val('i-selected'))?val('i-selected'):f||null};}
action('i-init',async()=>{apply(await json('/api/analysis/demo','POST',{}));await refresh({});});
action('i-reload',load);action('i-refresh',()=>refresh(current()));
action('i-save',async()=>{apply(await json('/api/analysis','PUT',{document:JSON.parse(val('i-document')),revision}));await refresh({});});
$('i-file').onchange=async()=>{try{const f=$('i-file').files[0];if(!f||f.size>10*1024*1024)throw Error('Select JSON up to 10 MiB');$('i-document').value=await f.text();status('Draft loaded; validate and save to persist.');}catch(e){status(e.message,true);}};
for(const [id,key] of [['i-vector','vector'],['i-flow','flow'],['i-density','density'],['i-sources','sources']])action(id,async()=>{$('i-detail').textContent=JSON.stringify(key==='vector'?{measures:report.vector_measures,join:report.vector_join}:report[key]??'Not supplied',null,2);});
for(const fmt of ['png','svg','csv'])action('i-'+fmt,async()=>{const res=await api('/api/analysis/figure','POST',{revision,query,format:fmt});const u=URL.createObjectURL(await res.blob());const a=document.createElement('a');a.href=u;a.download='analysis.'+fmt;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),2000);status('Exported current linked query.');});
load().catch(e=>status(e.message,true));
