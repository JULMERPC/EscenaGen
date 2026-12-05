import type {Timeline} from './TimelineEditor';
import {transformDefaults} from './clipGeometry.ts';

export type Draft={client_id:string;revision:number;sequence:number;timeline:Timeline;updated_at:string};
export const draftRequest=(draft:Draft)=>({revision:draft.revision,sequence:draft.sequence,timeline:draft.timeline});
type Store=Pick<Storage,'length'|'key'|'getItem'|'setItem'|'removeItem'>;
const prefix=(project:string)=>`recap-draft:${project}:`;
const key=(project:string,client:string)=>prefix(project)+client;
function validTimeline(value:Timeline){
  const number=(n:unknown)=>typeof n==='number'&&Number.isFinite(n);
  const audio=(t:Timeline['music'])=>t===null||Boolean(t&&typeof t.asset_id==='string'&&number(t.offset)&&number(t.source_start)&&number(t.volume));
  return value?.version===1&&Array.isArray(value.clips)&&Array.isArray(value.captions)&&Array.isArray(value.effects)
    &&Boolean(value.caption_style&&typeof value.caption_style.enabled==='boolean'&&number(value.caption_style.font_size)&&number(value.caption_style.margin_v))
    &&value.clips.every(c=>typeof c.id==='string'&&typeof c.asset_id==='string'&&number(c.start)&&number(c.end)&&c.end>c.start&&number(c.source_volume))
    &&value.captions.every(c=>typeof c.id==='string'&&typeof c.text==='string'&&number(c.start)&&number(c.end))
    &&value.effects.every(e=>typeof e.id==='string'&&audio(e))&&audio(value.narration)&&audio(value.music);
}
function canonical(value:unknown):string{if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';if(value&&typeof value==='object')return '{'+Object.entries(value).sort(([a],[b])=>a.localeCompare(b)).map(([k,v])=>JSON.stringify(k)+':'+canonical(v)).join(',')+'}';return JSON.stringify(value);}
export function sameTimeline(a:Timeline,b:Timeline){const normalize=(t:Timeline)=>({output_format:'vertical',duck_music:false,duck_level:.3,...t,clips:t.clips.map(c=>({...transformDefaults,...c}))});return canonical(normalize(a))===canonical(normalize(b));}
export function localDrafts(store:Store,project:string):Draft[]{
  const result:Draft[]=[];
  for(let i=0;i<store.length;i++){
    const name=store.key(i);if(!name?.startsWith(prefix(project)))continue;
    try{const d=JSON.parse(store.getItem(name)||'null') as Draft;if(d&&typeof d.client_id==='string'&&name===key(project,d.client_id)&&Number.isInteger(d.revision)&&d.revision>=0&&Number.isInteger(d.sequence)&&d.sequence>0&&Number.isFinite(Date.parse(d.updated_at))&&validTimeline(d.timeline))result.push(d);}catch{/* One damaged entry must not hide the remaining backups. */}
  }
  return result;
}
export function writeLocal(store:Store,project:string,draft:Draft){store.setItem(key(project,draft.client_id),JSON.stringify(draft));}
export function removeLocal(store:Store,project:string,draft:Pick<Draft,'client_id'|'sequence'>){
  const saved=store.getItem(key(project,draft.client_id));
  if(saved&&JSON.parse(saved).sequence<=draft.sequence)store.removeItem(key(project,draft.client_id));
}
export function mergeDrafts(...groups:Draft[][]):Draft[]{
  const result=new Map<string,Draft>();
  for(const group of groups)for(const d of group){const old=result.get(d.client_id);if(!old||d.sequence>old.sequence||(d.sequence===old.sequence&&Date.parse(d.updated_at)>Date.parse(old.updated_at)))result.set(d.client_id,d);}
  return [...result.values()].sort((a,b)=>Date.parse(b.updated_at)-Date.parse(a.updated_at));
}
