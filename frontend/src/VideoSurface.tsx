import React from 'react';
import {cropRect,frameGeometry,type ClipTransform,type ContentRect} from './clipGeometry';

export type {ContentRect} from './clipGeometry';

export default function VideoSurface({src,videoRef,rect:originalRect,fill,transform={},canvasRatio=9/16,background=false,hidden=false,onReady}:{src:string;videoRef:React.RefObject<HTMLVideoElement|null>;rect:ContentRect|null;fill:'cover'|'contain';transform?:ClipTransform;canvasRatio?:number;background?:boolean;hidden?:boolean;onReady:()=>void}){
  const rect=originalRect?cropRect(originalRect,transform):null;
  const ratio=rect?rect.width/rect.height:9/16;
  const {width,height,left,top}=frameGeometry(ratio,fill,background?{}:transform,canvasRatio);
  const frame:React.CSSProperties={width:`${width}%`,height:`${height}%`,left:`${left}%`,top:`${top}%`};
  const video:React.CSSProperties=rect?{inset:'auto',width:`${rect.source_width/rect.width*100}%`,height:`${rect.source_height/rect.height*100}%`,left:`${-rect.x/rect.width*100}%`,top:`${-rect.y/rect.height*100}%`,objectFit:'fill'}:{objectFit:fill};
  return <div className={`video-surface ${background?'video-surface-background':''} ${hidden?'hidden':''}`}><div style={frame}><video ref={videoRef} src={src} playsInline muted={background} preload="auto" style={video} onLoadedMetadata={onReady}/></div></div>;
}
