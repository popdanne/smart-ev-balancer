// One read-only feed per HA connection, shared by visible cards.
const feeds=new WeakMap();
function subscribe(hass,entities,listener){
  const key=hass.connection;
  if(!feeds.has(key))feeds.set(key,new Map());
  const group=feeds.get(key),signature=JSON.stringify(entities);
  let feed=group.get(signature);
  if(!feed){
    const viewers=new Set();
    let timer,busy=false;
    const poll=async()=>{
      if(busy||document.hidden||!viewers.size)return;
      busy=true;
      const start=Date.now();
      let data=null;
      try{data=await hass.callWS({type:'smart_ev_balancer/card',entities})}catch{}
      busy=false;
      if(!document.hidden)for(const draw of viewers)draw(data,start);
    };
    const visible=()=>{
      clearInterval(timer);
      if(!document.hidden){poll();timer=setInterval(poll,5000)}
    };
    feed={viewers,visible,stop(){clearInterval(timer);document.removeEventListener('visibilitychange',visible)}};
    group.set(signature,feed);
    document.addEventListener('visibilitychange',visible);
  }
  feed.viewers.add(listener);
  if(feed.viewers.size===1)feed.visible();
  return ()=>{
    feed.viewers.delete(listener);
    if(!feed.viewers.size){feed.stop();group.delete(signature)}
  };
}
const fmt=new Intl.NumberFormat('sv-SE',{maximumFractionDigits:1});
const amp=v=>Number.isFinite(v)?fmt.format(v)+' A':'–';
const kw=v=>v.toLocaleString('sv-SE',{maximumFractionDigits:2})+' kW';
const gridImport=(imported,exported)=>exported===0&&Number.isFinite(imported)&&imported>=0?kw(imported):'–';
const states={off:'Av',idle:'I beredskap',monitoring:'Övervakar',pending:'Stopp begärt',
  error:'Kontrollera bilen',stale:'Mätdata saknas',tibber_unavailable:'Tibber saknas'};
function phase(g,c,skew,exported){
  return Number.isFinite(g)&&Number.isFinite(c)&&c<=g&&Math.abs(skew)<=15&&exported===0?[g-c,c]:null;
}
function grayMessage(notes,exported){
  const gray=notes.length?'Grått visar enbart nätström · '+notes.join(', '):'';
  if(exported>0)return 'Till nätet: '+kw(exported)+(gray?' · '+gray:'');
  if(exported==null)return 'Nätexport okänd'+(gray?' · '+gray:'');
  return gray;
}
const sensors={l1:'Nät L1',l2:'Nät L2',l3:'Nät L3',ev1:'Laddbox L1',ev2:'Laddbox L2',ev3:'Laddbox L3',power:'Laddeffekt',grid_in:'Nätimport',grid_out:'Nätexport'};
const fields=[['show_guard','Visa säkringsvakt'],['show_charging','Visa laddeffekt och medelström'],
  ['show_legend','Visa färgförklaring'],['show_grid_import','Visa nätförbrukning']];
class BalancerCard extends HTMLElement{
  static getStubConfig(){return Object.fromEntries(fields.map(([k])=>[k,true]))}
  static getConfigForm(){
    const helpers={
      title:'Standardrubrik är Nätström per fas.',
      fuse_amps:'Standard 16 A. Ändrar bara kortets skala.',
      warning_amps:'Lämna tomt för 0,5 A under vald säkring.',
      sources:'Tomma fält använder integrationens val. Välj samma fasordning för nät och laddbox.'
    };
    return {
      computeLabel:field=>field.label||field.name,
      computeHelper:field=>helpers[field.name],
      schema:[
        {name:'title',label:'Rubrik',selector:{text:{}}},
        {name:'fuse_amps',label:'Säkring i diagrammet (A)',selector:{number:{min:1,max:1000,mode:'box'}}},
        {name:'warning_amps',label:'Förvarning i diagrammet (A)',selector:{number:{min:0.1,max:1000,step:0.1,mode:'box'}}},
        ...fields.map(([name,label])=>({name,label,selector:{boolean:{}}})),
        {name:'sources',type:'expandable',label:'Egna sensorer (valfritt)',icon:'mdi:access-point',
          schema:Object.entries({...sensors,guard:'Säkringsvakt'}).map(([name,label])=>({
            name,label:label+(name==='guard'?'':['power','grid_in','grid_out'].includes(name)?' (W eller kW)':' (A)'),
            selector:{entity:{domain:'sensor'}}
          }))}
      ]
    };
  }
  getCardSize(){return 6}
  getGridOptions(){return {columns:12,min_columns:6,rows:'auto'}}
  constructor(){
    super();
    const root=this.attachShadow({mode:'open'});
    root.innerHTML=`<style>
    :host{display:block;color-scheme:light;--house:light-dark(#104747,#215d61);--ev:light-dark(#137e5f,#0a805b);--hot:light-dark(#a03915,#ffad86)}
    :host([dark]){color-scheme:dark}
    ha-card{display:block;padding:16px;container-type:inline-size;color:var(--primary-text-color);font:14px/1.45 var(--paper-font-body1_-_font-family,system-ui)}
    [hidden]{display:none!important}.line,header,footer{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap}
    h2{font-size:17px;margin:0;overflow-wrap:anywhere}small{font-size:12px;color:var(--secondary-text-color)}
    button{color:inherit;font:inherit;cursor:pointer;background:none;border:none;padding:0;text-align:left}
    button:disabled{cursor:default}button:focus-visible{outline:2px solid var(--primary-color);outline-offset:3px}
    .phase{display:block;width:100%;margin-top:11px}.track{display:flex;overflow:hidden;border-radius:5px;height:24px;margin-top:4px;background:linear-gradient(to right,light-dark(#e9eeee,#394546) var(--warning-start),light-dark(#ffe4bf,#906639) var(--warning-start))}
    .track span{container-type:inline-size;overflow:hidden;white-space:nowrap;line-height:24px;color:white;background:var(--house);text-align:center;flex:none}
    .track span+span{background:var(--ev)}.single span{background:#657277}
    .track b{font-size:12px}@container(max-width:45px){.track b{display:none}}
    .legend{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin-top:12px}
    .legend b:before{content:'';display:inline-block;background:var(--house);height:9px;width:9px;border-radius:2px;margin-right:5px}.legend b+b:before{background:var(--ev)}
    footer{margin-top:12px;border-top:1px solid var(--divider-color);padding-top:10px}
    #guard{display:flex;align-items:center;gap:8px;border:1px solid var(--divider-color);border-radius:14px;padding:5px 10px;font-size:12px}
    ha-icon{color:var(--primary-color)}.hot,.hot ha-icon{color:var(--hot)}.readings{display:grid;gap:2px}.readings button{font-weight:600}
    </style><ha-card><header><h2></h2><small>3 × 16 A · Förvarning 15,5 A</small></header><small id="scale"></small>
    ${[1,2,3].map(i=>`<button class="phase"><span class="line"><b>L${i}</b><span>–</span></span><span class="track"><span><b></b></span><span><b></b></span></span></button>`).join('')}
    <div class="legend"><b>Övrig nettolast</b><b>Laddbox</b></div>
    <small id="note"></small>
    <footer><div class="readings"><button id="grid-import"></button><button id="power"></button></div><button id="guard"><ha-icon icon="mdi:shield-car"></ha-icon><span><b>Säkringsvakt</b><br><span id="status"></span></span></button></footer></ha-card>`;
    this.el=q=>root.querySelector(q);
    this.bars=[...root.querySelectorAll('.phase')];
    root.addEventListener('click',e=>{
      const entityId=e.target.closest('button')?.dataset.id;
      if(entityId&&this.h?.states[entityId])this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId},bubbles:true,composed:true}));
    });
    this.observer=new IntersectionObserver(([e])=>{this.visible=e.isIntersecting;this.sync()});
    this.receive=(data,start)=>{
      clearTimeout(this.expiry);
      this.data=data;this.start=start;this.draw();
      if(data)this.expiry=setTimeout(()=>{this.data=null;this.draw()},Math.max(0,12000-Date.now()+start));
    };
  }
  setConfig(config){
    const fuse=config.fuse_amps??16,warning=config.warning_amps??(fuse-.5);
    if(!Number.isInteger(fuse)||fuse<1||fuse>1000||!Number.isFinite(warning)||warning<=0||warning>fuse)
      throw Error('Välj säkring 1–1000 A och förvarning över 0 A upp till säkringsstorleken.');
    const ids={},sources={...config,...config.sources};
    for(const k of [...Object.keys(sensors),'guard']){
      if(!sources[k])continue;
      if(!/^sensor\.[a-z0-9_]+$/.test(sources[k]))throw Error('Felaktig sensor för '+k);
      if(k!=='guard')ids[k]=sources[k];
    }
    const changed=JSON.stringify(this.ids)!==JSON.stringify(ids);
    this.ids=ids;
    this.guardOverride=sources.guard||null;
    this.guardId=this.guardOverride;
    this.cfg={...BalancerCard.getStubConfig(),show_grid_import:false,...config,fuse,warning};
    this.el('header small').textContent='3 × '+amp(fuse)+' · Förvarning '+amp(warning);
    this.el('#scale').textContent=fuse===16&&warning===15.5?'':'Endast visningsskala. Smart EV Balancers vakt använder 16 A och 15,5 A.';
    this.style.setProperty('--warning-start',100*warning/fuse+'%');
    if(changed){this.key=undefined;this.sync()}
    this.drawGuard();
    this.el('h2').textContent=this.cfg.title||'Nätström per fas';
    this.el('.legend').hidden=!this.cfg.show_legend;
    this.el('#guard').hidden=!this.cfg.show_guard;
    this.el('#grid-import').hidden=!this.cfg.show_grid_import;
    this.el('#power').hidden=!this.cfg.show_charging;
    this.el('.readings').hidden=!this.cfg.show_grid_import&&!this.cfg.show_charging;
    this.el('footer').hidden=!this.cfg.show_guard&&!this.cfg.show_charging&&!this.cfg.show_grid_import;
    if(this.data)this.draw();
  }
  connectedCallback(){this.observer.observe(this);this.draw()}
  disconnectedCallback(){this.observer.disconnect();this.visible=false;this.sync()}
  set hass(h){
    this.h=h;
    const dark=!!h.themes?.darkMode;
    if(this.dark!==dark){this.dark=dark;this.toggleAttribute('dark',dark)}
    if(this.visible&&this.key!==(h.connected===false?null:h.connection))this.sync();
    const status=h.states[this.guardId];
    if(status!==this.guard)this.drawGuard();
  }
  sync(){
    if(!this.cfg)return;
    const key=this.isConnected&&this.visible&&this.h?.connected!==false?this.h?.connection:null;
    if(this.key===key)return;
    this.unsubscribe?.();this.unsubscribe=null;
    this.key=key;this.receive(null,0);
    if(key)this.unsubscribe=subscribe(this.h,this.ids,this.receive);
  }
  bind(button,id){button.dataset.id=id||'';button.disabled=!id}
  drawGuard(){
    const s=this.h?.states||{};
    if(!this.guardOverride&&!s[this.guardId]?.attributes.smart_ev_guard)
      this.guardId=Object.keys(s).find(id=>s[id].attributes.smart_ev_guard===true);
    this.guard=s[this.guardId];
    const state=this.key?this.guard?.state:null;
    this.el('#status').textContent=states[state]||'Otillgänglig';
    this.el('#guard').classList.toggle('hot',!['idle','monitoring','off'].includes(state));
    this.bind(this.el('#guard'),this.guardId);
  }
  draw(){
    this.drawGuard();
    const d=this.data,delay=(Date.now()-this.start)/1000;
    const read=(k,limit)=>{
      const age=d?.sample-d?.times[k]+delay;
      return delay>=0&&delay<12&&age>=0&&age<=limit?d.values[k]:null;
    };
    const currents=[],notes=[],exported=read('grid_out',20);
    this.bars.forEach((bar,i)=>{
      const name='l'+(i+1),ev='ev'+(i+1),g=read(name,15),c=read(ev,35);
      currents.push(c);
      const pair=phase(g,c,d?.times[name]-d?.times[ev],exported);
      const total=bar.querySelector('.line span');
      total.textContent=amp(g);total.classList.toggle('hot',g>=this.cfg.warning);
      this.bind(bar,d?.entities[name]);
      const track=bar.querySelector('.track');
      track.classList.toggle('single',!pair);
      const label='L'+(i+1)+' · '+amp(g)+(pair?' · Övrigt ≈ '+amp(pair[0])+' · Laddbox '+amp(c):'');
      bar.title=label;bar.setAttribute('aria-label',label);
      if(!pair&&g!=null)notes.push('L'+(i+1));
      [...track.children].forEach((part,j)=>{
        const value=(pair||[g??0,0])[j];
        part.style.width=100*value/Math.max(this.cfg.fuse,g??0)+'%';
        part.firstChild.textContent=value?amp(value):'';
      });
    });
    this.el('#note').textContent=!d?'Mätdata saknas':grayMessage(notes,exported);
    const grid=this.el('#grid-import');
    this.bind(grid,d?.entities.grid_in);
    grid.textContent='Nätförbrukning · '+gridImport(read('grid_in',20),exported);
    const power=read('power',35),button=this.el('#power');
    this.bind(button,d?.entities.power);
    const mean=Number.isFinite(power)&&currents.every(Number.isFinite)?' ('+Math.round(currents.reduce((a,b)=>a+b)/3)+' A)':'';
    button.textContent='Laddbox · '+(Number.isFinite(power)?kw(power):'–')+mean;
  }
}
const tag='smart-ev-balancer-card';
if(!customElements.get(tag)){
  customElements.define(tag,BalancerCard);
  (window.customCards??=[]).push({type:tag,name:'Smart EV Balancer',description:'Nätström per fas, laddning och säkringsvakt',preview:true});
}
