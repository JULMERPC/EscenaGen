import React, {useEffect, useRef, useState} from 'react';
import './timeline.css';
import EditAssistant from './EditAssistant';
import VideoSurface, {type ContentRect} from './VideoSurface';
import TimelineRecovery from './TimelineRecovery';
import {useTimelineRecovery} from './useTimelineRecovery';
import type {Draft} from './recoveryStorage';
import {PreviewAudioBus} from './PreviewAudioBus';
import {transformDefaults,type ClipTransform} from './clipGeometry';
import './editor-upgrade.css';
import type {VideoMode} from './videoModes';
import {emptySelection,reconcileSelection,selectClip,moveSelected,stepSelected,duplicateSelected,trimSelected,clipsInRange,type ClipSelection} from './clipSelection';
import './clip-selection.css';
import {speechRanges,duckGain} from './audioEnvelope';
import SoundSuggestions from './SoundSuggestions';

type Asset = {id:string;name:string;kind:'video'|'audio';duration:number};
type Cut = {id:string;asset_id:string;start:number;end:number;framing:'cover'|'blur';source_volume:number}&ClipTransform;
type Track = {asset_id:string;offset:number;source_start:number;volume:number;fade_in:number;fade_out:number;muted:boolean;duration:number|null};
type Effect = Track & {id:string};
type Caption = {id:string;start:number;end:number;text:string};
export type Timeline = {version:1;output_format?:'vertical'|'horizontal';duck_music?:boolean;duck_level?:number;clips:Cut[];narration:Track|null;music:Track|null;effects:Effect[];captions:Caption[];caption_style:{enabled:boolean;font_size:number;margin_v:number;highlight:boolean}};
type Snapshot = {revision:number;timeline:Timeline;assets:Asset[]};
export type GenerationRequest={token:string;projectId:string;renderId:string;script_id?:string;script?:unknown};
type Scene = {id:string;media_id:string;idx:number;start_time:number;duration:number};
type Media = {id:string;filename:string;duration:number};
const uid=()=>crypto.randomUUID();
const track=(id:string):Track=>({asset_id:id,offset:0,source_start:0,volume:1,fade_in:0,fade_out:.2,muted:false,duration:null});
const stamp=(t:number)=>`${Math.floor(t/60).toString().padStart(2,'0')}:${(t%60).toFixed(1).padStart(4,'0')}`;
const round=(v:number)=>Math.round(v*1000)/1000;
async function request<T>(url:string,method='GET',body?:unknown):Promise<T>{
  const form=body instanceof FormData;
  const r=await fetch(url,{method,headers:body&&!form?{'Content-Type':'application/json'}:undefined,body:body?form?body:JSON.stringify(body):undefined});
  const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));return data;
}

function NumberField({label,value,onChange,min=0,max=600,step=.1,mixed=false}:{label:string;value:number;onChange:(n:number)=>void;min?:number;max?:number;step?:number;mixed?:boolean}){
  const [draft,setDraft]=useState<string|null>(null);
  function commit(e:React.FocusEvent<HTMLInputElement>){const raw=e.currentTarget.value,n=e.currentTarget.valueAsNumber;setDraft(null);if(raw!==''&&Number.isFinite(n)){const next=Math.min(max,Math.max(min,n));if(mixed||round(next)!==round(value))onChange(next);}}
  return <label>{label}<input type="number" min={min} max={max} step={step} value={draft??(mixed?'':round(value))} placeholder={mixed?'Valores distintos':undefined} title="Confirma con Intro o al salir del campo" onFocus={e=>setDraft(e.currentTarget.value)} onChange={e=>setDraft(e.target.value)} onBlur={commit} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();e.currentTarget.blur();}}}/></label>;
}

function Waveform({url}:{url:string}){
  const [peaks,setPeaks]=useState<number[]>([]);
  useEffect(()=>{let alive=true;void request<{peaks:number[]}>(url).then(v=>{if(alive)setPeaks(v.peaks);}).catch(()=>{});return()=>{alive=false;};},[url]);
  return <svg className="tl-waveform" viewBox="0 0 480 44" preserveAspectRatio="none" aria-hidden="true">{peaks.map((p,i)=><line key={i} x1={i*2} x2={i*2} y1={22-p*21} y2={22+p*21}/>)}</svg>;
}

export default function TimelineEditor({projectId,scenes,media,disabled,visible,videoMode,factsAndSources,generationRequest,onGenerationHandled,onOpenScript,onOpenMaterials,onExported,onActivityChange,onDirtyChange}:{projectId:string;scenes:Scene[];media:Media[];disabled:boolean;visible:boolean;videoMode:VideoMode;factsAndSources:string;generationRequest:GenerationRequest|null;onGenerationHandled:(token:string)=>void;onOpenScript:()=>void;onOpenMaterials:()=>void;onExported:()=>Promise<void>;onActivityChange:(busy:boolean)=>void;onDirtyChange:(dirty:boolean)=>void}){
  const base=`/api/projects/${projectId}/timeline`;
  const [doc,setDoc]=useState<Timeline|null>(null),[assets,setAssets]=useState<Asset[]>([]),[revision,setRevision]=useState(0);
  const [dirty,setDirty]=useState(false),[busy,setBusy]=useState(false),[message,setMessage]=useState(''),[error,setError]=useState(false);
  const [selection,setSelection]=useState<ClipSelection>(emptySelection),[multiSelect,setMultiSelect]=useState(false);
  const [marquee,setMarquee]=useState<{left:number;top:number;width:number;height:number}|null>(null);
  const selectionGesture=useRef<(()=>void)|null>(null),dragIds=useRef<string[]>([]);
  const [time,setTime]=useState(0),[playing,setPlaying]=useState(false),[zoom,setZoom]=useState(24),[safe,setSafe]=useState(true);
  const [,setShowCaptions]=useState(false),[effectId,setEffectId]=useState('');
  const [libraryTab,setLibraryTab]=useState<'media'|'scenes'|'audio'|'effects'|'captions'>('media');
  const [search,setSearch]=useState('');
  const [leftWidth,setLeftWidth]=useState(280),[rightWidth,setRightWidth]=useState(300);
  const [assistantOpen,setAssistantOpen]=useState(false);
  const [expanded,setExpanded]=useState(false);
  const [timelineHeight,setTimelineHeight]=useState(()=>Math.min(220,Math.max(150,Math.round(window.innerHeight*.23))));
  const [audioFocus,setAudioFocus]=useState<'narration'|'music'>('narration');
  const [contentRect,setContentRect]=useState<ContentRect|null>(null);
  const [mediaReady,setMediaReady]=useState(0);
  const stageRef=useRef<HTMLDivElement>(null),[monitorSize,setMonitorSize]=useState({width:180,height:320});
  const [previewAudio]=useState(()=>new PreviewAudioBus());
  useEffect(()=>()=>previewAudio.close(),[previewAudio]);
  const past=useRef<Timeline[]>([]),future=useRef<Timeline[]>([]),current=useRef(doc),transport=useRef({time:0,at:0});
  const sourceRef=useRef<HTMLVideoElement>(null),bgRef=useRef<HTMLVideoElement>(null),audioRefs=useRef<Record<string,HTMLAudioElement|null>>({});
  const locked=busy||disabled;
  const canvasRatio=doc?.output_format==='horizontal'?16/9:9/16;
  const recovery=useTimelineRecovery(projectId,doc,revision,dirty);
  const handledGeneration=useRef('');
  useEffect(()=>{
    const pending=generationRequest;
    if(!pending||pending.projectId!==projectId||handledGeneration.current===pending.token||!doc||locked)return;
    handledGeneration.current=pending.token;
    const before=doc;
    void act(async()=>{
      if(dirty){
        await request(`${base}/drafts/before-generation-${pending.token}`,'PUT',{revision,sequence:1,timeline:before});
      }
      const snapshot=await request<Snapshot&{notes:string}>(`${base}/generations/${pending.renderId}/load`,'POST',
        {revision,script_id:pending.script_id,script:pending.script});
      if(snapshot.revision!==revision||current.current!==before)throw Error('El montaje cambió durante la carga. Vuelve a llevar la generación.');
      edit(snapshot.timeline);setAssets(snapshot.assets);setSelected(snapshot.timeline.clips[0]?.id||'');setTime(0);setLibraryTab('media');
      setMessage(`Generación cargada como borrador. Revisa y pulsa Guardar montaje; puedes deshacer la carga completa.${snapshot.notes?' '+snapshot.notes:''}`);
      void recovery.refresh();
    }).finally(()=>onGenerationHandled(pending.token));
  },[generationRequest,projectId,doc,dirty,locked,revision,base]);
  useEffect(()=>{const stage=stageRef.current;if(!stage)return;const observer=new ResizeObserver(()=>{const css=getComputedStyle(stage),w=stage.clientWidth-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight),h=stage.clientHeight-parseFloat(css.paddingTop)-parseFloat(css.paddingBottom);const height=Math.max(20,Math.min(h,w/canvasRatio));setMonitorSize({width:height*canvasRatio,height});});observer.observe(stage);return()=>observer.disconnect();},[Boolean(doc),expanded,canvasRatio]);
  useEffect(()=>{const resize=()=>setTimelineHeight(h=>Math.min(h,Math.max(140,window.innerHeight*.35)));window.addEventListener('resize',resize);return()=>window.removeEventListener('resize',resize);},[]);
  useEffect(()=>{if(!visible){setPlaying(false);document.querySelectorAll<HTMLAudioElement>('.studio-library audio').forEach(a=>a.pause());}},[visible]);
  useEffect(()=>{void request<Snapshot>(base).then(s=>setAssets(s.assets)).catch(()=>{});},[base,media.length]);
  useEffect(()=>{if(!visible)setExpanded(false);const close=(e:KeyboardEvent)=>{if(e.key==='Escape')setExpanded(false);};window.addEventListener('keydown',close);return()=>window.removeEventListener('keydown',close);},[visible]);
  current.current=doc;
  useEffect(()=>onDirtyChange(dirty),[dirty,onDirtyChange]);
  const total=doc?.clips.reduce((sum,c)=>sum+c.end-c.start,0)||0;
  let cursor=0;
  const placed=(doc?.clips||[]).map(c=>{const at=cursor;cursor+=c.end-c.start;return {...c,at};});
  const active=placed.find(c=>time>=c.at&&time<c.at+c.end-c.start)|| (time>=total?placed.at(-1):undefined);
  const selectedClips=placed.filter(c=>selection.ids.includes(c.id));
  const selectedIds=selectedClips.map(c=>c.id),selected=selectedIds.includes(selection.primary)?selection.primary:selectedIds[0]||'';
  const chosen=placed.find(c=>c.id===selected);
  const multiple=selectedClips.length>1;
  const mixed=(field:keyof Cut,fallback:unknown=0)=>selectedClips.some(c=>(c[field]??fallback)!==(chosen?.[field]??fallback));
  function setSelected(id:string){setSelection(id?{ids:[id],primary:id,anchor:id}:emptySelection);}
  useEffect(()=>{setSelection(s=>{const next=reconcileSelection(doc?.clips||[],s);return JSON.stringify(next)===JSON.stringify(s)?s:next;});},[doc?.clips]);
  useEffect(()=>()=>selectionGesture.current?.(),[]);
  useEffect(()=>{let alive=true;setContentRect(null);if(active)void request<ContentRect>(`${base}/assets/${active.asset_id}/framing`).then(r=>{if(alive)setContentRect(r);}).catch(()=>{});return()=>{alive=false;};},[base,active?.asset_id]);
  const asset=(id:string)=>assets.find(a=>a.id===id);
  const file=(id:string)=>`${base}/assets/${id}/file`;
  const thumb=(id:string,t:number)=>`${base}/assets/${id}/thumbnail?time=${t.toFixed(1)}`;
  async function act(fn:()=>Promise<void>){onActivityChange(true);setBusy(true);setError(false);setPlaying(false);try{await fn();}catch(e){setMessage(e instanceof Error?e.message:String(e));setError(true);}finally{setBusy(false);onActivityChange(false);}}
  function accept(s:Snapshot){setDoc(s.timeline);setRevision(s.revision);if(s.assets)setAssets(s.assets);setDirty(false);past.current=[];future.current=[];setSelected(s.timeline.clips[0]?.id||'');setTime(0);}
  useEffect(()=>{let alive=true;void request<Snapshot>(base).then(s=>{if(alive)accept(s);}).catch(e=>{if(alive){setMessage(String(e));setError(true);}});return()=>{alive=false;};},[base]);
  function edit(next:Timeline){if(!current.current)return;past.current.push(current.current);if(past.current.length>80)past.current.shift();future.current=[];setDoc(next);setDirty(true);setPlaying(false);}
  function undo(){if(!current.current||!past.current.length)return;future.current.push(current.current);setDoc(past.current.pop()!);setDirty(true);setPlaying(false);}
  function redo(){if(!current.current||!future.current.length)return;past.current.push(current.current);setDoc(future.current.pop()!);setDirty(true);setPlaying(false);}
  function seek(t:number){setTime(Math.max(0,Math.min(total,t)));transport.current={time:t,at:performance.now()};}
  useEffect(()=>{if(!playing)return;transport.current={time,at:performance.now()};let handle=0;function tick(now:number){const value=transport.current.time+(now-transport.current.at)/1000;if(value>=total){setTime(total);setPlaying(false);return;}setTime(value);handle=requestAnimationFrame(tick);}handle=requestAnimationFrame(tick);return()=>cancelAnimationFrame(handle);},[playing,total]);
  // Each source is sought from the composition clock; audio continues across picture cuts.
  useEffect(()=>{
    function sync(el:HTMLMediaElement|null,t:number,run:boolean,volume:number,route=true){if(!el)return;try{if(route)previewAudio.volume(el,volume,run);else el.volume=0;}catch{setPlaying(false);setError(true);setMessage('No se pudo iniciar el audio del visor. Recarga el editor para volver a intentarlo.');return;}if(Math.abs(el.currentTime-t)>.18)el.currentTime=Math.max(0,t);if(run){if(el.paused)void el.play().catch(()=>{setPlaying(false);setError(true);setMessage('No se pudo reproducir un recurso. Revisa que el archivo siga disponible.');});}else el.pause();}
    const pos=active?active.start+Math.max(0,Math.min(time-active.at,active.end-active.start-.001)):0;
    sync(sourceRef.current,pos,playing,active?.source_volume||0);sync(bgRef.current,pos,playing,0,false);
    const tracks:[string,Track|null][]=[['narration',doc?.narration||null],['music',doc?.music||null],...(doc?.effects||[]).map(e=>[e.id,e] as [string,Track])];
    for(const [key,tr] of tracks){if(!tr)continue;const a=asset(tr.asset_id);if(!a)continue;const elapsed=time-tr.offset;const remaining=a.duration-tr.source_start;const length=Math.min(tr.duration??Infinity,key==='music'?Infinity:remaining);let local=elapsed;if(key==='music'&&remaining>0)local=elapsed%remaining;const live=elapsed>=0&&elapsed<length&&!tr.muted;const fadeIn=tr.fade_in?Math.min(1,Math.max(0,elapsed/tr.fade_in)):1;const end=Math.min(total-tr.offset,length);const fadeOut=tr.fade_out?Math.min(1,Math.max(0,(end-elapsed)/tr.fade_out)):1;const duck=key==='music'&&doc?.duck_music?duckGain(time,speechRanges(doc,total,id=>asset(id)?.duration||0),doc.duck_level??.3):1;sync(audioRefs.current[key],tr.source_start+Math.max(0,local),playing&&live,live?tr.volume*fadeIn*fadeOut*duck:0);}
  },[time,playing,active?.id,doc,assets,mediaReady]);
  useEffect(()=>{if(!dirty)return;const warn=(e:BeforeUnloadEvent)=>e.preventDefault();window.addEventListener('beforeunload',warn);return()=>window.removeEventListener('beforeunload',warn);},[dirty]);
  async function save(){if(!doc)return;const result=await request<Snapshot>(base,'PUT',{revision,timeline:doc});setRevision(result.revision);setDirty(false);setMessage('Montaje guardado');}
  useEffect(()=>{function key(e:KeyboardEvent){const target=e.target as HTMLElement;if(target.closest('input,textarea,select,[role=dialog],[contenteditable=true]')||locked||!visible)return;if(e.code==='Space'){if(target.closest('button,audio,video'))return;e.preventDefault();if(total){if(time>=total)seek(0);setPlaying(p=>!p);}}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();e.shiftKey?redo():undo();}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'){e.preventDefault();void act(save);}if(target.closest('.tl-picture,.studio-timeline-top')){if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='a'){e.preventDefault();selectAll();}if(e.key==='Escape'&&!expanded)setSelected('');if((e.key==='Delete'||e.key==='Backspace')&&selectedIds.length){e.preventDefault();removeClips();}}}window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key);});
  function changeCut(id:string,patch:Partial<Cut>){if(!doc)return;edit({...doc,clips:doc.clips.map(c=>c.id===id?{...c,...patch}:c)});}
  function changeSelected(patch:Partial<Cut>){if(!doc||!chosen||locked)return;edit({...doc,clips:doc.clips.map(c=>selectedIds.includes(c.id)?{...c,...patch}:c)});}
  function frameChange(patch:Partial<Cut>){if(!chosen)return;changeSelected(patch);if(!selectedIds.includes(active?.id||''))seek(chosen.at);}
  function frameAll(){if(!doc||!chosen)return;const patch={...transformDefaults,...Object.fromEntries(Object.keys(transformDefaults).map(k=>[k,chosen[k as keyof ClipTransform]??transformDefaults[k as keyof ClipTransform]])),framing:chosen.framing};edit({...doc,clips:doc.clips.map(c=>c.asset_id===chosen.asset_id?{...c,...patch}:c)});setMessage('Encuadre aplicado a los planos del mismo video.');}
  function selectAll(){if(!doc||locked)return;const ids=doc.clips.map(c=>c.id);setSelection({ids,primary:ids.includes(selected)?selected:ids[0]||'',anchor:ids[0]||''});setLibraryTab('media');}
  function pickClip(c:Cut&{at:number},event:{ctrlKey:boolean;metaKey:boolean;shiftKey:boolean}){if(locked)return;setSelection(s=>selectClip(doc?.clips||[],s,c.id,multiSelect||event.ctrlKey||event.metaKey,event.shiftKey));if(libraryTab==='effects'||libraryTab==='audio')setLibraryTab('media');seek(c.at);}
  function moveClips(direction:-1|1){if(!doc||locked)return;const clips=stepSelected(doc.clips,selectedIds,direction);if(clips!==doc.clips)edit({...doc,clips});}
  function copyClips(){if(!doc||locked)return;const result=duplicateSelected(doc.clips,selectedIds,uid);if(!result.ids.length)return;edit({...doc,clips:result.clips});setSelection({ids:result.ids,primary:result.ids[0],anchor:result.ids[0]});setMessage(`${result.ids.length} planos duplicados. Puedes deshacer la operación completa.`);}
  function removeClips(){if(!doc||locked)return;const count=selectedIds.length;if(!count)return;const first=doc.clips.findIndex(c=>c.id===selectedIds[0]),clips=doc.clips.filter(c=>!selectedIds.includes(c.id));edit({...doc,clips});setSelected(clips[Math.min(first,clips.length-1)]?.id||'');setMessage(`${count} planos eliminados. Puedes deshacer la operación completa.`);}
  function extractSelectedAudio(){if(!doc||!chosen||locked)return;const effects=selectedClips.map(c=>({...track(c.asset_id),id:uid(),offset:round(multiple?c.at:time),source_start:c.start,duration:c.end-c.start}));edit({...doc,effects:[...doc.effects,...effects]});setEffectId(effects[0].id);setLibraryTab('effects');}
  function beginMarquee(e:React.PointerEvent<HTMLDivElement>){
    if(locked||!doc||e.button!==0||(e.target as HTMLElement).closest('.tl-cut'))return;
    e.preventDefault();e.currentTarget.focus();selectionGesture.current?.();
    const lane=e.currentTarget,box=lane.getBoundingClientRect(),scroll=lane.closest('.tl-scroll')!,initialScroll=scroll.scrollLeft;
    const x=e.clientX-box.left,y=e.clientY-box.top,add=e.ctrlKey||e.metaKey||e.shiftKey||multiSelect,initial=selection;let moved=false;
    lane.setPointerCapture(e.pointerId);
    const move=(ev:PointerEvent)=>{if(ev.pointerId!==e.pointerId)return;const localX=Math.max(0,Math.min(lane.clientWidth,ev.clientX-box.left+scroll.scrollLeft-initialScroll)),localY=Math.max(0,Math.min(lane.clientHeight,ev.clientY-box.top));if(Math.abs(localX-x)<3&&Math.abs(localY-y)<3&&!moved)return;moved=true;setMarquee({left:Math.min(x,localX),top:Math.min(y,localY),width:Math.abs(localX-x),height:Math.abs(localY-y)});const hits=Math.max(y,localY)>8?clipsInRange(doc.clips,x/zoom,localX/zoom):[];const ids=add?[...initial.ids,...hits]:hits;setSelection(reconcileSelection(doc.clips,{ids,primary:hits.at(-1)||initial.primary,anchor:hits[0]||initial.anchor}));};
    const clean=()=>{lane.removeEventListener('pointermove',move);lane.removeEventListener('pointerup',up);lane.removeEventListener('pointercancel',cancel);lane.removeEventListener('lostpointercapture',cancel);if(lane.hasPointerCapture(e.pointerId))lane.releasePointerCapture(e.pointerId);setMarquee(null);selectionGesture.current=null;};
    const up=(ev:PointerEvent)=>{if(ev.pointerId!==e.pointerId)return;if(!moved&&!add)setSelected('');clean();};
    const cancel=()=>{setSelection(initial);clean();};
    lane.addEventListener('pointermove',move);lane.addEventListener('pointerup',up);lane.addEventListener('pointercancel',cancel);lane.addEventListener('lostpointercapture',cancel);selectionGesture.current=clean;
  }
  function split(){if(!doc||!active)return;const at=active.start+time-active.at;if(at-active.start<.1||active.end-at<.1){setMessage('Coloca el cursor al menos 0.1 s dentro del plano para dividirlo.');return;}const second={...active,id:uid(),start:round(at)};const {at:_,...clean}=second;edit({...doc,clips:doc.clips.flatMap(c=>c.id===active.id?[{...c,end:round(at)},clean]:[c])});setSelected(clean.id);setLibraryTab('media');}
  function trim(e:React.PointerEvent,cut:Cut,edge:'start'|'end'){
    e.preventDefault();e.stopPropagation();if(locked||!doc)return;selectionGesture.current?.();const ids=selectedIds.includes(cut.id)?selectedIds:[cut.id];if(!selectedIds.includes(cut.id))setSelected(cut.id);setPlaying(false);const initial=doc,x=e.clientX,wasDirty=dirty;let changed=false;
    const onMove=(ev:PointerEvent)=>{const clips=trimSelected(initial.clips,ids,edge,(ev.clientX-x)/zoom,id=>asset(id)?.duration);changed=clips!==initial.clips;setDoc(changed?{...initial,clips}:initial);setDirty(changed||wasDirty);};
    const clean=()=>{window.removeEventListener('pointermove',onMove);window.removeEventListener('pointerup',onUp);window.removeEventListener('pointercancel',cancel);selectionGesture.current=null;};
    const onUp=()=>{clean();if(changed){past.current.push(initial);future.current=[];setDirty(true);}};
    const cancel=()=>{clean();setDoc(initial);setDirty(wasDirty);};window.addEventListener('pointermove',onMove);window.addEventListener('pointerup',onUp,{once:true});window.addEventListener('pointercancel',cancel,{once:true});selectionGesture.current=clean;
  }
  function dragEffect(e:React.PointerEvent,effect:Effect){
    if(locked||!doc)return;e.preventDefault();setPlaying(false);setEffectId(effect.id);setDirty(true);const initial=doc,x=e.clientX;
    const onMove=(ev:PointerEvent)=>{const offset=round(Math.max(0,Math.min(total,effect.offset+(ev.clientX-x)/zoom)));setDoc({...initial,effects:initial.effects.map(s=>s.id===effect.id?{...s,offset}:s)});};
    const onUp=()=>{window.removeEventListener('pointermove',onMove);window.removeEventListener('pointerup',onUp);past.current.push(initial);future.current=[];setDirty(true);};window.addEventListener('pointermove',onMove);window.addEventListener('pointerup',onUp,{once:true});
  }
  async function upload(file:File,role:'narration'|'music'|'effect'){
    const form=new FormData();form.append('file',file);form.append('role',role);const a=await request<Asset>(`${base}/assets`,'POST',form);setAssets(old=>[...old,a]);if(!doc)return;
    if(role==='effect'){const effect={...track(a.id),id:uid(),offset:round(time),duration:Math.min(a.duration,Math.max(.1,total-time))};edit({...doc,effects:[...doc.effects,effect]});setEffectId(effect.id);setLibraryTab('effects');}
    else edit({...doc,[role]:{...track(a.id),volume:role==='music'?.22:1}});
    setMessage('Audio añadido al montaje');
  }
  async function addPreset(preset:string){
    const a=await request<Asset>(`${base}/effects/${preset}`,'POST',{});setAssets(old=>old.some(v=>v.id===a.id)?old:[...old,a]);if(!doc)return;const e:Effect={...track(a.id),id:uid(),offset:round(time),duration:a.duration};edit({...doc,effects:[...doc.effects,e]});setEffectId(e.id);setLibraryTab('effects');setMessage('Efecto añadido en el cursor');
  }
  async function exportVideo(){if(!doc)return;let job=await request<{id:string;revision:number;status:string;message:string;progress:number}>(`${base}/export`,'POST',{revision,timeline:doc});setRevision(job.revision);setDirty(false);while(true){const next=await request<{status:string;message:string;progress:number}>(`/api/jobs/${job.id}`);setMessage(`${next.message||'Exportando'} · ${Math.round(next.progress*100)} %`);if(next.status==='error'||next.status==='cancelled')throw Error(next.message);if(next.status==='done')break;await new Promise(r=>setTimeout(r,1200));}setMessage('Video exportado. Lo encontrarás en Videos generados.');await onExported();}
  function trackFields(key:'narration'|'music',tr:Track){if(!doc)return null;const update=(patch:Partial<Track>)=>edit({...doc,[key]:{...tr,...patch}});return <div className="tl-track-controls"><select aria-label={`Recurso de ${key==='music'?'música':'narración'}`} value={tr.asset_id} onChange={e=>update({asset_id:e.target.value,source_start:0})}>{assets.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select><NumberField label="Entrada en montaje (s)" value={tr.offset} onChange={offset=>update({offset})}/><NumberField label="Recorte del audio (s)" value={tr.source_start} max={(asset(tr.asset_id)?.duration||1)-.01} onChange={source_start=>update({source_start})}/><NumberField label="Volumen (%)" value={tr.volume*100} max={200} step={5} onChange={v=>update({volume:v/100})}/><NumberField label="Entrada suave (s)" value={tr.fade_in} max={10} onChange={fade_in=>update({fade_in})}/><NumberField label="Salida suave (s)" value={tr.fade_out} max={10} onChange={fade_out=>update({fade_out})}/><label className="inline"><input type="checkbox" checked={tr.muted} onChange={e=>update({muted:e.target.checked})}/>Silenciar</label><button onClick={()=>edit({...doc,[key]:null})}>Quitar pista</button></div>;}
  function receiveAssistant(snapshot:{revision:number;timeline:Timeline}){
    if(current.current)past.current.push(current.current);future.current=[];
    setDoc(snapshot.timeline);setRevision(snapshot.revision);setDirty(false);setPlaying(false);
    setSelected(snapshot.timeline.clips[0]?.id||'');setTime(0);setMessage('Montaje actualizado por el asistente');
  }
  function recoverDraft(draft:Draft){
    if(locked)return;
    if(dirty&&!window.confirm('Ya tienes cambios en el editor. ¿Quieres cargar este borrador? Podrás deshacerlo.'))return;
    if(draft.revision!==revision&&!window.confirm('El montaje guardado cambió desde este borrador. Se cargará para revisar; guardar después creará una nueva versión. ¿Continuar?'))return;
    edit(draft.timeline);recovery.markRecovered(draft);setSelected(draft.timeline.clips[0]?.id||'');setTime(0);setMessage('Borrador recuperado. Revisa el montaje antes de guardarlo.');
  }
  async function recoverVersion(version:number){
    if(dirty&&!window.confirm('Cargarás una versión anterior sobre la edición actual. Podrás deshacerlo. ¿Continuar?'))return;
    const saved=await request<{timeline:Timeline}>(`${base}/history/${version}`);
    edit(saved.timeline);setSelected(saved.timeline.clips[0]?.id||'');setTime(0);setMessage(`Versión ${version} cargada como borrador. El montaje guardado se conserva.`);
  }
  if(!doc)return <section className="tl-editor"><h3>Editor de línea de tiempo</h3><p>{message||'Cargando montaje…'}</p></section>;
  const currentCaption=doc.caption_style.enabled?doc.captions.find(c=>c.start<=time&&c.end>time):null;
  const effect=doc.effects.find(e=>e.id===effectId);
  const width=Math.max(700,total*zoom);
  function resizePanel(e:React.PointerEvent,side:'left'|'right'){
    e.preventDefault();const x=e.clientX,initial=side==='left'?leftWidth:rightWidth;
    const move=(ev:PointerEvent)=>{const v=Math.min(420,Math.max(230,initial+(ev.clientX-x)*(side==='left'?1:-1)));side==='left'?setLeftWidth(v):setRightWidth(v);};
    const up=()=>{window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',up);};window.addEventListener('pointermove',move);window.addEventListener('pointerup',up,{once:true});
  }
  function resizeTimeline(e:React.PointerEvent){
    e.preventDefault();const y=e.clientY,initial=timelineHeight;
    const move=(ev:PointerEvent)=>setTimelineHeight(Math.max(130,Math.min(400,initial+y-ev.clientY)));
    const up=()=>{window.removeEventListener('pointermove',move);window.removeEventListener('pointerup',up);};window.addEventListener('pointermove',move);window.addEventListener('pointerup',up,{once:true});
  }
  function addSource(a:Asset,start=0,end=Math.min(5,a.duration)){
    if(!doc||locked||end-start<.1)return;const cut:Cut={id:uid(),asset_id:a.id,start,end,framing:'blur',source_volume:0};edit({...doc,clips:[...doc.clips,cut]});setSelected(cut.id);
  }
  return <section className={`tl-editor ${expanded?'studio-editor-expanded':''}`} aria-label="Editor de línea de tiempo">
    <div className="tl-heading"><div><h3>MONTAJE <span className="tl-version">SECUENCIA 01</span></h3><p className="muted">{stamp(total)} · {doc.clips.length} planos · {dirty?'Cambios sin guardar':`Guardado · versión ${revision}`}</p></div><div className="tl-toolbar">
    <TimelineRecovery drafts={recovery.drafts} history={recovery.history} status={recovery.status} revision={revision} locked={locked} onRecover={recoverDraft} onDiscard={recovery.discard} onVersion={recoverVersion} onRefresh={recovery.refresh}/>
    <button className="assistant-toggle" disabled={locked} aria-pressed={assistantOpen} onClick={()=>{setPlaying(false);setAssistantOpen(v=>!v);}}>✦ Asistente</button><button disabled={locked||dirty} onClick={()=>void act(async()=>{accept(await request<Snapshot>(base));setMessage('Montaje recargado');})}>Recargar montaje</button><button disabled={locked||!past.current.length} onClick={undo}>Deshacer</button><button disabled={locked||!future.current.length} onClick={redo}>Rehacer</button><button disabled={locked} onClick={()=>void act(save)}>Guardar montaje</button><button className="primary" disabled={locked||!doc.clips.length} onClick={()=>void act(exportVideo)}>Exportar montaje</button></div></div>
    {message&&<p role={error?'alert':'status'} className={`tl-message ${error?'error':''}`}>{message}</p>}

    <fieldset disabled={locked} className="tl-fieldset">
    <div className="studio-editor-grid" style={{gridTemplateColumns:`${leftWidth}px 5px minmax(240px,1fr) 5px ${rightWidth}px`}}>
      <aside className="studio-library" aria-label="Biblioteca de materiales">
        <div className="studio-pane-heading"><span>BIBLIOTECA</span><button onClick={onOpenMaterials}>+ Importar</button></div>
        <div className="studio-library-tabs" role="tablist" aria-label="Tipo de material">{([['media','Videos'],['scenes','Escenas'],['audio','Audio'],['effects','Efectos'],['captions','Textos']] as const).map(([id,label])=><button key={id} role="tab" aria-selected={libraryTab===id} onClick={()=>setLibraryTab(id)}>{label}</button>)}</div>
        {(libraryTab==='media'||libraryTab==='scenes')&&<label className="studio-search"><span>⌕</span><input aria-label="Buscar material" placeholder="Buscar en tu biblioteca…" value={search} onChange={e=>setSearch(e.target.value)}/></label>}
        <div className="studio-library-content">
          <div hidden={libraryTab!=='media'}><div className="studio-library-caption">VIDEOS DEL PROYECTO <span>{assets.filter(a=>a.kind==='video').length}</span></div>
            <div className="studio-asset-grid">{assets.filter(a=>a.kind==='video'&&a.name.toLowerCase().includes(search.toLowerCase())).map(a=><button key={a.id} className="studio-asset" title={`Añadir ${a.name}`} draggable onDragStart={e=>e.dataTransfer.setData('application/x-recap-source',JSON.stringify({id:a.id,start:0,end:Math.min(5,a.duration)}))} onClick={()=>addSource(a)}><div className="studio-asset-image"><img loading="lazy" src={thumb(a.id,0)} alt=""/><span>{stamp(a.duration)}</span><b>＋</b></div><strong>{a.name}</strong><small>VIDEO · {a.kind==='video'?'Añadir plano':''}</small></button>)}</div>
            {!assets.some(a=>a.kind==='video')&&<div className="studio-empty">Importa tu primer tráiler para comenzar.<button onClick={onOpenMaterials}>Importar material</button></div>}
            {!revision&&<button className="studio-import-render" onClick={()=>void act(async()=>{accept(await request<Snapshot>(`${base}/from-render`,'POST',{}));setMessage('Video importado. Sus subtítulos están integrados en la imagen.');})}>Editar el último video generado</button>}
            <p className="muted">Arrastra un video a la línea de tiempo o pulsa su miniatura para añadirlo.</p>
          </div>
          <div hidden={libraryTab!=='scenes'}><div className="studio-library-caption">ESCENAS DETECTADAS <span>{scenes.length}</span></div><div className="studio-asset-grid">{scenes.filter(s=>(media.find(m=>m.id===s.media_id)?.filename||'').toLowerCase().includes(search.toLowerCase())).map(s=>{const a=assets.find(a=>a.name===media.find(m=>m.id===s.media_id)?.filename);return a?<button key={s.id} className="studio-asset" title={`${a.name} · ${stamp(s.start_time)}`} draggable onDragStart={e=>e.dataTransfer.setData('application/x-recap-source',JSON.stringify({id:a.id,start:s.start_time,end:Math.min(a.duration,s.start_time+s.duration)}))} onClick={()=>addSource(a,s.start_time,Math.min(a.duration,s.start_time+s.duration))}><div className="studio-asset-image"><img loading="lazy" src={`/api/scenes/${s.id}/thumbnail`} alt=""/><span>{s.duration.toFixed(1)} s</span><b>＋</b></div><strong>Escena {s.idx+1}</strong><small>{a.name}</small></button>:null;})}</div>{!scenes.length&&<div className="studio-empty">Detecta escenas desde Materiales para verlas aquí.<button onClick={onOpenMaterials}>Preparar escenas</button></div>}</div>
          <div hidden={libraryTab!=='audio'}><div className="studio-library-caption">PISTAS DE AUDIO</div><div className="studio-audio-selector"><button aria-pressed={audioFocus==='narration'} onClick={()=>setAudioFocus('narration')}>♬ Narración</button><button aria-pressed={audioFocus==='music'} onClick={()=>setAudioFocus('music')}>♫ Música</button></div><label className="studio-upload">+ Cargar {audioFocus==='music'?'música':'narración'}<input type="file" accept="audio/*,.wav,.mp3,.flac" onChange={e=>{const f=e.target.files?.[0];if(f)void act(()=>upload(f,audioFocus));e.target.value='';}}/></label><p className="muted">Selecciona una pista para ajustar su volumen y sus tiempos en el inspector.</p>{assets.filter(a=>a.kind==='audio').map(a=><div className="studio-audio-asset" key={a.id}><strong>♫ {a.name}</strong><small>{stamp(a.duration)}</small><audio controls preload="none" src={file(a.id)} onPlay={()=>setPlaying(false)}/><button onClick={()=>edit({...doc,[audioFocus]:{...track(a.id),volume:audioFocus==='music'?.22:1}})}>Usar como {audioFocus==='music'?'música':'narración'}</button></div>)}</div>
          <div hidden={libraryTab!=='effects'}><SoundSuggestions key={projectId} projectId={projectId} document={doc} disabled={locked} onAdd={(a,offset,volume)=>{setAssets(old=>old.some(v=>v.id===a.id)?old:[...old,{...a,kind:'audio'}]);const effect={...track(a.id),id:uid(),offset,duration:a.duration,volume};edit({...doc,effects:[...doc.effects,effect]});setEffectId(effect.id);setMessage('Efecto añadido. Escucha el montaje; puedes deshacerlo.');}}/>    <details open><summary>Efectos de sonido · pitidos, golpes y ambientes</summary><p className="muted">El audio original se activa en cada plano. Carga aquí sonidos adicionales y colócalos en el segundo deseado; se pueden superponer.</p><div className="tl-toolbar"><button onClick={()=>void act(()=>addPreset('beep'))}>+ Pitido agudo</button><button onClick={()=>void act(()=>addPreset('hit'))}>+ Golpe grave</button><button onClick={()=>void act(()=>addPreset('riser'))}>+ Barrido de tensión</button></div><label>Añadir efecto en el cursor<input type="file" accept="audio/*,.wav,.mp3,.flac" onChange={e=>{const f=e.target.files?.[0];if(f)void act(()=>upload(f,'effect'));e.target.value='';}}/></label><div className="tl-toolbar">{doc.effects.map(e=><button key={e.id} onClick={()=>setEffectId(e.id)} aria-pressed={e.id===effectId}>{asset(e.asset_id)?.name} · {stamp(e.offset)}</button>)}</div></details></div>
          <div hidden={libraryTab!=='captions'}>    <details open={true}><summary>Subtítulos · texto, tiempos y estilo</summary><div className="tl-track-controls"><label className="inline"><input type="checkbox" checked={doc.caption_style.enabled} onChange={e=>edit({...doc,caption_style:{...doc.caption_style,enabled:e.target.checked}})}/>Mostrar subtítulos</label><NumberField label="Tamaño de letra" value={doc.caption_style.font_size} min={32} max={110} step={1} onChange={font_size=>edit({...doc,caption_style:{...doc.caption_style,font_size}})}/><NumberField label="Distancia al borde inferior" value={doc.caption_style.margin_v} min={180} max={1100} step={10} onChange={margin_v=>edit({...doc,caption_style:{...doc.caption_style,margin_v}})}/><label className="inline"><input type="checkbox" checked={doc.caption_style.highlight} onChange={e=>edit({...doc,caption_style:{...doc.caption_style,highlight:e.target.checked}})}/>Última palabra amarilla</label><button disabled={!total} onClick={()=>edit({...doc,captions:[...doc.captions,{id:uid(),start:round(Math.min(time,Math.max(0,total-.2))),end:round(Math.min(total,time+2)),text:'Tu texto aquí'}]})}>Añadir subtítulo en el cursor</button></div><p className="muted">Al recortar o mover planos, los subtítulos mantienen su tiempo con la narración. Ajusta los que queden fuera del montaje antes de exportar.</p><div className="tl-caption-list">{doc.captions.map(c=><div key={c.id} className={c.end>total?'tl-invalid':''}><NumberField label="Desde (s)" value={c.start} max={c.end-.01} onChange={start=>edit({...doc,captions:doc.captions.map(v=>v.id===c.id?{...v,start}:v)})}/><NumberField label="Hasta (s)" value={c.end} min={c.start+.01} onChange={end=>edit({...doc,captions:doc.captions.map(v=>v.id===c.id?{...v,end}:v)})}/><label>Texto<input maxLength={250} value={c.text} onChange={e=>edit({...doc,captions:doc.captions.map(v=>v.id===c.id?{...v,text:e.target.value}:v)})}/></label><button onClick={()=>seek(c.start)}>Ver</button><button onClick={()=>edit({...doc,captions:doc.captions.filter(v=>v.id!==c.id)})}>Quitar</button></div>)}</div></details>
</div>
        </div>
      </aside>
      <div role="separator" aria-label="Ancho de biblioteca" aria-orientation="vertical" tabIndex={0} className="studio-resize" onPointerDown={e=>resizePanel(e,'left')} onKeyDown={e=>{if(e.key==='ArrowRight')setLeftWidth(w=>Math.min(420,w+10));if(e.key==='ArrowLeft')setLeftWidth(w=>Math.max(230,w-10));}}/>
      <div className="tl-preview-column"><div className="studio-pane-heading"><span>VISOR DEL MONTAJE</span><select aria-label="Formato del montaje" value={doc.output_format||'vertical'} onChange={e=>edit({...doc,output_format:e.target.value as 'vertical'|'horizontal'})}><option value="vertical">Vertical 9:16</option><option value="horizontal">Horizontal 16:9</option></select><button aria-pressed={expanded} onClick={()=>setExpanded(v=>!v)}>{expanded?'Restaurar espacio de trabajo ×':'Ampliar visor y línea de tiempo ⤢'}</button></div><div className="studio-monitor-stage" ref={stageRef}><div className="tl-preview" style={{width:monitorSize.width,height:monitorSize.height,aspectRatio:String(canvasRatio)}}>
      {active?<><VideoSurface key={`bg-${active.asset_id}`} src={file(active.asset_id)} videoRef={bgRef} rect={contentRect} transform={active} canvasRatio={canvasRatio} fill="cover" background hidden={active.framing!=='blur'} onReady={()=>setMediaReady(v=>v+1)}/><VideoSurface key={active.asset_id} src={file(active.asset_id)} videoRef={sourceRef} rect={contentRect} transform={active} canvasRatio={canvasRatio} fill={active.framing==='blur'?'contain':'cover'} onReady={()=>setMediaReady(v=>v+1)}/></>:<p>Añade un plano para previsualizar</p>}
      {safe&&<div className="tl-safe"><span>Zona de texto</span></div>}
      {currentCaption&&<div className="tl-preview-caption" style={{bottom:`${doc.caption_style.margin_v/1920*100}%`,fontSize:`${doc.caption_style.font_size/1920*monitorSize.height}px`}}>{doc.caption_style.highlight?<>{currentCaption.text.split(' ').slice(0,-1).join(' ')} <mark>{currentCaption.text.split(' ').at(-1)}</mark></>:currentCaption.text}</div>}
    </div></div><div className="tl-transport"><button aria-label="Ir al inicio" onClick={()=>seek(0)}>↤</button><button aria-label="Fotograma anterior" onClick={()=>seek(time-1/30)}>‹</button><button disabled={!total} onClick={()=>{if(time>=total)seek(0);setPlaying(p=>!p);}}>{playing?'Pausar':'Reproducir'}</button><button aria-label="Fotograma siguiente" onClick={()=>seek(time+1/30)}>›</button><button aria-label="Ir al final" onClick={()=>seek(total)}>↦</button><output>{stamp(time)} / {stamp(total)}</output><label className="inline"><input type="checkbox" checked={safe} onChange={e=>setSafe(e.target.checked)}/>Guías</label></div><p className="muted">Vista previa de edición. El MP4 exportado aplica el encuadre, la mezcla y los subtítulos.</p></div>

      <div role="separator" aria-label="Ancho de inspector" aria-orientation="vertical" tabIndex={0} className="studio-resize" onPointerDown={e=>resizePanel(e,'right')} onKeyDown={e=>{if(e.key==='ArrowLeft')setRightWidth(w=>Math.min(420,w+10));if(e.key==='ArrowRight')setRightWidth(w=>Math.max(230,w-10));}}/>
      <aside className="studio-properties" aria-label="Propiedades del elemento">
        <div hidden={libraryTab==='audio'||(libraryTab==='effects'&&Boolean(effect))}>    <div className="tl-inspector"><div className="studio-pane-heading"><span>INSPECTOR</span><span className="studio-property-badge">VIDEO / AUDIO</span></div><h4>{multiple?`${selectedClips.length} planos seleccionados`:chosen?'Plano seleccionado':'Selecciona un plano'}</h4>{chosen&&<>
      {multiple?<p className="tl-batch-notice">Los cambios se aplican a los {selectedClips.length} planos seleccionados. «Valores distintos» indica propiedades que aún no coinciden.</p>:<p>{asset(chosen.asset_id)?.name}</p>}
      <div className="framing-controls"><h4>Escala y encuadre</h4><label>Encuadre<select value={mixed('framing')?'mixed':chosen.framing} onChange={e=>frameChange({framing:e.target.value as Cut['framing']})}>{mixed('framing')&&<option value="mixed" disabled>Valores distintos</option>}<option value="blur">Completo con fondo desenfocado</option><option value="cover">Rellenar encuadre</option></select></label>
      <NumberField label="Escala del plano (%)" value={(chosen.scale??1)*100} mixed={mixed('scale',1)} min={50} max={400} step={5} onChange={v=>frameChange({scale:v/100})}/>
      <div className="framing-pair"><NumberField label="Posición horizontal (%)" value={chosen.position_x??0} mixed={mixed('position_x')} min={-100} max={100} step={1} onChange={position_x=>frameChange({position_x})}/><NumberField label="Posición vertical (%)" value={chosen.position_y??0} mixed={mixed('position_y')} min={-100} max={100} step={1} onChange={position_y=>frameChange({position_y})}/></div>
      <details><summary>Recortar franjas negras</summary><p>Recorta la imagen antes de crear el fondo desenfocado. Ajusta los bordes que contengan franjas.</p><div className="framing-pair">{([['crop_top','Arriba'],['crop_bottom','Abajo'],['crop_left','Izquierda'],['crop_right','Derecha']] as const).map(([field,label])=><NumberField key={field} label={`Recorte ${label} (%)`} value={chosen[field]??0} mixed={mixed(field)} max={45} step={1} onChange={value=>frameChange({[field]:value})}/>)}</div></details>
      <div className="tl-toolbar"><button onClick={()=>frameChange({framing:'cover',scale:1,position_x:0,position_y:0})}>Rellenar encuadre</button><button onClick={()=>frameChange({...transformDefaults,framing:'blur'})}>Restablecer encuadre</button>{!multiple&&<button onClick={frameAll}>Aplicar a planos del mismo video</button>}</div></div>
      <div className="tl-fields">{!multiple&&<><NumberField label="Inicio en original (s)" value={chosen.start} max={chosen.end-.1} onChange={start=>changeCut(chosen.id,{start})}/><NumberField label="Fin en original (s)" value={chosen.end} min={chosen.start+.1} max={asset(chosen.asset_id)?.duration||chosen.end} onChange={end=>changeCut(chosen.id,{end})}/></>}
      {multiple&&<><NumberField label="Duración de cada plano (s)" value={chosen.end-chosen.start} mixed={selectedClips.some(c=>round(c.end-c.start)!==round(chosen.end-chosen.start))} min={.1} max={Math.min(...selectedClips.map(c=>(asset(c.asset_id)?.duration||c.end)-c.start))} onChange={duration=>edit({...doc,clips:doc.clips.map(c=>selectedIds.includes(c.id)?{...c,end:round(c.start+duration)}:c)})}/><p className="muted">La duración conserva el inicio de cada plano y respeta el material disponible. Arrastra un borde de un seleccionado para recortar todos por la misma cantidad.</p></>}
      <NumberField label="Audio original del plano (%)" value={chosen.source_volume*100} mixed={mixed('source_volume')} max={200} step={5} onChange={v=>changeSelected({source_volume:v/100})}/></div>
      <div className="tl-toolbar"><button disabled={selectedIds.includes(placed[0]?.id)} onClick={()=>moveClips(-1)}>← Antes</button><button disabled={selectedIds.includes(placed.at(-1)?.id||'')} onClick={()=>moveClips(1)}>Después →</button><button onClick={()=>seek(chosen.at)}>Ir al plano</button><button onClick={copyClips}>{multiple?`Duplicar ${selectedClips.length} planos`:'Duplicar'}</button><button onClick={extractSelectedAudio}>{multiple?'Extraer audios como efectos':'Extraer audio como efecto'}</button><button onClick={removeClips}>{multiple?`Eliminar ${selectedClips.length} planos`:'Eliminar plano'}</button></div></>}
      <p className="muted">Ctrl + clic añade o quita un plano; Mayús + clic selecciona un rango. Arrastra la selección para moverla en bloque. Voz, música, efectos y subtítulos conservan sus tiempos.</p>

    </div></div>
        {libraryTab==='audio'&&<div className="tl-inspector"><div className="studio-pane-heading"><span>INSPECTOR · AUDIO</span></div><h4>{audioFocus==='music'?'Música de fondo':'Narración'}</h4><label className="inline"><input type="checkbox" checked={doc.duck_music??false} onChange={e=>edit({...doc,duck_music:e.target.checked})}/>Bajar música durante voz o audio original</label>{doc.duck_music&&<NumberField label="Música durante la voz (%)" value={(doc.duck_level??.3)*100} max={100} step={5} onChange={v=>edit({...doc,duck_level:v/100})}/>}{audioFocus==='narration'&&doc.narration&&<button onClick={()=>void act(async()=>{const result=await request<{volume:number;note:string}>(`${base}/balance-voice`,'POST',doc);edit({...doc,narration:{...doc.narration!,volume:result.volume}});setMessage(result.note);})}>Equilibrar volumen de voz</button>}{doc[audioFocus]?trackFields(audioFocus,doc[audioFocus]!):<p className="muted">Carga un audio o elige uno de la biblioteca.</p>}</div>}
        {libraryTab==='effects'&&effect&&<div className="tl-inspector"><div className="studio-pane-heading"><span>INSPECTOR · EFECTO</span></div><h4>{asset(effect.asset_id)?.name}</h4>{effect&&<div className="tl-track-controls"><NumberField label="Posición del efecto (s)" value={effect.offset} onChange={offset=>edit({...doc,effects:doc.effects.map(e=>e.id===effect.id?{...e,offset}:e)})}/><NumberField label="Inicio en el sonido (s)" value={effect.source_start} max={(asset(effect.asset_id)?.duration||1)-.01} onChange={source_start=>edit({...doc,effects:doc.effects.map(e=>e.id===effect.id?{...e,source_start}:e)})}/><NumberField label="Duración del efecto (s)" value={effect.duration??asset(effect.asset_id)?.duration??1} min={.1} onChange={duration=>edit({...doc,effects:doc.effects.map(e=>e.id===effect.id?{...e,duration}:e)})}/><NumberField label="Volumen del efecto (%)" value={effect.volume*100} max={200} step={5} onChange={v=>edit({...doc,effects:doc.effects.map(e=>e.id===effect.id?{...e,volume:v/100}:e)})}/><NumberField label="Entrada del efecto (s)" value={effect.fade_in} max={10} onChange={fade_in=>edit({...doc,effects:doc.effects.map(e=>e.id===effect.id?{...e,fade_in}:e)})}/><NumberField label="Salida del efecto (s)" value={effect.fade_out} max={10} onChange={fade_out=>edit({...doc,effects:doc.effects.map(e=>e.id===effect.id?{...e,fade_out}:e)})}/><label className="inline"><input type="checkbox" checked={effect.muted} onChange={ev=>edit({...doc,effects:doc.effects.map(e=>e.id===effect.id?{...e,muted:ev.target.checked}:e)})}/>Silenciar efecto</label><button onClick={()=>edit({...doc,effects:doc.effects.filter(e=>e.id!==effect.id)})}>Eliminar efecto</button></div>}</div>}
      </aside>
    </div>
    <div role="separator" tabIndex={0} aria-label="Altura de línea de tiempo" aria-orientation="horizontal" className="studio-timeline-resize" onPointerDown={resizeTimeline} onKeyDown={e=>{if(e.key==='ArrowUp')setTimelineHeight(v=>Math.min(400,v+15));if(e.key==='ArrowDown')setTimelineHeight(v=>Math.max(130,v-15));}}/><div className="studio-timeline-top"><div><span className="studio-kicker">LÍNEA DE TIEMPO</span><output className="tl-selection-count" aria-live="polite">{selectedClips.length} seleccionados</output></div>      <div className="tl-toolbar"><button aria-pressed={multiSelect} title="Añade o quita planos con un clic" onClick={()=>setMultiSelect(v=>!v)}>Selección múltiple</button><button disabled={!doc.clips.length} title="Ctrl+A con el foco en la pista de video" onClick={selectAll}>Seleccionar todos</button><button disabled={!selectedClips.length} aria-label="Limpiar selección" title="Limpiar selección" onClick={()=>setSelected('')}>×</button><button disabled={!active} onClick={split}>Dividir en el cursor</button><label>Zoom<input aria-label="Zoom de línea de tiempo" type="range" min="8" max="80" value={zoom} onChange={e=>setZoom(+e.target.value)}/></label></div></div>
    <div className="studio-timeline-body" style={{height:timelineHeight,minHeight:timelineHeight}}><div className="studio-track-names"><div>PISTAS</div><div><b>V1</b> Video</div><div><b>A1</b> Voz</div><div><b>A2</b> Música</div><div><b>FX</b> Efectos</div><div><b>T1</b> Subtítulos</div></div>    <div className="tl-scroll" onDragOver={e=>{if(e.dataTransfer.types.includes("application/x-recap-source"))e.preventDefault();}} onDrop={e=>{const raw=e.dataTransfer.getData("application/x-recap-source");if(raw){e.preventDefault();const source=JSON.parse(raw) as {id:string;start:number;end:number};const a=asset(source.id);if(a)addSource(a,source.start,source.end);}}}><div className="tl-canvas" style={{width}}>
      <div className="tl-ruler" role="slider" tabIndex={0} aria-label="Posición del cursor" aria-valuemin={0} aria-valuemax={total} aria-valuenow={round(time)} onKeyDown={e=>{if(e.key==='ArrowRight'){e.preventDefault();seek(time+.1);}if(e.key==='ArrowLeft'){e.preventDefault();seek(time-.1);}}} onClick={e=>seek((e.clientX-e.currentTarget.getBoundingClientRect().left)/zoom)}>{Array.from({length:Math.floor(Math.max(total,700/zoom)/5)+1},(_,i)=><span key={i} style={{left:i*5*zoom}}>{stamp(i*5)}</span>)}</div>
      <div className="tl-lane tl-picture" aria-label="Pista de video" tabIndex={0} onPointerDown={beginMarquee} title="Ctrl + clic: añadir o quitar · Mayús + clic: rango · Arrastra en el espacio vacío para seleccionar">
        {placed.map((c,index)=><div key={c.id} role="button" tabIndex={0} aria-label={`Plano ${index+1}: ${asset(c.asset_id)?.name}`} aria-pressed={selectedIds.includes(c.id)} className={`tl-cut ${selectedIds.includes(c.id)?'selected':''} ${selected===c.id?'primary-selection':''}`} style={{left:c.at*zoom,width:(c.end-c.start)*zoom,backgroundImage:`linear-gradient(0deg,#131c30e8,#131c3033),url("${thumb(c.asset_id,c.start)}")`}} draggable
          onDragStart={e=>{if(locked){e.preventDefault();return;}const ids=selectedIds.includes(c.id)?selectedIds:[c.id];if(!selectedIds.includes(c.id))setSelected(c.id);setLibraryTab('media');dragIds.current=ids;e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('application/x-recap-clips',JSON.stringify(ids));setPlaying(false);}}
          onDragEnd={()=>{dragIds.current=[];}}
          onDragOver={e=>{if(e.dataTransfer.types.includes('application/x-recap-clips')){e.preventDefault();e.dataTransfer.dropEffect='move';}}}
          onDrop={e=>{if(!e.dataTransfer.types.includes('application/x-recap-clips')||locked)return;e.preventDefault();e.stopPropagation();const box=e.currentTarget.getBoundingClientRect(),clips=moveSelected(doc.clips,dragIds.current,c.id,e.clientX>box.left+box.width/2);if(clips!==doc.clips)edit({...doc,clips});dragIds.current=[];}}
          onClick={e=>pickClip(c,e)} onKeyDown={e=>{if(e.target!==e.currentTarget)return;if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();pickClip(c,e);}}}>
          <span className="tl-trim tl-left" role="button" aria-label="Recortar inicio" draggable={false} onDragStart={e=>e.preventDefault()} onPointerDown={e=>trim(e,c,'start')} onClick={e=>e.stopPropagation()}/><span className="tl-cut-title">{index+1} · {asset(c.asset_id)?.name}<small>{(c.end-c.start).toFixed(1)} s · audio {Math.round(c.source_volume*100)}%</small></span><span className="tl-trim tl-right" role="button" aria-label="Recortar final" draggable={false} onDragStart={e=>e.preventDefault()} onPointerDown={e=>trim(e,c,'end')} onClick={e=>e.stopPropagation()}/>
        </div>)}
        {marquee&&<div className="tl-selection-box" style={marquee} aria-hidden="true"/>}
      </div>
      {(['narration','music'] as const).map(key=>{const tr=doc[key];return <div key={key} className={`tl-lane tl-${key}`} aria-label={key==='music'?'Pista de música':'Pista de voz'}>{tr?<div role="button" tabIndex={0} aria-label={key==='music'?'Seleccionar pista de música':'Seleccionar pista de voz'} onClick={()=>{setLibraryTab('audio');setAudioFocus(key);}} onKeyDown={e=>{if(e.key==='Enter'){setLibraryTab('audio');setAudioFocus(key);}}} className={`tl-audio-block ${tr.muted?'muted':''}`} style={{left:tr.offset*zoom,width:Math.max(1,Math.min(total-tr.offset,tr.duration??(key==='music'?total:(asset(tr.asset_id)?.duration||0)-tr.source_start)))*zoom}}><Waveform url={`${base}/assets/${tr.asset_id}/waveform`}/><span>{key==='music'?'Música':'Voz'} · {asset(tr.asset_id)?.name}</span></div>:<span className="tl-lane-label">{key==='music'?'Música':'Voz'} · sin pista</span>}</div>;})}
      <div className="tl-lane tl-effects" aria-label="Pista de efectos">{doc.effects.length?doc.effects.map(e=><button key={e.id} onPointerDown={ev=>dragEffect(ev,e)} className={`tl-effect ${e.id===effectId?'selected':''}`} style={{left:e.offset*zoom,width:Math.max(.4,e.duration??(asset(e.asset_id)?.duration||1)-e.source_start)*zoom}} onClick={()=>{setEffectId(e.id);setLibraryTab('effects');seek(e.offset);}} title={`${asset(e.asset_id)?.name} · ${stamp(e.offset)}`}>{asset(e.asset_id)?.name}</button>):<span className="tl-lane-label">Efectos · añade un pitido, golpe o ambiente</span>}</div>
      <div className="tl-lane tl-captions" aria-label="Pista de subtítulos">{doc.captions.map(c=><button key={c.id} title={c.text} style={{left:c.start*zoom,width:(c.end-c.start)*zoom}} onClick={()=>{seek(c.start);setShowCaptions(true);setLibraryTab('captions');}}>{c.text}</button>)}</div>
      <div className="tl-playhead" style={{left:Math.min(time,total)*zoom}} aria-hidden="true"/>
    </div></div>
</div>
    </fieldset>
    {([['narration',doc.narration],['music',doc.music],...doc.effects.map(e=>[e.id,e])] as [string,Track|null][]).map(([key,tr])=>tr&&<audio key={`${key}-${tr.asset_id}`} ref={el=>{audioRefs.current[key]=el;}} src={file(tr.asset_id)} preload="metadata" onLoadedMetadata={()=>setMediaReady(v=>v+1)}/>)}
    <p className="muted">Ctrl + clic: selección múltiple · Mayús + clic: rango · Supr: eliminar selección · Ctrl+Z: deshacer · Ctrl+S: guardar.</p>
    {assistantOpen&&visible&&<EditAssistant key={projectId} projectId={projectId} timeline={doc} revision={revision} videoMode={videoMode} factsAndSources={factsAndSources} onEditObjective={onOpenScript} disabled={disabled} onSnapshot={receiveAssistant} onActivityChange={onActivityChange} onClose={()=>setAssistantOpen(false)}/>}
  </section>;
}
