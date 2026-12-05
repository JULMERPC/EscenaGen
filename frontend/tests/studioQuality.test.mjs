import test from 'node:test';
import assert from 'node:assert/strict';
import {duckGain,speechRanges} from '../src/audioEnvelope.ts';
import {frameGeometry} from '../src/clipGeometry.ts';
import {sameTimeline} from '../src/recoveryStorage.ts';
import {soundSuggestions} from '../src/soundPlacement.ts';

test('preview lowers music through voice and original audio, including attack and release',()=>{
  const doc={narration:{asset_id:'voice',offset:1,source_start:.2,duration:2,muted:false,volume:1},captions:[{start:1,end:1.5},{start:1.6,end:2}],clips:[{start:0,end:1,source_volume:0},{start:0,end:1,source_volume:0},{start:0,end:1,source_volume:1}]};
  const ranges=speechRanges(doc,3,()=>2.2);
  assert.deepEqual(ranges,[[1,3]]);
  assert.equal(duckGain(.8,ranges,.3),1);
  assert(Math.abs(duckGain(.96,ranges,.3)-.65)<1e-9);
  assert.equal(duckGain(2.5,ranges,.3),.3);
  assert(Math.abs(duckGain(3.14,ranges,.3)-.65)<1e-9);
  assert.equal(duckGain(3.4,ranges,.3),1);
  assert.deepEqual(speechRanges({...doc,narration:{...doc.narration,muted:true},clips:[]},3,()=>2.2),[]);
});
test('horizontal monitor fits wide footage without the vertical containment geometry',()=>{
  const horizontal=frameGeometry(16/9,'contain',{},16/9);
  assert.deepEqual(horizontal,{width:100,height:100,left:0,top:0});
  assert(frameGeometry(16/9,'contain').height<40);
  assert(frameGeometry(9/16,'contain',{},16/9).width<40);
});
test('legacy drafts remain unchanged until format or mixing settings actually change',()=>{
  const legacy={clips:[]};
  assert(sameTimeline(legacy,{...legacy,output_format:'vertical',duck_music:false,duck_level:.3}));
  assert(!sameTimeline(legacy,{...legacy,output_format:'horizontal'}));
  assert(!sameTimeline(legacy,{...legacy,duck_music:true}));
});
test('sound suggestions stay inside the montage and avoid crowding the question with a hit',()=>{
  const doc={clips:[{start:10,end:12},{start:0,end:3},{start:4,end:8}],captions:[{start:0,end:2,text:'¿Podrá hacerlo?'}]};
  const suggestions=soundSuggestions(doc);
  assert.deepEqual(suggestions.map(s=>[s.preset,s.offset]),[['beep',2],['hit',5]]);
  assert.deepEqual(soundSuggestions({clips:[{start:0,end:.2}],captions:[]}),[]);
  assert.deepEqual(soundSuggestions({...doc,captions:[]}).map(s=>[s.preset,s.offset]),[['hit',2],['riser',3.5]]);
});
