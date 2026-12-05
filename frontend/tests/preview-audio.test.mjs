import test from 'node:test';
import assert from 'node:assert/strict';
import {PreviewAudioBus} from '../src/PreviewAudioBus.ts';

test('200 percent uses Web Audio gain and never attaches a media source twice',()=>{
  const nodes=[];let attached=0,closed=false,resumed=false;
  const context={state:'suspended',currentTime:2,destination:{},
    createDynamicsCompressor:()=>({threshold:{},knee:{},ratio:{},attack:{},release:{},connect(){}}),
    createMediaElementSource:()=>{attached++;return {connect(){}};},
    createGain:()=>{const node={gain:{setValueAtTime(value){this.value=value;}},connect(){}};nodes.push(node);return node;},
    resume:async()=>{resumed=true;},close:async()=>{closed=true;}};
  const bus=new PreviewAudioBus(()=>context),media={volume:0};
  bus.volume(media,2,true);assert.equal(nodes[0].gain.value,2);assert.equal(media.volume,1);
  bus.volume(media,.4,true);assert.equal(nodes[0].gain.value,.4);assert.equal(attached,1);assert(resumed);
  bus.volume(media,0,false);assert.equal(nodes[0].gain.value,0);
  bus.close();assert(closed);
});
test('paused inspection does not create or unlock an audio context',()=>{
  const bus=new PreviewAudioBus(()=>{throw Error('must remain lazy');});
  const media={volume:1};bus.volume(media,.3,false);assert.equal(media.volume,.3);
});
