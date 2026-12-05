import React,{useState} from 'react';
import {soundSuggestions} from './soundPlacement';

type Asset={id:string;name:string;duration:number};
type Props={projectId:string;document:{clips:{start:number;end:number}[];captions:{start:number;end:number;text:string}[]};disabled:boolean;onAdd:(asset:Asset,offset:number,volume:number)=>void};
const names:Record<string,string>={beep:'Pitido agudo',hit:'Golpe grave',riser:'Barrido de tensión'};

export default function SoundSuggestions({projectId,document,disabled,onAdd}:Props){
  const [assets,setAssets]=useState<Record<string,Asset>>({});
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const suggestions=soundSuggestions(document);
  async function prepare(){
    setBusy(true);setError('');
    try{
      for(const preset of Object.keys(names)){
        const response=await fetch(`/api/projects/${projectId}/timeline/effects/${preset}`,{method:'POST'});
        const asset=await response.json();
        if(!response.ok)throw Error(asset.detail||'No se pudo preparar el sonido');
        setAssets(previous=>({...previous,[preset]:asset}));
      }
    }catch(e){setError(e instanceof Error?e.message:String(e));}
    finally{setBusy(false);}
  }
  return <details className="sound-suggestions">
    <summary>Escuchar sonidos y sugerir acentos</summary>
    <p>Propuestas según preguntas y cambios de plano. Escúchalas y comprueba si encajan con la escena.</p>
    <button disabled={disabled||busy} onClick={()=>void prepare()}>{busy?'Preparando sonidos…':'Preparar escucha y sugerencias'}</button>
    {Object.entries(assets).map(([preset,asset])=><div key={preset}>
      <strong>{names[preset]}</strong>
      <audio aria-label={`Escuchar ${names[preset]}`} controls preload="none" src={`/api/projects/${projectId}/timeline/assets/${asset.id}/file`}/>
      {suggestions.filter(s=>s.preset===preset).map(s=><div key={s.offset}>
        <small>{s.reason} · {s.offset.toFixed(1)} s</small>
        <button disabled={disabled||busy} onClick={()=>onAdd(asset,s.offset,s.volume)}>Añadir {names[preset].toLowerCase()} en {s.offset.toFixed(1)} s</button>
      </div>)}
    </div>)}
    {Object.keys(assets).length>0&&!suggestions.length&&<p>No hay cortes o preguntas con espacio suficiente para sugerir acentos. Puedes añadir un sonido en el cursor.</p>}
    {error&&<p role="alert">{error}</p>}
  </details>;
}
