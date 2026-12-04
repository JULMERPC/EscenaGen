import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import '../../backend/static/styles.css';
import TimelineEditor from './TimelineEditor';
import './studio.css';
import ScenePicker from './ScenePicker';

type Project = {id:string; name:string; work_title:string; duration_target:number; style:string; voice:string; status:string};
type Media = {id:string; filename:string; duration:number; width:number; height:number};
type Scene = {id:string; media_id:string; idx:number; start_time:number; duration:number;transcript?:string};
type Segment = {id:number; narration:string; visual_query_en:string; target_duration:number; scene_ids?:number[]};
type Draft = {title:string; hook:string; segments:Segment[]; selections:Record<string,string>; meta?:{planned_duration?:number};matches?:Record<string,string>;match_details?:Record<string,{method?:string;score?:number;candidates?:string[]}>};
type Script = {id:string; payload:Draft};
type Render = {id:string; status:string; created_at:string};
type Job = {id:string; status:string; progress:number; message:string};
type Voice = {id:string; name:string; engine:string};
class ApiError extends Error {constructor(public status:number, message:string) {super(message);}}
async function api<T>(path:string, method='GET', body?:unknown):Promise<T> {
  const form=body instanceof FormData;
  const response=await fetch(path,{method, headers:body && !form ? {'content-type':'application/json'}:undefined, body:body ? form ? body : JSON.stringify(body):undefined});
  const data=await response.json();
  if(!response.ok) throw new ApiError(response.status,typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));
  return data;
}

function Transcript({url}:{url:string}) {
  const [text,setText]=useState('Abre para consultar la transcripción.');
  return <details onToggle={event=>{if(event.currentTarget.open) void api<{segments:{start:number;end:number;text:string}[]}>(url).then(data=>setText(data.segments.map(s=>`[${s.start.toFixed(1)}–${s.end.toFixed(1)}] ${s.text}`).join('\n') || 'Sin diálogos detectados.')).catch(()=>setText('Todavía no hay transcripción.'));}}><summary>Ver transcripción</summary><pre style={{whiteSpace:'pre-wrap',maxHeight:200,overflow:'auto'}}>{text}</pre></details>;
}

function App() {
  const [view,setView]=useState<'edit'|'materials'|'script'|'exports'>('edit');
  const [showNew,setShowNew]=useState(false);
  const [projects,setProjects]=useState<Project[]>([]), [project,setProject]=useState<Project|null>(null);
  const [media,setMedia]=useState<Media[]>([]), [scenes,setScenes]=useState<Scene[]>([]);
  const [script,setScript]=useState<Script|null>(null), [renders,setRenders]=useState<Render[]>([]);
  const [editorDirty,setEditorDirty]=useState(false);
  const [busy,setBusy]=useState(false), [notice,setNotice]=useState(''), [error,setError]=useState(false);
  const [ready,setReady]=useState(false), [healthy,setHealthy]=useState(false);
  const [manual,setManual]=useState(''), [reuse,setReuse]=useState(false), [music,setMusic]=useState('');
  const [framing,setFraming]=useState('blur'), [path,setPath]=useState(''), [file,setFile]=useState<File|null>(null);
  const [audio,setAudio]=useState<Record<number,string>>({});
  const [voices,setVoices]=useState<Voice[]>([]);
  const [newVoice,setNewVoice]=useState('qwen:mi_voz');
  const [narrations,setNarrations]=useState<Record<string,{path:string;name:string;duration:number}>>({});
  async function refreshProjects() {setProjects(await api<Project[]>('/api/projects'));}
  async function load(id:string) {
    const [p,m,s,r]=await Promise.all([api<Project>(`/api/projects/${id}`),api<Media[]>(`/api/projects/${id}/media`),api<Scene[]>(`/api/projects/${id}/scenes`),api<Render[]>(`/api/projects/${id}/renders`)]);
    let draft:Script|null=null;
    try {draft=await api<Script>(`/api/projects/${id}/script`);} catch(e) {if(!(e instanceof ApiError && e.status===404)) throw e;}
    setProject(p);setMedia(m);setScenes(s);setRenders(r);setScript(draft);setAudio({});setReuse(Boolean(draft));
    await refreshProjects();
  }
  async function run(action:()=>Promise<unknown>) {
    if(busy) return;
    setBusy(true);setError(false);
    try {await action();} catch(e) {setError(true);setNotice(e instanceof Error?e.message:String(e));}
    finally {setBusy(false);}
  }
  async function poll(job:Job) {
    while(true) {
      const current=await api<Job>(`/api/jobs/${job.id}`);
      setNotice(`${current.message || 'Procesando'} · ${Math.round(current.progress*100)} %`);
      if(current.status==='error') throw new Error(current.message);
      if(current.status==='done') return;
      await new Promise(resolve=>setTimeout(resolve,1200));
    }
  }
  async function task(url:string, body:unknown={}) {
    await poll(await api<Job>(url,'POST',body));
    if(project) await load(project.id);
    setNotice('Listo');
  }
  useEffect(()=>{void run(async()=>{
    const initial=await api<Project[]>('/api/projects');setProjects(initial);
    if(initial.length)await load(initial[0].id);
    const health=await api<{ffmpeg:boolean}>('/api/health');setHealthy(health.ffmpeg);
    const status=await api<{script_model_ready:boolean}>('/api/readiness');setReady(status.script_model_ready);
    const catalog=await api<{voices:Voice[]}>('/api/voices');setVoices(catalog.voices);
    setNewVoice(catalog.voices.find(v=>v.id==='qwen:mi_voz')?.id || catalog.voices[0]?.id || 'qwen:mi_voz');
  });},[]);
  useEffect(()=>{
    const timer=setInterval(()=>{void api<{script_model_ready:boolean}>('/api/readiness').then(s=>setReady(s.script_model_ready)).catch(()=>{});},15000);
    return ()=>clearInterval(timer);
  },[]);
  async function save() {
    if(!project || !script) throw new Error('Escribe o genera un guion primero.');
    const saved=await api<Script>(`/api/projects/${project.id}/script`,'PUT',script.payload);
    setScript(saved);return saved;
  }
  async function generate(forceReuse=false) {
    if(!project) return;
    const imported=narrations[project.id];
    const useCurrent=forceReuse || reuse || Boolean(imported);
    const saved=useCurrent ? await save():null;
    await task(`/api/projects/${project.id}/generate`,{script_id:saved?.id, music:music || null, framing,narration_path:imported?.path});
  }
  function updateSegment(id:number, narration:string) {
    setScript(old=>{if(!old)return old;const matches={...old.payload.matches},details={...old.payload.match_details};delete matches[String(id)];delete details[String(id)];return {...old,payload:{...old.payload,matches,match_details:details,segments:old.payload.segments.map(s=>s.id===id?{...s,narration}:s)}};});
  }
  const base=project?`/api/projects/${project.id}`:'';
  useEffect(()=>{
    if(!showNew)return;
    const previous=document.activeElement as HTMLElement|null;
    const dialog=document.querySelector<HTMLElement>('[role="dialog"]');
    dialog?.querySelector<HTMLInputElement>('input')?.focus();
    const handle=(e:KeyboardEvent)=>{
      if(e.key==='Escape'&&!busy)setShowNew(false);
      if(e.key==='Tab'&&dialog){const controls=Array.from(dialog.querySelectorAll<HTMLElement>('button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled)'));const first=controls[0],last=controls.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last?.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}}
    };
    window.addEventListener('keydown',handle);return()=>{window.removeEventListener('keydown',handle);previous?.focus();};
  },[showNew,busy]);
  async function selectProject(id:string){
    if(!id||id===project?.id)return;
    if(editorDirty&&!window.confirm('Hay cambios sin guardar. ¿Descartar y cambiar de proyecto?'))return;
    await run(async()=>{setEditorDirty(false);await load(id);setView('edit');setNotice('');});
  }
  return <div className="studio-app">
    <header className="studio-header">
      <div className="studio-brand"><span className="studio-logo">R</span><div><h1>RECAP<span>STUDIO</span></h1><small>Tu historia, tu montaje.</small></div></div>
      <div className="studio-project"><label htmlFor="active-project">PROYECTO</label><select id="active-project" disabled={busy} value={project?.id||''} onChange={e=>void selectProject(e.target.value)}><option value="" disabled>Selecciona un proyecto</option>{projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select><button disabled={busy} onClick={()=>setShowNew(true)}>+ Nuevo</button></div>
      <div className="studio-status"><span className={healthy?'status-dot online':'status-dot'}/>{busy?'Procesando':healthy?'Todo listo':'Conectando'}</div>
    </header>
    <nav className="studio-navigation" aria-label="Espacio de trabajo">{([['edit','Montaje'],['materials','Materiales'],['script','Guion y voz'],['exports','Exportaciones']] as const).map(([id,label],i)=><button key={id} className={view===id?'active':''} aria-pressed={view===id} disabled={!project} onClick={()=>setView(id)}><span>0{i+1}</span>{label}{id==='exports'&&renders.length>0&&<b>{renders.length}</b>}</button>)}<div className="studio-project-title">{project?.work_title||'Crea tu próximo video'}<span>LOCAL · 9:16</span></div></nav>
    {notice&&<div role={error?'alert':'status'} className={`studio-notice ${error?'error':''}`}>{busy&&<span className="spinner"/>}{notice}<button aria-label="Cerrar aviso" onClick={()=>setNotice('')}>×</button></div>}
    <main className="studio-main">
      {!project&&<div className="studio-welcome"><span className="studio-kicker">DE LA IDEA AL MONTAJE</span><h2>Tu próxima historia<br/>empieza aquí.</h2><p>Reúne tus clips, escribe con tu voz y construye el ritmo de tu video.</p><button className="primary" disabled={busy} onClick={()=>setShowNew(true)}>Crear mi primer proyecto</button></div>}
      {project&&<>
        <div hidden={view!=='edit'} className="studio-edit-view">
          <TimelineEditor key={project.id} projectId={project.id} scenes={scenes} media={media} disabled={busy} visible={view==='edit'&&!showNew} onActivityChange={setBusy} onDirtyChange={setEditorDirty} onOpenMaterials={()=>setView('materials')} onExported={async()=>{setRenders(await api<Render[]>(`${base}/renders`));}}/>
        </div>
        <section hidden={view!=='materials'} className="studio-page"><div className="studio-page-heading"><div><span className="studio-kicker">BIBLIOTECA DEL PROYECTO</span><h2>Prepara tu material</h2><p className="muted">Importa un tráiler, identifica sus escenas y prepara el audio para tu historia.</p></div><button onClick={()=>setView('edit')}>Volver al montaje →</button></div>
      <div className="grid"><label className="wide">Ruta del video original<input value={path} onChange={e=>setPath(e.target.value)} disabled={busy} placeholder="D:\peliculas\trailer.mp4"/></label><label className="wide">O selecciona un archivo<input type="file" accept="video/*,.mkv,.avi" disabled={busy} onChange={e=>setFile(e.target.files?.[0] || null)}/></label>
      <button disabled={busy || (!file && !path.trim())} onClick={()=>void run(async()=>{const data=new FormData();if(file)data.append('file',file);else data.append('path',path);await api(`${base}/media`,'POST',data);setPath('');setFile(null);await load(project.id);setNotice('Video importado');})}>Importar video</button></div>
      <div className="media-list">{media.map(m=><div className="media-item" key={m.id}><div className="row"><div><strong>{m.filename}</strong><p className="muted">{m.width} × {m.height} · {m.duration.toFixed(1)}s</p></div><div className="buttons">{[['scenes/detect','Detectar escenas'],['transcribe','Transcribir'],['embeddings','Analizar imagen']].map(([endpoint,text])=><button key={endpoint} disabled={busy} onClick={()=>void run(()=>task(`${base}/media/${m.id}/${endpoint}`))}>{text}</button>)}</div></div><Transcript url={base+'/media/'+m.id+'/transcript'}/></div>)}</div>
<div><h3>Escenas · {scenes.length}</h3><div className="scene-grid">{scenes.map(s=><div className="scene" key={s.id} title={`${media.find(m=>m.id===s.media_id)?.filename} · ${s.start_time.toFixed(1)}s`}><img loading="lazy" src={`/api/scenes/${s.id}/thumbnail`} alt={`Escena ${s.idx}`}/><span>{s.idx}</span></div>)}</div></div>
        </section>
        <section hidden={view!=='script'} className="studio-page"><div className="studio-page-heading"><div><span className="studio-kicker">NARRACIÓN Y GENERACIÓN</span><h2>Dale voz a tu historia</h2><p className="muted">{ready?'Modelo de guiones disponible.':'Puedes escribir tu guion mientras se prepara el modelo.'}</p></div><button onClick={()=>setView('edit')}>Volver al montaje →</button></div>
      <div className="grid"><label>Voz del proyecto<select value={project.voice} disabled={busy} onChange={e=>{const voice=e.target.value;void run(async()=>{setProject(await api<Project>(`${base}/voice`,'PUT',{voice}));await refreshProjects();setNotice('Voz del proyecto actualizada');});}}>{!voices.some(v=>v.id===project.voice) && <option value={project.voice}>{project.voice}</option>}{voices.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}</select></label>
      <label className="wide">Usar una narración WAV ya generada (opcional)<input key={narrations[project.id]?.path || project.id} type="file" accept=".wav,audio/wav" disabled={busy} onChange={e=>{const selected=e.target.files?.[0];if(!selected)return;void run(async()=>{const body=new FormData();body.append('file',selected);const data=await api<{path:string;duration:number}>(`${base}/narration`,'POST',body);setNarrations(old=>({...old,[project.id]:{...data,name:selected.name}}));setReuse(true);setNotice('Audio importado. El guion actual debe corresponder a lo que se escucha en este audio.');});}}/></label>
      {narrations[project.id] && <div className="wide"><p className="muted">Narración importada: {narrations[project.id].name} · {narrations[project.id].duration.toFixed(1)}s. Se utilizará este audio al exportar.</p><button disabled={busy} onClick={()=>setNarrations(old=>{const next={...old};delete next[project.id];return next;})}>Quitar audio importado</button></div>}</div>
      <div className="actions"><button className="primary" disabled={busy || !media.length} onClick={()=>void run(()=>generate())}>Generar video completo</button><label className="inline"><input type="checkbox" checked={reuse} disabled={busy} onChange={e=>setReuse(e.target.checked)}/>Usar guion actual</label><label>Encuadre<select value={framing} disabled={busy} onChange={e=>setFraming(e.target.value)}><option value="blur">Plano completo y fondo desenfocado</option><option value="cover">Vertical centrado</option></select></label><label>Música opcional<input value={music} disabled={busy} onChange={e=>setMusic(e.target.value)} placeholder="assets/music/tension-original.wav"/></label></div>
      <div className="two-col"><div><h3>Guion</h3><details><summary>Escribir mi propio guion</summary><label>Una frase por línea<textarea rows={6} value={manual} disabled={busy} onChange={e=>setManual(e.target.value)}/></label><button disabled={busy || !manual.trim()} onClick={()=>void run(async()=>{const lines=manual.split(/\n+/).map(s=>s.trim()).filter(Boolean);const draft={title:project.work_title,hook:lines[0],segments:lines.map((narration,i)=>({id:i+1,narration,visual_query_en:narration,target_duration:project.duration_target/lines.length})),selections:{}};setScript(await api<Script>(`${base}/script`,'PUT',draft));setReuse(true);setNotice('Guion guardado');})}>Guardar como guion actual</button></details>
      <button disabled={busy || !ready || Boolean(narrations[project.id])} onClick={()=>void run(()=>task(`${base}/script/generate`))}>Generar guion con IA</button>
      {script && <><p>{script.payload.title}</p>{script.payload.segments.map(segment=><div className="segment" key={segment.id}><label>Segmento {segment.id}<textarea rows={3} value={segment.narration} disabled={busy} onChange={e=>updateSegment(segment.id,e.target.value)}/></label><ScenePicker projectId={project.id} segmentId={segment.id} scenes={scenes} media={media} manualId={script.payload.selections?.[String(segment.id)]||''} automaticId={script.payload.matches?.[String(segment.id)]} detail={script.payload.match_details?.[String(segment.id)]} disabled={busy} onSelect={value=>setScript(old=>old?{...old,payload:{...old.payload,selections:{...old.payload.selections,[String(segment.id)]:value}}}:old)}/><button disabled={busy} onClick={()=>void run(async()=>{setNotice(project.voice.startsWith('qwen:')?'Preparando una muestra con tu voz…':'Preparando voz…');const result=await api<{path:string}>(`${base}/tts`,'POST',{text:segment.narration,voice:project.voice});setAudio(old=>({...old,[segment.id]:`/api/tts/${encodeURIComponent(result.path.split(/[\\/]/).pop()!)}`}));setNotice('Voz preparada');})}>Escuchar voz</button>{audio[segment.id] && <audio controls src={audio[segment.id]}/>}</div>)}
      <div className="actions"><button disabled={busy} onClick={()=>void run(async()=>{await save();setNotice('Cambios guardados');})}>Guardar cambios</button><button disabled={busy || !scenes.length} onClick={()=>void run(async()=>{await save();await api(`${base}/script/match`,'POST',{});await load(project.id);setNotice('Escenas asignadas');})}>Asignar escenas</button><button disabled={busy || !media.length} onClick={()=>void run(()=>generate(true))}>Renderizar guion actual</button></div></>}
      </div></div>
        </section>
        <section hidden={view!=='exports'} className="studio-page"><div className="studio-page-heading"><div><span className="studio-kicker">VERSIONES TERMINADAS</span><h2>Tus exportaciones</h2><p className="muted">Cada montaje se conserva como una versión independiente.</p></div><button disabled={busy} onClick={()=>void run(()=>load(project.id))}>Actualizar</button></div>
      <h3>Videos generados</h3><div className="render-list">{renders.map(r=><div className="render-item" key={r.id}><video controls preload="metadata" src={`${base}/renders/${r.id}/file`}/><div><strong>{r.status}</strong><p className="muted">{new Date(r.created_at).toLocaleString('es-PE')}</p><a href={`${base}/renders/${r.id}/file`} target="_blank" rel="noreferrer">Abrir MP4</a></div></div>)}</div>
{!renders.length&&<div className="studio-empty">Todavía no hay exportaciones. Guarda y exporta tu montaje desde el editor.</div>}</section>
      </>}
    </main>
    <footer className="studio-footer"><span><i className="status-dot online"/> Archivos locales · Tus originales se conservan</span><span>{project?`${media.length} archivos · ${scenes.length} escenas`:'AI Recap Studio'} · {editorDirty?'Montaje sin guardar':'Proyecto listo'}</span></footer>
    {showNew&&<div className="studio-modal-backdrop" onClick={e=>{if(e.target===e.currentTarget&&!busy)setShowNew(false);}}><section role="dialog" aria-modal="true" aria-labelledby="new-project-title" className="studio-modal"><div className="studio-page-heading"><div><span className="studio-kicker">UNA NUEVA HISTORIA</span><h2 id="new-project-title">Nuevo proyecto</h2></div><button disabled={busy} aria-label="Cerrar nuevo proyecto" onClick={()=>setShowNew(false)}>×</button></div>
<form className="grid" onSubmit={event=>{
      event.preventDefault();const form=event.currentTarget;const values=Object.fromEntries(new FormData(form));
      if(editorDirty&&!window.confirm('Hay cambios sin guardar en el montaje. ¿Quieres descartarlos y crear otro proyecto?'))return;
      setEditorDirty(false);
      void run(async()=>{const p=await api<Project>('/api/projects','POST',{...values,duration_target:Number(values.duration_target)});form.reset();await load(p.id);setManual('');setNotice('Proyecto creado');setShowNew(false);setView('materials');});
    }}>
      <label>Nombre<input name="name" required disabled={busy}/></label><label>Obra<input name="work_title" required disabled={busy}/></label>
      <label>Duración<select name="duration_target" disabled={busy}>{[30,45,60,90].map(n=><option key={n} value={n}>{n} segundos</option>)}</select></label>
      <label>Estilo<select name="style" disabled={busy}>{Object.entries({cinematic:'Cinemático',horror:'Terror',action:'Acción',mystery:'Misterio',drama:'Drama',romance:'Romance',recommendation:'Recomendación'}).map(([v,t])=><option key={v} value={v}>{t}</option>)}</select></label>
      <label>Spoilers<select name="spoiler_level" disabled={busy}><option value="none">Ninguno</option><option value="light">Leves</option><option value="medium">Medios</option></select></label>
      <label>Voz<select name="voice" value={newVoice} onChange={e=>setNewVoice(e.target.value)} disabled={busy}>{!voices.length&&<option value="qwen:mi_voz">Voz personal pendiente · puedes importar audio</option>}{voices.map(v=><option key={v.id} value={v.id}>{v.name}</option>)}</select></label><label className="wide">Sinopsis<textarea name="synopsis" rows={3} disabled={busy}/></label><button disabled={busy}>Crear proyecto</button>
    </form></section></div>}
  </div>;
}
createRoot(document.getElementById('root')!).render(<App/>);
