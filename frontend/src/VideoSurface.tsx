import React from 'react';

export type ContentRect={source_width:number;source_height:number;x:number;y:number;width:number;height:number;cropped:boolean};

export default function VideoSurface({src,videoRef,rect,fill,background=false,hidden=false,onReady}:{src:string;videoRef:React.RefObject<HTMLVideoElement|null>;rect:ContentRect|null;fill:'cover'|'contain';background?:boolean;hidden?:boolean;onReady:()=>void}){
  const ratio=rect?rect.width/rect.height:9/16;
  const fullWidth=(fill==='contain')===(ratio>=9/16);
  const width=fullWidth?100:ratio/(9/16)*100;
  const height=fullWidth?(9/16)/ratio*100:100;
  const frame:React.CSSProperties=rect?{width:`${width}%`,height:`${height}%`,left:`${(100-width)/2}%`,top:`${(100-height)/2}%`}:{inset:0};
  const video:React.CSSProperties=rect?{inset:'auto',width:`${rect.source_width/rect.width*100}%`,height:`${rect.source_height/rect.height*100}%`,left:`${-rect.x/rect.width*100}%`,top:`${-rect.y/rect.height*100}%`,objectFit:'fill'}:{objectFit:fill};
  return <div className={`video-surface ${background?'video-surface-background':''} ${hidden?'hidden':''}`}><div style={frame}><video ref={videoRef} src={src} playsInline muted={background} preload="auto" style={video} onLoadedMetadata={onReady}/></div></div>;
}
