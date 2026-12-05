import React,{useState,useEffect,useRef} from 'react';
import {createPortal} from 'react-dom';
import type {Draft} from './recoveryStorage';
import type {HistoryVersion} from './useTimelineRecovery';
import './recovery.css';

export default function TimelineRecovery({drafts,history,status,revision,locked,onRecover,onDiscard,onVersion,onRefresh}:{drafts:Draft[];history:HistoryVersion[];status:string;revision:number;locked:boolean;onRecover:(d:Draft)=>void;onDiscard:(d:Draft)=>Promise<void>;onVersion:(revision:number)=>Promise<void>;onRefresh:()=>Promise<void>}){
  const [error,setError]=useState(''),[working,setWorking]=useState(false);
  const [open,setOpen]=useState(false),trigger=useRef<HTMLButtonElement>(null),dialog=useRef<HTMLElement>(null);
  useEffect(()=>{if(!open)return;dialog.current?.focus();const key=(e:KeyboardEvent)=>{if(e.key==='Escape'){e.stopPropagation();setOpen(false);trigger.current?.focus();}if(e.key==='Tab'){const nodes=dialog.current?.querySelectorAll<HTMLElement>('button:not(:disabled)');if(!nodes?.length)return;const first=nodes[0],last=nodes[nodes.length-1];if(e.shiftKey&&(document.activeElement===first||document.activeElement===dialog.current)){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}};document.addEventListener('keydown',key,true);return()=>document.removeEventListener('keydown',key,true);},[open]);
  async function run(fn:()=>Promise<void>){setWorking(true);setError('');try{await fn();}catch(e){setError(e instanceof Error?e.message:String(e));}finally{setWorking(false);}}
  const disabled=locked||working;
  return <div className="timeline-recovery">
    <button ref={trigger} disabled={locked} title={status||'Versiones guardadas y borradores recuperables'} aria-haspopup="dialog" aria-expanded={open} onClick={()=>setOpen(true)}>Historial y borradores{drafts.length?` · ${drafts.length}`:''}</button>
    {status&&<span className="recovery-sr" role="status">{status}</span>}
    {open&&createPortal(<div className="recovery-backdrop" onClick={e=>{if(e.target===e.currentTarget){setOpen(false);trigger.current?.focus();}}}><section className="recovery-dialog" ref={dialog} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="recovery-title"><header><h2 id="recovery-title">Historial y borradores</h2><button aria-label="Cerrar historial" onClick={()=>{setOpen(false);trigger.current?.focus();}}>×</button></header>
    {status&&<p className="recovery-status">{status}</p>}
    {error&&<p role="alert">{error}</p>}
    {drafts.length>0&&<details open className="recovery-drafts"><summary>Borradores recuperables · {drafts.length}</summary><p>Recuperar carga una copia para revisar. Tu montaje guardado se conserva hasta que pulses Guardar montaje.</p>{drafts.map(d=><div key={d.client_id} className="recovery-row"><span>{new Date(d.updated_at).toLocaleString('es-PE')} · {d.timeline.clips.length} planos · base v{d.revision}{d.revision!==revision?' · versión anterior':''}</span><button disabled={disabled} onClick={()=>{onRecover(d);setOpen(false);}}>Recuperar borrador</button><button disabled={disabled} onClick={()=>void run(()=>onDiscard(d))}>Descartar borrador</button></div>)}</details>}
    <details open className="recovery-history"><summary>Historial de montajes · {history.length}</summary><p>Cargar una versión crea un borrador editable. Guardarlo añade una nueva versión y conserva las anteriores.</p><button disabled={disabled} onClick={()=>void run(onRefresh)}>Actualizar historial</button>{history.map(h=><div className="recovery-row" key={h.revision}><span>Versión {h.revision} · {h.clips} planos · {h.duration.toFixed(1)} s · {new Date(h.created_at).toLocaleString('es-PE')}</span><button disabled={disabled} onClick={()=>void run(async()=>{await onVersion(h.revision);setOpen(false);})}>Cargar versión {h.revision}</button></div>)}</details>
    </section></div>,document.body)}
  </div>;
}
