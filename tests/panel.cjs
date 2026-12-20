const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
let Panel,now=1000000,timer,listener,requests=0,commands=[],approved=false,confirmations=0;
const document={hidden:false,
  addEventListener(type,fn){if(type==='visibilitychange')listener=fn},
  removeEventListener(type,fn){if(type==='visibilitychange'){assert.equal(fn,listener);listener=null}},
  createElement(){return {append(...children){this.children=children}}}};
const nodes={},historyButtons=['grid_in','grid_out','solar'].map(key=>({dataset:{key}}));
class Element {
  toggleAttribute(key,value){this[key]=value}
  attachShadow(){
    this.isConnected=true;
    return this.shadowRoot={
      querySelector:()=>({}),querySelectorAll:q=>q==='button.history'?historyButtons:[],
      getElementById:id=>nodes[id]??={setAttribute(k,v){this[k]=v},replaceChildren(...rows){this.rows=rows},focus(){}}
    }
  }
}
class Clock extends Date {static now(){return now}}
const ctx={
  document,CustomEvent:class{constructor(type,opts){this.type=type;Object.assign(this,opts)}},confirm(){++confirmations;return approved},Date:Clock,HTMLElement:Element,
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
  assert(historyButtons.every(b=>b.disabled));
  const arrivals=[];
  panel.dispatchEvent=event=>arrivals.push(event);
  panel.data.entities={power:'sensor.power'};
  for(const b of historyButtons){
    const id='sensor.custom_'+b.dataset.key;
    h.states[id]={entity_id:id,attributes:{}};
    panel.data.entities[b.dataset.key]=id;
    panel.draw();
    assert.equal(b.disabled,false);
    b.onclick();
    const last=arrivals.at(-1);
    assert(last.bubbles&&last.composed&&last.type==='hass-more-info');
    assert.equal(last.detail.entityId,id);
  }
  assert.equal(nodes.healthCount.textContent,'1/4');
  assert.equal(nodes.age3.textContent,'Ej vald');
  nodes.sourceHealth.open=true;
  panel.onkeydown({key:'Escape'});
  assert.equal(nodes.sourceHealth.open,false);
  panel.showEvents([{id:'1',kind:'warn',at:1000,title:'Gränsen passerad',reason:'L2'}]);
  assert.equal(nodes.events.rows[0].children[2].textContent,'L2');
  const keys=vm.runInContext('keys',ctx);
  panel.data={sample:1000,values:Object.fromEntries(keys.map(k=>[k,0])),times:Object.fromEntries(keys.map(k=>[k,1000]))};
  panel.draw();
  assert.equal(nodes.healthCount.textContent,'12/12');
  assert.equal(nodes.sourceHealth.className,'ok');
  panel.data.entities=Object.fromEntries(keys.filter((_,i)=>i<3||i===7||i>=10).map(k=>[k,'sensor.'+k]));
  panel.draw();
  assert.equal(nodes.healthCount.textContent,'6/6');
  assert.equal(nodes.sourceHealth.className,'ok');
  delete panel.data.entities;
  panel.requested=now+3600000;
  now+=3600000;
  panel.draw();
  assert.equal(nodes.healthCount.textContent,'12/12');
  panel.data.times.l2=980;
  panel.draw();
  assert.equal(nodes.healthCount.textContent,'11/12');
  assert.equal(nodes.sourceHealth.className,'warn');
  assert.equal(panel['data-dark'],false);
  panel.hass={...h,themes:{darkMode:true}};
  assert.equal(panel['data-dark'],true);
  panel.hass={...h,themes:{darkMode:false}};
  assert.equal(panel['data-dark'],false);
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
  assert.equal(nodes.guardToggle.textContent,'Säkringsvakt av');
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
  assert.equal(nodes.guardToggle.textContent,'Säkringsvakt på');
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
