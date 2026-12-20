const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
let Panel,now=1000000,timer,listener,requests=0,commands=[],approved=false,confirmations=0;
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
const ctx={
  document,confirm(){++confirmations;return approved},Date:Clock,HTMLElement:Element,
  customElements:{get(){},define(_,cls){Panel=cls}},
  setInterval(fn){timer=fn;return fn},clearInterval(fn){assert.equal(fn,timer);timer=null}
};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('custom_components/smart_ev_balancer/panel.js','utf8'),ctx);
async function run(){
  const calc=(...values)=>vm.runInContext('phaseBreakdown('+values.map(v=>v??'null').join(',')+')',ctx);
  assert.deepEqual([...calc(12,9,15,0).pair],[3,9]);
  assert.match(calc(12,9,-16,0).reason,/15 s/);
  assert.match(calc(12,9,0,1).reason,/matas ut/);
  assert.match(calc(12,9,0,null).reason,/okänd/);
  assert.match(calc(12,null,0,0).reason,/fasvärde saknas/);
  assert.match(calc(12,13,0,0).reason,/högre/);
  assert.equal(vm.runInContext('grayNote([])',ctx),'');
  assert.equal(vm.runInContext('grayNote([["L1","export"],["L2","mättid"],["L3","export"]])',ctx),'Grått = bara nätström. L1, L3: export; L2: mättid.');
  const panel=new Panel();
  const h={connected:true,states:{'sensor.guard':{entity_id:'sensor.guard',state:'monitoring',attributes:{smart_ev_guard:true,armed:false}}},
    async callWS(msg){
      if(msg.type==='smart_ev_balancer/set_guard'){commands.push({...msg});return {armed:msg.enabled}}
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
  assert.equal(nodes.guardToggle.textContent,'Aktivera');
  await nodes.guardToggle.onclick();
  assert.equal(commands.length,0);
  approved=true;
  await nodes.guardToggle.onclick();
  assert.equal(commands.length,1);
  assert.equal(commands[0].enabled,true);
  assert.equal(commands[0].confirmed,true);
  h.states['sensor.guard']={...h.states['sensor.guard'],attributes:{smart_ev_guard:true,armed:true}};
  panel.hass=h;
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(nodes.guardToggle.textContent,'Stäng av');
  await nodes.guardToggle.onclick();
  assert.equal(commands.length,2);
  assert.equal(commands[1].enabled,false);
  assert.equal(confirmations,2);
  panel.isConnected=false;
  panel.disconnectedCallback();
  assert.equal(timer,null);
  assert.equal(listener,null);
  console.log('Panel: unrelated updates ignored, hidden polling paused, resources removed');
}
run().catch(e=>{console.error(e);process.exitCode=1});
