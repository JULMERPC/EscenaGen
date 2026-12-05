type Track={asset_id:string;offset:number;source_start:number;duration:number|null;muted:boolean;volume:number};
type AudioDoc={narration:Track|null;clips:{start:number;end:number;source_volume:number}[];captions:{start:number;end:number}[]};
export function speechRanges(doc:AudioDoc,total:number,duration:(id:string)=>number){
  const ranges:[number,number][]=[];const voice=doc.narration;
  if(voice&&!voice.muted&&voice.volume>0){const end=Math.min(total,voice.offset+Math.min(voice.duration??total,duration(voice.asset_id)-voice.source_start));
    if(doc.captions.length)for(const c of doc.captions){if(c.end>voice.offset&&c.start<end)ranges.push([Math.max(voice.offset,c.start),Math.min(end,c.end)]);}
    else ranges.push([voice.offset,end]);}
  let cursor=0;for(const c of doc.clips){const end=cursor+c.end-c.start;if(c.source_volume>0)ranges.push([cursor,end]);cursor=end;}
  const merged:[number,number][]=[];for(const [start,end] of ranges.sort((a,b)=>a[0]-b[0])){if(end<=start)continue;const last=merged.at(-1);if(last&&start<=last[1]+.15)last[1]=Math.max(last[1],end);else merged.push([start,end]);}return merged;
}
export function duckGain(time:number,ranges:[number,number][],level:number){let result=1;for(const [start,end] of ranges){if(time<start-.08||time>end+.28)continue;const gain=time<start?1-(1-level)*(time-start+.08)/.08:time<=end?level:level+(1-level)*(time-end)/.28;result=Math.min(result,gain);}return result;}
