export type ClipTransform={scale?:number;position_x?:number;position_y?:number;crop_top?:number;crop_bottom?:number;crop_left?:number;crop_right?:number};
export type ContentRect={source_width:number;source_height:number;x:number;y:number;width:number;height:number;cropped:boolean};
export const transformDefaults={scale:1,position_x:0,position_y:0,crop_top:0,crop_bottom:0,crop_left:0,crop_right:0};
export function cropRect(rect:ContentRect,clip:ClipTransform):ContentRect{
  const l=Math.floor(rect.width*(clip.crop_left||0)/200)*2,r=Math.floor(rect.width*(clip.crop_right||0)/200)*2;
  const t=Math.floor(rect.height*(clip.crop_top||0)/200)*2,b=Math.floor(rect.height*(clip.crop_bottom||0)/200)*2;
  return {...rect,x:rect.x+l,y:rect.y+t,width:Math.max(2,rect.width-l-r),height:Math.max(2,rect.height-t-b),cropped:rect.cropped||Boolean(l+r+t+b)};
}
export function frameGeometry(ratio:number,fill:'cover'|'contain',clip:ClipTransform={},canvasRatio=9/16){
  const fullWidth=(fill==='contain')===(ratio>=canvasRatio),scale=clip.scale??1;
  const width=(fullWidth?100:ratio/canvasRatio*100)*scale,height=(fullWidth?canvasRatio/ratio*100:100)*scale;
  return {width,height,left:(100-width)/2+(clip.position_x||0)/2,top:(100-height)/2+(clip.position_y||0)/2};
}
