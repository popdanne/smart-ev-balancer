const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
let Panel,now=1000000,timer,listener,requests=0;
const document={hidden:false,
  addEventListener(_,fn){listener=fn},
  removeEventListener(_,fn){assert.equal(fn,listener);listener=null}};
const nodes={};
class Element {
  attachShadow(){
    this.isConnected=true;
    return this.shadowRoot={
      querySelector:()=>({}),querySelectorAll:()=>[],
      getElementById:id=>nodes[id]??={}
    }
  }
}
class Clock extends Date {static now(){return now}}
vm.runInNewContext(fs.readFileSync('custom_components/smart_ev_balancer/panel.js','utf8'),{
  document,Date:Clock,HTMLElement:Element,
  customElements:{get(){},define(_,cls){Panel=cls}},
  setInterval(fn){timer=fn;return fn},clearInterval(fn){assert.equal(fn,timer);timer=null}
});
async function run(){
  const panel=new Panel();
  const h={connected:true,states:{'sensor.guard':{entity_id:'sensor.guard',state:'monitoring',attributes:{smart_ev_guard:true}}},
    async callWS(msg){
      assert.equal(msg.type,'smart_ev_balancer/measurements');
      ++requests;
      return {sample:now/1000,values:{power:6.1},times:{power:now/1000}}
    }};
  panel.connectedCallback();
  panel.hass=h;
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(nodes.power.textContent,'6,1 kW');
  for(let i=0;i<10000;i++)panel.hass=h;
  assert.equal(requests,1);
  now+=5000;
  await panel.update();
  assert.equal(requests,2);
  document.hidden=true;
  now+=60000;
  await panel.update();
  assert.equal(requests,2);
  document.hidden=false;
  listener();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(requests,3);
  panel.isConnected=false;
  panel.disconnectedCallback();
  assert.equal(timer,null);
  assert.equal(listener,null);
  console.log('Panel: unrelated updates ignored, hidden polling paused, resources removed');
}
run().catch(e=>{console.error(e);process.exitCode=1});
