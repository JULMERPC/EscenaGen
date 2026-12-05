import test from 'node:test';
import assert from 'node:assert/strict';
import {emptySelection,selectClip,reconcileSelection,moveSelected,stepSelected,duplicateSelected,trimSelected,clipsInRange} from '../src/clipSelection.ts';

const clips=()=>['a','b','c','d','e'].map((id,i)=>({id,asset_id:id,start:i,end:i+2,scale:1+i/10}));
const ids=items=>items.map(c=>c.id);

test('toggle and anchored ranges support disjoint selections and select in timeline order',()=>{
  const c=clips();let s=selectClip(c,emptySelection,'b');
  s=selectClip(c,s,'d',true);assert.deepEqual(s.ids,['b','d']);
  s=selectClip(c,s,'d',true);assert.deepEqual(s.ids,['b']);assert.equal(s.primary,'b');
  s=selectClip(c,s,'a',false,true);assert.deepEqual(s.ids,['a','b','c','d']);
  s=selectClip(c,s,'e',true,true);assert.deepEqual(s.ids,['a','b','c','d','e']);
  assert.deepEqual(selectClip(c,s,'c').ids,['c']);
});

test('selection is pruned after undo, deletion or another timeline is loaded',()=>{
  const c=clips(),s={ids:['c','a','ghost'],primary:'ghost',anchor:'ghost'};
  assert.deepEqual(reconcileSelection(c,s),{ids:['a','c'],primary:'a',anchor:'a'});
  assert.deepEqual(reconcileSelection([],s),emptySelection);
});

test('moving disjoint clips preserves order and clip data; dropping on the selection is inert',()=>{
  const c=clips(),moved=moveSelected(c,['d','b'],'e',true);
  assert.deepEqual(ids(moved),['a','c','e','b','d']);
  assert.equal(moved[3],c[1]);assert.deepEqual(ids(c),['a','b','c','d','e']);
  assert.equal(moveSelected(c,['b','d'],'d'),c);
  assert.deepEqual(ids(stepSelected(c,['b','d'],-1)),['b','d','a','c','e']);
  assert.deepEqual(ids(stepSelected(c,['b','d'],1)),['a','c','e','b','d']);
  assert.equal(stepSelected(c,['a','b'],-1),c);
});

test('duplicating a disjoint selection keeps sources, creates fresh IDs and inserts after the last selected clip',()=>{
  const c=clips();let n=0;const result=duplicateSelected(c,['b','d'],()=>`copy${++n}`);
  assert.deepEqual(ids(result.clips),['a','b','c','d','copy1','copy2','e']);
  assert.deepEqual(result.ids,['copy1','copy2']);
  assert.deepEqual(result.clips[4],{...c[1],id:'copy1'});
  assert.notEqual(result.clips[4],c[1]);
});

test('group trim uses one bounded delta without crossing source ends or shrinking a clip below 0.1 seconds',()=>{
  const c=[{id:'a',asset_id:'x',start:1,end:3},{id:'b',asset_id:'y',start:5,end:6},{id:'c',asset_id:'z',start:0,end:2}];
  const shortened=trimSelected(c,['a','b'],'start',8,()=>10);
  assert.equal(shortened[0].start,1.9);assert.equal(shortened[1].start,5.9);assert.equal(shortened[2],c[2]);
  const extended=trimSelected(c,['a','b'],'end',8,id=>id==='x'?4:20);
  assert.equal(extended[0].end,4);assert.equal(extended[1].end,7);
  const restored=trimSelected(c,['a','b'],'start',-8,()=>20);
  assert.equal(restored[0].start,0);assert.equal(restored[1].start,4);
  assert.equal(trimSelected(c,['a'],'end',0,()=>10),c);
});

test('marquee handles either direction, touching boundaries and clips with different source offsets',()=>{
  const c=clips();
  assert.deepEqual(clipsInRange(c,2,6),['b','c']);
  assert.deepEqual(clipsInRange(c,6,2),['b','c']);
  assert.deepEqual(clipsInRange(c,1,5),['a','b','c']);
  assert.deepEqual(clipsInRange(c,11,12),[]);
});
