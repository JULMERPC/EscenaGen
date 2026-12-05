import test from 'node:test';
import assert from 'node:assert/strict';
import {cropRect,frameGeometry} from '../src/clipGeometry.ts';
import {sameTimeline} from '../src/recoveryStorage.ts';

test('crop pixel rounding matches renderer and preserves source coordinates',()=>{
  const rect={source_width:1280,source_height:720,x:0,y:88,width:1280,height:540,cropped:true};
  const result=cropRect(rect,{crop_top:10,crop_bottom:10});
  assert.equal(result.y,142);assert.equal(result.height,432);assert.equal(result.source_height,720);
});
test('zoom and position act on foreground while preserving its aspect ratio',()=>{
  const a=frameGeometry(16/9,'contain'),b=frameGeometry(16/9,'contain',{scale:1.5,position_x:20});
  assert.equal(b.width,a.width*1.5);assert.equal(b.height,a.height*1.5);assert.equal(b.left,-15);
});
test('legacy clips and new default transforms describe the same draft',()=>{
  const old={clips:[{id:'c',asset_id:'a',start:0,end:1}]};
  assert(sameTimeline(old,{clips:[{...old.clips[0],scale:1,position_x:0,position_y:0,crop_top:0,crop_bottom:0,crop_left:0,crop_right:0}]}));
});
