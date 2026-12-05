type SoundDoc={clips:{start:number;end:number}[];captions:{start:number;end:number;text:string}[]};
export type SoundSuggestion={preset:string;offset:number;volume:number;reason:string};

export function soundSuggestions(doc:SoundDoc):SoundSuggestion[]{
  const total=doc.clips.reduce((sum,c)=>sum+c.end-c.start,0);
  const suggestions:SoundSuggestion[]=[];
  const question=doc.captions.find(c=>/[?？]\s*$/.test(c.text)&&c.end<total-.5);
  if(question)suggestions.push({preset:'beep',offset:question.end,volume:.3,reason:'Al terminar la primera pregunta'});
  let cursor=0;
  const cuts=doc.clips.slice(0,-1).map(c=>cursor+=c.end-c.start).filter(t=>t>=1&&t<total-.5);
  const first=cuts.find(t=>!question||Math.abs(t-question.end)>.75);
  if(first!==undefined)suggestions.push({preset:'hit',offset:first,volume:.45,reason:'En el primer cambio de plano disponible'});
  const last=cuts.at(-1);
  if(last!==undefined&&last>=4&&last-(first??0)>=2)
    suggestions.push({preset:'riser',offset:last-1.5,volume:.3,reason:'Un barrido que termina en el último cambio de plano'});
  return suggestions;
}
