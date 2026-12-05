import {useEffect,useRef,useState} from 'react';
import type {Timeline} from './TimelineEditor';
import {type Draft,localDrafts,writeLocal,removeLocal,mergeDrafts,sameTimeline,draftRequest} from './recoveryStorage';

export type HistoryVersion={revision:number;created_at:string;duration:number;clips:number};
export function useTimelineRecovery(projectId:string,doc:Timeline|null,revision:number,dirty:boolean){
  // A new identity on each editor mount also covers duplicated tabs and
  // returning to a project whose older draft still exists.
  const [clientId]=useState(()=>crypto.randomUUID());
  const base=`/api/projects/${projectId}/timeline`;
  const [drafts,setDrafts]=useState<Draft[]>([]),[history,setHistory]=useState<HistoryVersion[]>([]),[status,setStatus]=useState('');
  const sequence=useRef(0),latest=useRef<Draft|null>(null),wasDirty=useRef(false),recovered=useRef<Draft|null>(null);
  const localOK=useRef(false);
  const view=useRef({doc,revision,dirty});view.current={doc,revision,dirty};
  const canonical=useRef<Timeline|null>(null);if(doc&&!dirty)canonical.current=doc;
  const alive=useRef(true);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  function local(){try{return localDrafts(localStorage,projectId);}catch{return [];}}
  async function json<T>(url:string,method='GET',body?:unknown):Promise<T>{
    const response=await fetch(url,{method,headers:body?{'Content-Type':'application/json'}:undefined,body:body?JSON.stringify(body):undefined});
    if(response.status===204)return undefined as T;
    const result=await response.json();if(!response.ok)throw Error(typeof result.detail==='string'?result.detail:'No se pudo actualizar el respaldo');return result as T;
  }
  function candidates(rows:Draft[]){return rows.filter(d=>d.client_id!==clientId&&(!canonical.current||!sameTimeline(d.timeline,canonical.current))&&!(recovered.current?.client_id===d.client_id&&d.sequence<=recovered.current.sequence));}
  async function refresh(){
    const backups=local();if(alive.current)setDrafts(candidates(backups));
    const results=await Promise.allSettled([json<Draft[]>(base+'/drafts'),json<HistoryVersion[]>(base+'/history')]);
    if(!alive.current)return;
    if(results[0].status==='fulfilled')setDrafts(candidates(mergeDrafts(backups,results[0].value)));
    if(results[1].status==='fulfilled')setHistory(results[1].value);
  }
  useEffect(()=>{void refresh();},[base,revision]);
  async function persist(draft:Draft){
    try{
      await json(`${base}/drafts/${draft.client_id}`,'PUT',draftRequest(draft));
      if(alive.current&&view.current.dirty&&latest.current?.sequence===draft.sequence)setStatus('Borrador guardado automáticamente');
    }catch(e){if(alive.current&&view.current.dirty&&latest.current?.sequence===draft.sequence)setStatus(`${localOK.current?'Respaldo local':'No se pudo respaldar: mantén esta ventana abierta'} · ${e instanceof Error?e.message:'sin conexión con el servidor'}`);}
  }
  async function discard(draft:Draft){
    await json(`${base}/drafts/${draft.client_id}?sequence=${draft.sequence}`,'DELETE');
    try{removeLocal(localStorage,projectId,draft);}catch{/* Server deletion succeeded; a storage error must not undo it. */}
    if(alive.current)setDrafts(rows=>rows.filter(d=>d.client_id!==draft.client_id||d.sequence>draft.sequence));
  }
  useEffect(()=>{
    if(!doc||!dirty){
      if(wasDirty.current){
        const old=latest.current,other=recovered.current;latest.current=null;recovered.current=null;
        for(const d of [old,other])if(d)void discard(d).catch(()=>{});
        setStatus('Montaje guardado');
      }
      wasDirty.current=false;return;
    }
    wasDirty.current=true;
    const draft:Draft={client_id:clientId,revision,sequence:++sequence.current,timeline:doc,updated_at:new Date().toISOString()};
    latest.current=draft;
    try{writeLocal(localStorage,projectId,draft);localOK.current=true;setStatus('Borrador protegido en este navegador');}catch{localOK.current=false;setStatus('No se pudo guardar el respaldo local; intentando guardar en el servidor…');}
    const timer=setTimeout(()=>void persist(draft),900);
    return()=>clearTimeout(timer);
  },[doc,revision,dirty,base]);
  useEffect(()=>{
    const flush=()=>{const d=latest.current;if(d&&view.current.dirty)try{writeLocal(localStorage,projectId,d);}catch{/* The visible status already reports storage errors. */}};
    const retry=()=>{const d=latest.current;if(d&&view.current.dirty)void persist(d);else void refresh();};
    window.addEventListener('pagehide',flush);window.addEventListener('online',retry);
    return()=>{flush();window.removeEventListener('pagehide',flush);window.removeEventListener('online',retry);};
  },[base]);
  function markRecovered(draft:Draft){recovered.current=draft;setDrafts(rows=>rows.filter(d=>d.client_id!==draft.client_id));}
  return {drafts,history,status,discard,refresh,markRecovered};
}
