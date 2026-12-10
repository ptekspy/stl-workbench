import {MAX_BYTES} from './src/stl.js';

const $=id=>document.getElementById(id);
const worker=new Worker(new URL('./src/worker.js',import.meta.url),{type:'module'});
const canvas=$('canvas'),ctx=canvas.getContext('2d',{alpha:false});
let catalog=[],active=null,stats=null,nextGeneration=0,activeGeneration=0,pendingLoad=null;
let rendering=false,dirty=false,scheduled=0,sequence=0,loading=false,stlOnly=false;
let renderScale=1,drag=null,dropDepth=0;
let view={yaw:.68,pitch:.54,zoom:1,panX:0,panY:0,grid:true,wireframe:false,width:800,height:600};
const presets={iso:[.68,.54],front:[0,0],right:[Math.PI/2,0],top:[0,Math.PI/2]};
const number=v=>new Intl.NumberFormat('en',{maximumFractionDigits:2}).format(v);
const fileSize=n=>n<1024?`${n} B`:n<1024*1024?`${number(n/1024)} KiB`:`${number(n/1024/1024)} MiB`;
const symbol='<svg viewBox="0 0 28 28" aria-hidden="true"><path d="m14 3 10 6v12l-10 5-10-5V9l10-6Zm0 0v12m10-6-10 6L4 9m10 6v11"/></svg>';

function showError(message){$('error-message').textContent=message;$('error-banner').hidden=false;}
function clearError(){$('error-banner').hidden=true;}
function setLoading(value,text='Preparing the model'){
  loading=value;$('loading').hidden=!value;$('loading-text').textContent=text;
  $('viewport').setAttribute('aria-busy',String(value));
  $('empty-view').hidden=value||Boolean(stats);
}
function renderSoon(){
  dirty=true;
  if(scheduled)return;
  scheduled=requestAnimationFrame(()=>{
    scheduled=0;
    if(rendering||loading||!stats)return;
    dirty=false;rendering=true;
    worker.postMessage({type:'render',generation:activeGeneration,sequence:++sequence,view});
  });
}
function resize(){
  const rect=$('viewport').getBoundingClientRect();
  const reduction=Math.min(1,1100/rect.width,850/rect.height);
  view.width=Math.max(1,Math.round(rect.width*reduction));view.height=Math.max(1,Math.round(rect.height*reduction));
  canvas.width=view.width;canvas.height=view.height;
  renderSoon();
}
function resetCamera(preset='iso'){
  [view.yaw,view.pitch]=presets[preset];view.zoom=1;view.panX=0;view.panY=0;
  $('view-preset').value=preset;renderSoon();
}
function showDimensions(){
  if(!stats)return;
  const factor=Number($('units').value);
  ['x','y','z'].forEach((axis,i)=>{$(`dim-${axis}`).textContent=number(stats.size[i]*factor);});
  updateScale();
}
function updateScale(){
  if(!stats)return;
  $('scale-label').textContent=`${number(100/renderScale*Number($('units').value)*view.width/canvas.clientWidth)} mm`;
}
function populateDetails(){
  $('document-title').textContent=active.label;
  $('encoding').textContent=stats.encoding;
  $('triangles').textContent=number(stats.triangles);
  $('file-size').textContent=fileSize(active.bytes);
  $('source').textContent=active.sample?'CC0 sample':'Local file';
  $('model-status').textContent=`${active.name} · ${number(stats.triangles)} triangles`;
  $('sample-title').textContent=active.sample?active.label:'Your local model';
  $('sample-description').textContent=active.description||'Opened directly from this device. No file data is uploaded, logged or persisted by the application.';
  $('sample-tags').replaceChildren();
  for(const tag of active.tags||[]){const span=document.createElement('span');span.textContent=tag;$('sample-tags').append(span);}
  $('download-model').hidden=!active.sample;
  if(active.sample)$('download-model').href=`/models/${active.path}`;
  $('mesh-note').hidden=!stats.degenerate;
  $('mesh-note').textContent=`${number(stats.degenerate)} zero-area triangles are present. This viewer does not certify a mesh as printable or watertight.`;
  showDimensions();buildLibrary();
}
function buildLibrary(){
  const list=$('model-list'),query=$('search').value.toLowerCase().trim();list.replaceChildren();
  const filtered=catalog.filter(m=>(!stlOnly||m.format==='STL')&&`${m.label} ${m.tags.join(' ')} ${m.format}`.toLowerCase().includes(query));
  $('library-count').textContent=catalog.length;
  for(const format of ['STL','OBJ','3MF','GLB','STEP']){
    const group=filtered.filter(m=>m.format===format);if(!group.length)continue;
    const heading=document.createElement('div');heading.className='format-heading';
    const title=document.createElement('span');title.textContent=`${format} / ${group.length}`;
    const status=document.createElement('span');status.textContent=format==='STL'?'OPEN NOW':'FUTURE FORMAT';heading.append(title,status);list.append(heading);
    for(const model of group){
      const button=document.createElement('button');button.type='button';button.className='model-item';button.disabled=format!=='STL';
      button.title=format==='STL'?`Open ${model.label}`:`${format} import is a future milestone. File included in models/${model.path}.`;
      button.setAttribute('aria-label',format==='STL'?`Open ${model.label}`:`${model.label}, ${format}, future format`);
      const icon=document.createElement('span');icon.className='model-symbol';icon.innerHTML=symbol;
      const text=document.createElement('span');text.className='model-text';
      const strong=document.createElement('strong');strong.textContent=model.label;
      const small=document.createElement('small');small.textContent=`${model.tags.slice(0,2).join(' · ')} · ${fileSize(model.bytes)}`;
      text.append(strong,small);button.append(icon,text);
      if(format!=='STL'){const tag=document.createElement('span');tag.className='later-tag';tag.textContent='LATER';button.append(tag);}
      if(active?.sample&&active.id===model.id){button.classList.add('current');button.setAttribute('aria-current','true');const dot=document.createElement('i');dot.className='model-current';button.append(dot);}
      button.addEventListener('click',()=>openSample(model));list.append(button);
    }
  }
  if(!filtered.length){const empty=document.createElement('p');empty.className='no-results';empty.textContent='No samples match your search.';list.append(empty);}
}

async function loadBytes(getBytes,metadata){
  const generation=++nextGeneration;
  clearError();setLoading(true,'Reading STL geometry');
  pendingLoad={generation,metadata};
  try{
    const buffer=await getBytes();
    if(generation!==nextGeneration)return;
    if(buffer.byteLength>MAX_BYTES)throw new Error('The file exceeds the 32 MiB starter limit.');
    metadata.bytes=buffer.byteLength;
    worker.postMessage({type:'load',generation,buffer},[buffer]);
  }catch(error){
    if(generation!==nextGeneration)return;
    pendingLoad=null;setLoading(false);showError(error.message);renderSoon();
  }
}
function openSample(model){
  return loadBytes(async()=>{
    const response=await fetch(`/models/${model.path}`);
    if(!response.ok)throw new Error('The sample file could not be opened. Regenerate the model collection or choose a local STL.');
    return response.arrayBuffer();
  },{...model,sample:true,name:model.path.split('/').pop()});
}
function openFiles(files){
  if(files.length!==1){showError('Open one STL at a time. Your current model has been kept.');return;}
  const file=files[0];
  if(!/\.stl$/i.test(file.name)){showError('This starter opens STL files only. OBJ, 3MF, GLB and STEP are included for future milestones.');return;}
  if(file.size>MAX_BYTES){showError('The file exceeds the 32 MiB starter limit.');return;}
  loadBytes(()=>file.arrayBuffer(),{name:file.name,label:file.name.replace(/\.stl$/i,''),sample:false,bytes:file.size});
}
worker.onmessage=({data})=>{
  if(data.type==='loaded'){
    if(data.generation!==nextGeneration)return;
    worker.postMessage({type:'commit',generation:data.generation});
    stats=data.stats;active=pendingLoad.metadata;activeGeneration=data.generation;pendingLoad=null;
    $('units').value='1';setLoading(false);populateDetails();resetCamera();
  }else if(data.type==='frame'){
    rendering=false;
    if(data.generation===activeGeneration&&data.width===canvas.width&&data.height===canvas.height){
      ctx.putImageData(new ImageData(data.pixels,data.width,data.height),0,0);
      renderScale=data.scale;$('render-time').textContent=`${Math.round(data.ms)} ms`;updateScale();
    }
    if(dirty)renderSoon();
  }else if(data.type==='error'){
    if(data.operation==='render')rendering=false;
    if(data.generation===nextGeneration||data.generation===activeGeneration){
      setLoading(false);showError(data.message);pendingLoad=null;
    }
    if(data.operation==='load'&&stats)renderSoon();
  }
};
worker.onerror=()=>{rendering=false;setLoading(false);showError('The renderer could not start. Run server.py and use a current browser with JavaScript and web workers enabled.');};

$('open-file').addEventListener('click',()=>$('file-input').click());
$('file-input').addEventListener('change',event=>{if(event.target.files.length)openFiles(event.target.files);event.target.value='';});
$('dismiss-error').addEventListener('click',clearError);
$('search').addEventListener('input',buildLibrary);
for(const [id,filter] of [['filter-all',false],['filter-stl',true]])$(id).addEventListener('click',()=>{
  stlOnly=filter;for(const [other,value] of [['filter-all',!filter],['filter-stl',filter]]){$(other).classList.toggle('selected',value);$(other).setAttribute('aria-pressed',String(value));}buildLibrary();
});
$('units').addEventListener('change',showDimensions);
$('fit-view').addEventListener('click',()=>{view.zoom=1;view.panX=0;view.panY=0;renderSoon();});
$('view-preset').addEventListener('change',event=>resetCamera(event.target.value));
function toggle(key,id){view[key]=!view[key];$(id).classList.toggle('active',view[key]);$(id).setAttribute('aria-pressed',String(view[key]));renderSoon();}
$('toggle-grid').addEventListener('click',()=>toggle('grid','toggle-grid'));
$('toggle-wire').addEventListener('click',()=>toggle('wireframe','toggle-wire'));
canvas.addEventListener('contextmenu',event=>event.preventDefault());
canvas.addEventListener('pointerdown',event=>{
  if(!stats||event.button>2)return;
  canvas.focus();canvas.setPointerCapture(event.pointerId);drag={x:event.clientX,y:event.clientY,pan:event.button!==0||event.shiftKey};
});
canvas.addEventListener('pointermove',event=>{
  if(!drag)return;
  const dx=event.clientX-drag.x,dy=event.clientY-drag.y;
  if(drag.pan||event.shiftKey){view.panX+=dx*view.width/canvas.clientWidth;view.panY+=dy*view.height/canvas.clientHeight;}
  else{view.yaw-=dx*.008;view.pitch=Math.max(-Math.PI/2,Math.min(Math.PI/2,view.pitch+dy*.008));}
  drag.x=event.clientX;drag.y=event.clientY;renderSoon();
});
for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,()=>{drag=null;});
canvas.addEventListener('wheel',event=>{event.preventDefault();view.zoom=Math.max(.08,Math.min(30,view.zoom*Math.exp(-event.deltaY*.0015)));renderSoon();},{passive:false});
document.addEventListener('keydown',event=>{
  if(/INPUT|SELECT|TEXTAREA|BUTTON/.test(event.target.tagName)||event.ctrlKey||event.metaKey||event.altKey)return;
  if(event.key.toLowerCase()==='f'){$('fit-view').click();event.preventDefault();}
  if(event.key.toLowerCase()==='g')$('toggle-grid').click();
  if(event.key.toLowerCase()==='w')$('toggle-wire').click();
  const preset={'1':'iso','2':'front','3':'top','4':'right'}[event.key];if(preset)resetCamera(preset);
});
document.addEventListener('dragenter',event=>{if(event.dataTransfer.types.includes('Files')){event.preventDefault();dropDepth++;$('drop-overlay').hidden=false;}});
document.addEventListener('dragover',event=>{if(event.dataTransfer.types.includes('Files'))event.preventDefault();});
document.addEventListener('dragleave',()=>{dropDepth=Math.max(0,dropDepth-1);if(!dropDepth)$('drop-overlay').hidden=true;});
document.addEventListener('drop',event=>{event.preventDefault();dropDepth=0;$('drop-overlay').hidden=true;if(event.dataTransfer.files.length)openFiles(event.dataTransfer.files);});
new ResizeObserver(resize).observe($('viewport'));

try{
  const response=await fetch('/models/manifest.json');
  if(!response.ok)throw new Error('The sample manifest is missing. Run python tools/generate_models.py.');
  catalog=(await response.json()).models;buildLibrary();
  const initial=catalog.find(m=>m.id==='flanged-spool')||catalog.find(m=>m.format==='STL');
  if(initial)await openSample(initial);else{setLoading(false);$('model-status').textContent='Open an STL file to begin';}
}catch(error){setLoading(false);$('document-title').textContent='Model viewer';$('model-status').textContent='Local STL files can still be opened';showError(error.message);}
