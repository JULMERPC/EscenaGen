import test from 'node:test';
import assert from 'node:assert/strict';
import {localDrafts,writeLocal,removeLocal,mergeDrafts,sameTimeline,draftRequest} from '../src/recoveryStorage.ts';

class Storage {
  data=new Map();
  get length(){return this.data.size;}
  key(i){return [...this.data.keys()][i]??null;}
  getItem(k){return this.data.get(k)??null;}
  setItem(k,v){this.data.set(k,v);}
  removeItem(k){this.data.delete(k);}
}
const doc={version:1,clips:[],captions:[],effects:[],narration:null,music:null,caption_style:{enabled:true,font_size:64,margin_v:340,highlight:false}};
const draft=(client_id,sequence=1)=>({client_id,sequence,revision:4,timeline:doc,updated_at:'2026-12-04T10:00:00Z'});

test('window backups survive reload and stay isolated between projects',()=>{
  const store=new Storage();
  writeLocal(store,'p',draft('window-a'));writeLocal(store,'p',draft('window-b'));
  writeLocal(store,'other',draft('window-a',2));
  assert.equal(localDrafts(store,'p').length,2);
  assert.equal(localDrafts(store,'other')[0].sequence,2);
  store.setItem('recap-draft:p:broken','{');
  store.setItem('recap-draft:p:incomplete',JSON.stringify({...draft('incomplete'),timeline:{clips:[],captions:[]}}));
  assert.equal(localDrafts(store,'p').length,2);
});
test('older server response cannot replace a newer offline backup',()=>{
  const newer={...draft('window',4),updated_at:'2026-12-04T10:00:01Z'};
  assert.deepEqual(mergeDrafts([newer],[draft('window',3)]),[newer]);
});
test('cleanup after a save cannot erase edits made after that save',()=>{
  const store=new Storage();writeLocal(store,'p',draft('window',5));
  removeLocal(store,'p',draft('window',4));assert.equal(localDrafts(store,'p').length,1);
  removeLocal(store,'p',draft('window',5));assert.equal(localDrafts(store,'p').length,0);
});
test('equivalent JSON key order does not offer redundant recovery',()=>{
  assert(sameTimeline(doc,{...doc,caption_style:{highlight:false,margin_v:340,font_size:64,enabled:true}}));
});
test('storage quota failures are surfaced to the caller',()=>{
  const store=new Storage();store.setItem=()=>{throw Error('quota');};
  assert.throws(()=>writeLocal(store,'p',draft('window')),/quota/);
});
test('draft transport respects the strict API contract',()=>{
  assert.deepEqual(draftRequest(draft('window')),{revision:4,sequence:1,timeline:doc});
});
