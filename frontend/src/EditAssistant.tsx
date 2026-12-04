import React, {useEffect, useState} from 'react';
import type {Timeline} from './TimelineEditor';
import './assistant.css';

type Mode='narrated'|'original'|'curiosities';
type Brief={mode:Mode;instruction:string;target_duration:number;style:'tension'|'dynamic'|'explanatory';preserve_dialogues:number;protected_clip_ids:string[];facts_and_sources:string};
type Proposal={id:string;status:'proposed'|'applied'|'undone'|'discarded';base_revision:number;applied_revision:number|null;provider:string;created_at:string;brief:Brief;plan:{title:string;explanation:string;operations:Record<string,unknown>[];pending:string[]};before_payload:Timeline;after_payload:Timeline;summary:{before_duration:number;after_duration:number;before_clips:number;after_clips:number;before_captions:number;after_captions:number;operations:number;changed:boolean}};
type Snapshot={revision:number;timeline:Timeline};
type Capabilities={model_connected:boolean;model:string;message:string};
type PlanningJob={status:string;message:string;progress:number;result:Proposal|null};
const modes:{id:Mode;name:string;description:string;pattern:string}[]=[
  {id:'narrated',name:'Tráiler narrado',description:'Tu voz lleva la historia; las escenas y los sonidos la acompañan.',pattern:'Gancho → situación → amenaza → escalada → cierre'},
  {id:'original',name:'Montaje con audio original',description:'Como la primera referencia: diálogos, pausas y sonidos del propio tráiler.',pattern:'Impacto → diálogo → tensión → acción → título'},
  {id:'curiosities',name:'Curiosidades y preguntas',description:'Como la segunda referencia: una pregunta inicial, explicación y una hipótesis identificada.',pattern:'Pregunta → contexto → explicación → hipótesis → respuesta'},
];
const examples:Record<Mode,string>={narrated:'Haz una promoción de 45 segundos con mi voz. Abre con una pregunta, aumenta la tensión y termina con el título.',original:'Reordena el tráiler conservando los diálogos y el audio original. Usa pausas y reserva los impactos para la escalada.',curiosities:'Abre con una pregunta de qué habría pasado si. Explica el contexto, distingue los hechos de la hipótesis y responde sin inventar información.'};
const names:Record<string,string>={trim_sequence:'Ajustar duración del montaje',trim_clip:'Recortar un plano',move_clip:'Mover un plano',remove_clip:'Retirar un plano',insert_clip:'Añadir un plano',split_clip:'Dividir un plano',clip_audio:'Conservar audio de un plano',track_volume:'Ajustar volumen de pista',add_effect:'Colocar un efecto',put_caption:'Editar un subtítulo',caption_style:'Cambiar estilo de subtítulos',use_original_audio:'Activar sonido original y retirar la narración y sus subtítulos'};
const statusNames={proposed:'Pendiente',applied:'Aplicada',undone:'Deshecha',discarded:'Descartada'};
function canonical(value:unknown):string{if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';if(value&&typeof value==='object')return '{'+Object.entries(value).sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=>JSON.stringify(k)+':'+canonical(v)).join(',')+'}';return JSON.stringify(value);}
async function api<T>(url:string,method='GET',body?:unknown):Promise<T>{const r=await fetch(url,{method,headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined});const result=await r.json();if(!r.ok)throw Error(typeof result.detail==='string'?result.detail:JSON.stringify(result.detail));return result;}

export default function EditAssistant({projectId,timeline,revision,disabled,onSnapshot,onActivityChange,onClose}:{projectId:string;timeline:Timeline;revision:number;disabled:boolean;onSnapshot:(snapshot:Snapshot)=>void;onActivityChange:(busy:boolean)=>void;onClose:()=>void}){
  const base=`/api/projects/${projectId}/assistant`;
  const [brief,setBrief]=useState<Brief>({mode:'narrated',instruction:examples.narrated,target_duration:45,style:'tension',preserve_dialogues:0,protected_clip_ids:[],facts_and_sources:''});
  const [proposal,setProposal]=useState<Proposal|null>(null),[history,setHistory]=useState<Proposal[]>([]);
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
  const [historyOpen,setHistoryOpen]=useState(false);
  const [capabilities,setCapabilities]=useState<Capabilities|null>(null),[provider,setProvider]=useState<'qwen'|'guided'>('guided'),[visual,setVisual]=useState(false);
  const locked=busy||disabled;
  const stale=Boolean(proposal&&(revision!==(proposal.status==='applied'?proposal.applied_revision:proposal.base_revision)||canonical(timeline)!==canonical(proposal.status==='applied'?proposal.after_payload:proposal.before_payload)));
  const briefChanged=Boolean(proposal&&canonical(brief)!==canonical(proposal.brief));
  const mode=modes.find(m=>m.id===brief.mode)!;
  async function reload(){setHistory(await api<Proposal[]>(`${base}/proposals`));}
  useEffect(()=>{let alive=true;void api<Proposal[]>(`${base}/proposals`).then(rows=>{if(alive)setHistory(rows);}).catch(e=>{if(alive)setError(String(e));});return()=>{alive=false;};},[base]);
  useEffect(()=>{let alive=true;void api<Capabilities>(`${base}/capabilities`).then(value=>{if(alive){setCapabilities(value);setProvider(value.model_connected?'qwen':'guided');}}).catch(e=>{if(alive)setError(String(e));});return()=>{alive=false;};},[base]);
  async function run(action:()=>Promise<void>){setBusy(true);onActivityChange(true);setError('');setMessage('');try{await action();}catch(e){setError(e instanceof Error?e.message:String(e));}finally{setBusy(false);onActivityChange(false);}}
  async function prepare(){
    const result=await api<Proposal|{job_id:string}>(`${base}/proposals`,'POST',{revision,timeline,brief,provider,visual_analysis:visual});
    let next:Proposal;
    if('job_id' in result){
      setMessage('Qwen está en la cola de tareas. Puedes esperar aquí; preparar una propuesta puede tardar varios minutos.');
      for(;;){
        await new Promise(resolve=>setTimeout(resolve,1500));
        const job=await api<PlanningJob>(`/api/jobs/${result.job_id}`);
        if(job.status==='error')throw Error(job.message);
        if(job.status==='done'){if(!job.result)throw Error('La tarea terminó sin una propuesta.');next=job.result;break;}
        setMessage(`${job.message||'Esperando turno…'} · ${Math.round(job.progress*100)} %`);
      }
    }else next=result;
    setProposal(next);await reload();setMessage('Propuesta preparada. Tu montaje todavía no ha cambiado.');
  }
  async function commit(undo=false){if(!proposal)return;const result=await api<Snapshot&{proposal:Proposal}>(`${base}/proposals/${proposal.id}/${undo?'undo':'apply'}`,'POST',{revision,timeline});onSnapshot(result);setProposal(result.proposal);await reload();setMessage(undo?'Se restauró el montaje anterior.':'Propuesta aplicada y guardada. Revisa el resultado en el visor.');}
  function chooseMode(id:Mode){setBrief(b=>({...b,mode:id,instruction:examples[id],target_duration:id==='curiosities'?90:45,style:id==='curiosities'?'explanatory':id==='original'?'dynamic':'tension'}));}
  return <aside className="assistant-drawer" role="complementary" aria-label="Asistente de edición">
    <header className="assistant-header"><div><span className="studio-kicker">ASISTENTE DE EDICIÓN</span><h2>De tu idea al montaje</h2></div><button aria-label="Cerrar asistente" disabled={busy} onClick={onClose}>×</button></header>
    <div className="assistant-body">
      <div className="assistant-status"><b>{capabilities?.model_connected?'QWEN LOCAL DISPONIBLE':'BASE GUIADA DISPONIBLE'}</b><p>{capabilities?.message||'Comprobando conexión con Ollama…'}</p><small>{capabilities?.model}</small></div>
      {error&&<p role="alert" className="assistant-error">{error}</p>}{message&&<p role="status" className="assistant-success">{message}</p>}
      <fieldset disabled={locked}><legend>1. Elige el tipo de video</legend><div className="assistant-modes">{modes.map(m=><button key={m.id} className={brief.mode===m.id?'selected':''} aria-pressed={brief.mode===m.id} onClick={()=>chooseMode(m.id)}><strong>{m.name}</strong><small>{m.description}</small></button>)}</div><p className="assistant-pattern">{mode.pattern}</p>
        <label>Preparar con<select value={provider} onChange={e=>setProvider(e.target.value as 'qwen'|'guided')}><option value="qwen" disabled={!capabilities?.model_connected}>Qwen · interpretar mis instrucciones</option><option value="guided">Base guiada · ajustes por controles</option></select></label>
        {provider==='qwen'&&<label className="assistant-check"><input type="checkbox" checked={visual} onChange={e=>setVisual(e.target.checked)}/>Analizar hasta 3 fotogramas de muestra · tarda más</label>}
        <label>¿Qué quieres hacer?<textarea rows={4} maxLength={3000} value={brief.instruction} onChange={e=>setBrief({...brief,instruction:e.target.value})}/></label><small className="assistant-hint">{provider==='qwen'?'Qwen interpretará el encargo y propondrá operaciones sobre tu montaje. Revisa el resultado antes de aplicarlo. No genera una nueva voz ni escucha los diálogos.':'La base guiada usa los controles siguientes; conserva el texto del encargo sin interpretarlo.'}</small>
        <div className="assistant-fields"><label>Duración objetivo (s)<input type="number" min={5} max={180} value={brief.target_duration} onChange={e=>setBrief({...brief,target_duration:Math.max(5,Math.min(180,e.target.valueAsNumber||5))})}/></label><label>Intención<select value={brief.style} onChange={e=>setBrief({...brief,style:e.target.value as Brief['style']})}><option value="tension">Tensión</option><option value="dynamic">Dinámico</option><option value="explanatory">Explicativo</option></select></label><label>Diálogos que deseas conservar<input type="number" min={0} max={5} value={brief.preserve_dialogues} onChange={e=>setBrief({...brief,preserve_dialogues:Math.max(0,Math.min(5,e.target.valueAsNumber||0))})}/></label></div>
        <details><summary>Proteger planos de diálogo</summary><p className="assistant-hint">Marca los planos que ya identificaste como diálogo. No se recortarán ni se eliminarán y su audio quedará activo. La selección automática de diálogos sigue pendiente.</p>{timeline.clips.map((c,i)=><label className="assistant-check" key={c.id}><input type="checkbox" checked={brief.protected_clip_ids.includes(c.id)} onChange={e=>setBrief({...brief,protected_clip_ids:e.target.checked?[...brief.protected_clip_ids,c.id]:brief.protected_clip_ids.filter(id=>id!==c.id)})}/>Plano {i+1} · {(c.end-c.start).toFixed(1)} s · origen {c.start.toFixed(1)}–{c.end.toFixed(1)} s</label>)}</details>
        <p className="assistant-hint">El programa ajusta la duración al final de la propuesta. El modo original activa el sonido y retira la narración previa; los planos protegidos conservan su audio. Puedes revisar estas operaciones antes de aplicar.</p>
        {brief.mode==='curiosities'&&<label className="assistant-facts">Hechos, fuentes y pregunta que quieres responder<textarea rows={5} maxLength={6000} placeholder="Escribe qué está confirmado, sus fuentes y qué parte quieres explorar como hipótesis. El video de referencia no se toma como prueba de sus afirmaciones." value={brief.facts_and_sources} onChange={e=>setBrief({...brief,facts_and_sources:e.target.value})}/></label>}
        <button className="primary assistant-prepare" disabled={brief.instruction.trim().length<8||!capabilities} onClick={()=>void run(prepare)}>{busy?'Preparando…':provider==='qwen'?'Preparar propuesta con Qwen':'Preparar propuesta guiada'}</button>
      </fieldset>
      {proposal&&<section className="assistant-proposal"><div className="assistant-section-heading"><span>2. Revisa antes de aplicar</span><b>{statusNames[proposal.status]}</b></div><h3>{proposal.plan.title}</h3><p>{proposal.plan.explanation}</p>
        <small className="assistant-hint">Preparada con {proposal.provider==='guided'?'base guiada':proposal.provider}</small>
        <div className="assistant-diff"><div><small>Duración</small><strong>{proposal.summary.before_duration.toFixed(1)} → {proposal.summary.after_duration.toFixed(1)} s</strong></div><div><small>Planos</small><strong>{proposal.summary.before_clips} → {proposal.summary.after_clips}</strong></div><div><small>Subtítulos</small><strong>{proposal.summary.before_captions} → {proposal.summary.after_captions}</strong></div></div>
        <ol className="assistant-operations">{proposal.plan.operations.map((op,i)=><li key={i}><strong>{names[String(op.type)]||String(op.type)}</strong>{op.type==='trim_sequence'&&<small>Hasta {String(op.duration)} segundos</small>}{op.type==='track_volume'&&<small>{op.track==='music'?'Música':'Narración'} al {Math.round(Number(op.volume)*100)} %</small>}</li>)}</ol>
        {!proposal.summary.changed&&<p className="assistant-hint">No hay cambios aplicables en el montaje actual. Puedes completar el material o modificar los controles.</p>}
        <details><summary>Planos de la propuesta · {proposal.after_payload.clips.length}</summary><p className="assistant-hint">Vista previa de los recortes. La reproducción completa con mezcla se revisa en el visor al aplicar; después puedes deshacer la propuesta.</p><div className="assistant-storyboard">{proposal.after_payload.clips.map((c,i)=><div key={c.id}><img loading="lazy" src={`/api/projects/${projectId}/timeline/assets/${c.asset_id}/thumbnail?time=${c.start.toFixed(1)}`} alt={`Plano propuesto ${i+1}`}/><small>{i+1} · {c.start.toFixed(1)}–{c.end.toFixed(1)} s</small></div>)}</div></details>
        <div className="assistant-pending"><strong>{proposal.provider.startsWith('qwen:')?'Observaciones de Qwen y tareas por revisar':'Pendiente de completar o analizar'}</strong>{proposal.provider.startsWith('qwen:')&&<p>El texto del modelo puede contener errores de cálculo. La duración y los planos del resumen corresponden al montaje validado.</p>}<ul>{proposal.plan.pending.map((p,i)=><li key={i}>{p}</li>)}</ul></div>
        {stale&&proposal.status!=='undone'&&proposal.status!=='discarded'&&<p role="status" className="assistant-error">El montaje cambió desde esta propuesta. Prepara otra antes de aplicarla o restaura tus cambios locales antes de deshacerla.</p>}
        {briefChanged&&proposal.status==='proposed'&&<p className="assistant-hint">Cambiaste el encargo. Prepara otra propuesta para usar los controles nuevos.</p>}
        <div className="assistant-actions">{proposal.status==='proposed'&&<><button className="primary" disabled={locked||stale||briefChanged||!proposal.summary.changed} onClick={()=>void run(()=>commit())}>Aplicar propuesta</button><button disabled={locked} onClick={()=>void run(async()=>{setProposal(await api<Proposal>(`${base}/proposals/${proposal.id}/discard`,'POST',{}));await reload();setMessage('Propuesta descartada. El montaje no cambió.');})}>Descartar</button></>}{proposal.status==='applied'&&<button disabled={locked||stale} onClick={()=>void run(()=>commit(true))}>Deshacer propuesta completa</button>}</div>
      </section>}
      <details open={historyOpen} onToggle={e=>setHistoryOpen(e.currentTarget.open)} className="assistant-history"><summary>Historial de propuestas · {history.length}</summary>{history.map(p=><button key={p.id} disabled={locked} onClick={()=>{setProposal(p);setBrief(p.brief);}}><span>{p.plan.title}</span><small>{statusNames[p.status]} · {new Date(p.created_at).toLocaleString('es-PE')}</small></button>)}</details>
    </div>
  </aside>;
}
