export type ClipSelection = {ids:string[];primary:string;anchor:string};
export const emptySelection:ClipSelection = {ids:[],primary:'',anchor:''};
type Identified = {id:string};
type Timed = Identified & {asset_id:string;start:number;end:number};
const round = (value:number) => Math.round(value*1000)/1000;

export function reconcileSelection(clips:Identified[], selection:ClipSelection):ClipSelection {
  const ids=clips.filter(c=>selection.ids.includes(c.id)).map(c=>c.id);
  const primary=ids.includes(selection.primary)?selection.primary:ids[0]||'';
  return {ids,primary,anchor:clips.some(c=>c.id===selection.anchor)?selection.anchor:primary};
}

export function selectClip(clips:Identified[], selection:ClipSelection, id:string, toggle=false, range=false):ClipSelection {
  if(!clips.some(c=>c.id===id))return reconcileSelection(clips,selection);
  if(range) {
    const anchor=clips.some(c=>c.id===selection.anchor)?selection.anchor:id;
    const a=clips.findIndex(c=>c.id===anchor),b=clips.findIndex(c=>c.id===id);
    const ids=clips.slice(Math.min(a,b),Math.max(a,b)+1).map(c=>c.id);
    return reconcileSelection(clips,{ids:toggle?[...selection.ids,...ids]:ids,primary:id,anchor});
  }
  const ids=toggle?(selection.ids.includes(id)?selection.ids.filter(v=>v!==id):[...selection.ids,id]):[id];
  return reconcileSelection(clips,{ids,primary:id,anchor:id});
}

// The destination is an unselected clip, so moving a disjoint selection is unambiguous.
export function moveSelected<T extends Identified>(clips:T[], ids:string[], target:string, after=false):T[] {
  const selected=new Set(ids),block=clips.filter(c=>selected.has(c.id));
  if(!block.length||selected.has(target))return clips;
  const rest=clips.filter(c=>!selected.has(c.id)),index=rest.findIndex(c=>c.id===target);
  if(index<0)return clips;
  const at=index+(after?1:0);
  return [...rest.slice(0,at),...block,...rest.slice(at)];
}

export function stepSelected<T extends Identified>(clips:T[], ids:string[], direction:-1|1):T[] {
  const selected=new Set(ids),indices=clips.flatMap((c,i)=>selected.has(c.id)?[i]:[]);
  if(!indices.length)return clips;
  const index=direction<0?indices[0]-1:indices.at(-1)!+1;
  return clips[index]?moveSelected(clips,ids,clips[index].id,direction>0):clips;
}

export function duplicateSelected<T extends Identified>(clips:T[], ids:string[], makeId:()=>string):{clips:T[];ids:string[]} {
  const selected=new Set(ids),copies=clips.filter(c=>selected.has(c.id)).map(c=>({...c,id:makeId()}));
  const last=clips.reduce((last,c,i)=>selected.has(c.id)?i:last,-1);
  if(last<0)return {clips,ids:[]};
  return {clips:[...clips.slice(0,last+1),...copies,...clips.slice(last+1)],ids:copies.map(c=>c.id)};
}

// Apply one relative trim to every selected clip, bounded by the shortest source.
export function trimSelected<T extends Timed>(clips:T[], ids:string[], edge:'start'|'end', delta:number, duration:(assetId:string)=>number|undefined):T[] {
  const selected=new Set(ids),items=clips.filter(c=>selected.has(c.id));
  if(!items.length)return clips;
  const lower=Math.max(...items.map(c=>edge==='start'?-c.start:c.start+.1-c.end));
  const upper=Math.min(...items.map(c=>edge==='start'?c.end-.1-c.start:(duration(c.asset_id)??c.end)-c.end));
  const change=round(Math.min(upper,Math.max(lower,delta)));
  if(!change)return clips;
  return clips.map(c=>selected.has(c.id)?{...c,[edge]:round(c[edge]+change)}:c);
}

export function clipsInRange<T extends Timed>(clips:T[], start:number, end:number):string[] {
  const lo=Math.min(start,end),hi=Math.max(start,end);let cursor=0;
  return clips.flatMap(c=>{const at=cursor;cursor+=c.end-c.start;return cursor>lo&&at<hi?[c.id]:[];});
}
