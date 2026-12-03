const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=atlas-session]').content;
let film=null,rev=null,current=0,url=null,busy=false,initial=null;
function status(s,error=false){$('j-status').textContent=String(s);$('j-status').classList.toggle('error',error);}
async function api(path,method='GET',body){const r=await fetch(path,{method,headers:{'X-Atlas-Session':token,'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});if(!r.ok){let msg;try{msg=(await r.json()).detail;}catch{msg=r.statusText;}throw Error(typeof msg==='string'?msg:JSON.stringify(msg));}return r;}
const json=async(...args)=>(await api(...args)).json();
function action(id,fn){$(id).onclick=async()=>{if(busy)return;busy=true;try{await fn();}catch(e){status(e.message,true);}finally{busy=false;}};}
function apply(d){film=d.film;rev=d.revision;$('j-empty').hidden=true;$('j-main').hidden=false;$('j-title').textContent=film.title;$('j-qualification').textContent=film.qualification;$('j-document').value=JSON.stringify(film,null,2);$('j-frame').max=film.settings.frames-1;$('j-frame-number').max=film.settings.frames-1;}
function frameRequest(format){return {revision:rev,frame:current,profile:$('j-profile').value,format,transparent:$('j-alpha').checked};}
function drawShots(){const target=$('j-shots');target.replaceChildren();let start=0;for(const c of film.chapters){const h=document.createElement('p');h.className='chapter';h.textContent=c.title;target.append(h);for(const s of c.shots){const a=start,b=a+s.frames;const btn=document.createElement('button');btn.className='shot'+(a<=current&&current<b?' active':'');btn.textContent=s.title+' · '+s.kind+' · '+a+'–'+(b-1);btn.onclick=async()=>{if(busy)return;busy=true;try{await seek(a);}catch(e){status(e.message,true);}finally{busy=false;}};target.append(btn);start=b;}}}
async function seek(frame){if(!Number.isInteger(frame)||frame<0||frame>=film.settings.frames)throw Error('Frame outside film');current=frame;$('j-frame').value=frame;$('j-frame-number').value=frame;$('j-image').hidden=true;drawShots();const png=await api('/api/cinema/frame','POST',frameRequest('png'));const m=await json('/api/cinema/frame','POST',frameRequest('json'));if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(await png.blob());$('j-image').src=url;$('j-image').hidden=false;$('j-frame-info').textContent=m.chapter+' / '+m.shot+' · frame '+frame+' / '+(film.settings.frames-1)+' · '+m.width+' × '+m.height;$('j-metadata').textContent=JSON.stringify(m,null,2);status('Rendered frame '+frame+' · '+m.kind+' · revision '+rev.slice(0,12));}
async function load(){const d=await json('/api/cinema');if(!d.exists){$('j-empty').hidden=false;$('j-main').hidden=true;status('No cinematic film in this workspace.');return;}apply(d);await seek(Math.min(current,film.settings.frames-1));}
async function readFile(id){const f=$(id).files[0];if(!f||f.size>10*1024*1024)throw Error('Select JSON up to 10 MiB');return await f.text();}
$('j-init-file').onchange=async()=>{try{initial=JSON.parse(await readFile('j-init-file'));status('Draft loaded. Validate and initialize.');}catch(e){initial=null;status(e.message,true);}};
action('j-init',async()=>{if(!initial)throw Error('Load cinematic JSON first');apply(await json('/api/cinema/init','POST',{film:initial}));await seek(0);});
action('j-reload',load);
$('j-frame').oninput=()=>{$('j-frame-number').value=$('j-frame').value;};
action('j-seek',()=>seek(Number($('j-frame-number').value)));
action('j-prev',()=>seek(Math.max(0,current-1)));
action('j-next',()=>seek(Math.min(film.settings.frames-1,current+1)));
action('j-save',async()=>{apply(await json('/api/cinema','PUT',{film:JSON.parse($('j-document').value),revision:rev}));await seek(Math.min(current,film.settings.frames-1));});
$('j-file').onchange=async()=>{try{$('j-document').value=await readFile('j-file');status('Draft loaded. Validate and save to persist.');}catch(e){status(e.message,true);}};
for(const fmt of ['png','svg'])action('j-'+fmt,async()=>{const r=await api('/api/cinema/frame','POST',frameRequest(fmt));const u=URL.createObjectURL(await r.blob());const a=document.createElement('a');a.href=u;a.download='cinema-'+String(current).padStart(6,'0')+'.'+fmt;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),2000);status('Exported frame '+current+' as '+fmt.toUpperCase());});
load().catch(e=>status(e.message,true));
