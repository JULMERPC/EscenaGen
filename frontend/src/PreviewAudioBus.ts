/** Preserve channel layout and apply editor gains above HTMLMediaElement's 1.0 ceiling. */
export class PreviewAudioBus {
  private context:AudioContext|null=null;
  private limiter:DynamicsCompressorNode|null=null;
  private nodes=new WeakMap<HTMLMediaElement,GainNode>();
  private factory:()=>AudioContext;
  constructor(factory:()=>AudioContext=()=>new AudioContext()){this.factory=factory;}
  volume(element:HTMLMediaElement,value:number,playing:boolean){
    const gain=Number.isFinite(value)?Math.max(0,Math.min(2,value)):0;
    if(!this.context&&!playing){element.volume=Math.min(1,gain);return;}
    if(!this.context){
      this.context=this.factory();this.limiter=this.context.createDynamicsCompressor();
      this.limiter.threshold.value=-.45;this.limiter.knee.value=0;this.limiter.ratio.value=20;
      this.limiter.attack.value=.003;this.limiter.release.value=.05;this.limiter.connect(this.context.destination);
    }
    let node=this.nodes.get(element);
    if(!node){node=this.context.createGain();this.context.createMediaElementSource(element).connect(node);node.connect(this.limiter!);this.nodes.set(element,node);}
    element.volume=1;node.gain.setValueAtTime(gain,this.context.currentTime);
    if(playing&&this.context.state==='suspended')void this.context.resume().catch(()=>{});
  }
  close(){if(this.context)void this.context.close().catch(()=>{});}
}
