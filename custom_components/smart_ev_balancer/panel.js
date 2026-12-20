const names=['Nät L1','Nät L2','Nät L3','Laddbox L1','Laddbox L2','Laddbox L3','Solproduktion','Laddeffekt','Nätimport','Nätexport','Ansluten','Kontaktor'];
const keys=['l1','l2','l3','ev1','ev2','ev3','solar','power','grid_in','grid_out','connected','contactor'];
const limits=[15,15,15,35,35,35,360,35,20,20,35,35];
const fmt=(n,u='A')=>Number.isFinite(n)?n.toLocaleString('sv-SE',{maximumFractionDigits:u==='A'?1:2})+' '+u:'–';
function phaseBreakdown(g,c,skew,exported){
  if(!Number.isFinite(g))return {reason:'nätströmmen saknas eller är för gammal'};
  if(!Number.isFinite(exported))return {reason:'nätexport är okänd'};
  if(exported!==0)return {reason:'el matas ut på nätet'};
  if(!Number.isFinite(c))return {reason:'laddboxens fasvärde saknas eller är för gammalt'};
  if(!Number.isFinite(skew))return {reason:'mättider saknas'};
  if(Math.abs(skew)>15)return {reason:'mättiderna skiljer mer än 15 s'};
  if(c>g)return {reason:'laddboxens fasvärde är högre än nätets'};
  return {pair:[g-c,c]};
}
function grayNote(reasons){
  const groups=new Map();
  reasons.forEach(([phase,reason])=>{
    if(!groups.has(reason))groups.set(reason,[]);
    groups.get(reason).push(phase);
  });
  return groups.size?'Grått = bara nätström. '+[...groups].map(([reason,phases])=>phases.join(', ')+': '+reason).join('; ')+'.':'';
}
function meanCurrent(amps){
  if(amps.length!==3||!amps.every(Number.isFinite))return '';
  return ' ('+fmt(Math.round((amps[0]+amps[1]+amps[2])/3))+')';
}
class SmartEVLive extends HTMLElement {
  constructor(){
    super();
    this.attachShadow({mode:'open'}).innerHTML=`
<style>
:host([data-dark]){color-scheme:dark}
:host{color-scheme:light;display:block;height:100%;overflow:auto;background:var(--primary-background-color,light-dark(#f3f6f7,#11191a));color:var(--primary-text-color,light-dark(#13393a,#eef6f5));font:16px/1.5 system-ui}
main{max-width:900px;margin:auto;padding:16px}header,.row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
header{position:relative;justify-content:flex-start}header b{margin-right:auto}
section{margin:14px 0;background:var(--card-background-color,light-dark(white,#202829));border:1px solid var(--divider-color,light-dark(#dfe6e7,#394849));border-radius:20px;padding:20px}
.hero{background:#103d40;color:white}.hero strong{display:block;font-size:clamp(34px,6vw,58px);color:#99f2cd}
small{font-size:14px}h2{font-size:18px;margin:0 0 12px}summary{cursor:pointer}
.track{height:28px;display:flex;border-radius:6px;background:linear-gradient(to right,light-dark(#e9eeee,#394546) 96.875%,light-dark(#ffe4bf,#906639) 96.875%);margin:5px 0 14px;overflow:hidden}
.track span{background:light-dark(#104747,#215d61);color:white;text-align:center;line-height:28px;white-space:nowrap;overflow:hidden;font-size:13px;font-weight:650;flex:none}

#guardToggle,#sourceHealth summary{font:600 14px/20px system-ui;display:flex;align-items:center;gap:8px;list-style:none;padding:5px 11px;background:var(--card-background-color,light-dark(white,#202829));color:var(--primary-text-color,light-dark(#13393a,#eef6f5));border:1px solid var(--divider-color,light-dark(#dfe6e7,#394849));border-radius:20px;cursor:pointer}
#guardToggle:disabled{opacity:.6;cursor:default}
#guardToggle.on{background:light-dark(#d6f6e8,#123e32);color:light-dark(#07563e,#a1f4cd);border-color:light-dark(#a1dbc3,#337b61)}
#guardToggle.warn{background:light-dark(#ffead1,#542e16);color:light-dark(#853609,#ffce98)}
#guardFeedback:empty{display:none}#guardFeedback,.hot{color:light-dark(#a03915,#ffad86)}
#sourceHealth summary::-webkit-details-marker{display:none}
#sourceHealth summary:after{content:'';width:6px;height:6px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:translateY(-2px) rotate(45deg);opacity:.7}
#sourceHealth[open] summary:after{transform:translateY(2px) rotate(225deg)}
.health-dot{width:9px;height:9px;border-radius:50%;background:light-dark(#c64e4e,#ff857e)}
#sourceHealth.ok .health-dot{background:light-dark(#229b65,#57d99e)}
.health-list{position:absolute;z-index:20;right:0;top:calc(100% + 6px);width:min(360px,100%);box-sizing:border-box;max-height:min(65vh,560px);overflow:auto;overscroll-behavior:contain;padding:5px 14px;border:1px solid var(--divider-color,light-dark(#dfe6e7,#394849));border-radius:14px;background:var(--card-background-color,light-dark(white,#202829));box-shadow:0 8px 26px light-dark(#1233,#0008)}
.health-list .row{font-size:14px;padding:7px 0;border-bottom:1px solid var(--divider-color,light-dark(#dfe6e7,#394849))}
.health-list .row:last-child{border:0}.health-list span{color:light-dark(#137358,#80e5bb);font-variant-numeric:tabular-nums}.health-list .warn{color:light-dark(#ac3815,#ffab92);font-weight:600}
.info,#guardFeedback,#events{font-size:14px}
#events{max-height:210px;overflow:auto;overscroll-behavior:contain;overflow-anchor:none}
.entry{display:grid;grid-template-columns:9px 1fr auto;align-items:baseline;gap:3px 10px;padding:12px 0;border-top:1px solid var(--divider-color,light-dark(#dfe6e7,#394849))}
.entry:before{content:'';width:8px;height:8px;background:#699092;border-radius:50%}
.entry.ok:before{background:light-dark(#19845c,#60dca4)}.entry.warn:before{background:#d78012}.entry.error:before{background:light-dark(#bd4033,#ff857e)}
.entry.error b{color:light-dark(#ac3815,#ffab92)}.entry small{grid-column:2/-1;color:var(--secondary-text-color,light-dark(#455f60,#becdcc))}.entry time{font-size:12px;font-variant-numeric:tabular-nums}
@media(max-width:540px){header b{flex:1 0 70%}#sourceHealth{margin-left:auto}.entry time{grid-column:2/-1}.entry{grid-template-columns:8px 1fr}}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:14px}.legend b:before{content:'';display:inline-block;width:10px;height:10px;background:light-dark(#104747,#215d61);margin-right:6px;border-radius:3px}.legend b+b:before{background:light-dark(#137e5f,#0a805b)}
.track span+span{background:light-dark(#137e5f,#0a805b)}.single span{background:#687579}
button.history{background:transparent;color:inherit;font:inherit;border:0;text-align:left;padding:0}
button.history:not(:disabled){cursor:pointer}
button.history:not(:disabled):hover,button.history:focus-visible{text-decoration:underline;text-underline-offset:3px}
.metrics button{min-height:44px}
.health-list button.history{display:flex;width:100%;font-size:14px;padding:7px 0;border-bottom:1px solid var(--divider-color,light-dark(#dfe6e7,#394849))}
</style><main><header><ha-menu-button></ha-menu-button><b>Smart EV Balancer</b><button type="button" id="guardToggle" aria-pressed="false" disabled>Säkringsvakt –</button>
<details id="sourceHealth"><summary id="health"><span class="health-dot" aria-hidden="true"></span><span id="healthCount" aria-live="polite">–/12</span></summary>
<div class="health-list">${names.map((n,i)=>`<button disabled type="button" class="history row" data-key="${keys[i]}">${n}<span id="age${i}"></span></button>`).join('')}</div></details></header>
<div id="guardFeedback" role="status"></div>
<section class="hero"><div class="row"><b id="car"></b><small id="stamp"></small></div><strong><span id="power"></span><span id="mean" title="Medelström för laddboxens tre faser" style="font-size:.72em;white-space:nowrap"></span></strong><div id="ev"></div></section>
<section><div class="row"><h2>Nätström per fas</h2><small>3 × 16 A · Förvarning 15,5 A</small></div>
${[1,2,3].map(i=>`<div class="row"><b>L${i}</b><span id="l${i}"></span></div><div class="track"><span></span><span></span></div>`).join('')}
<div class="legend"><b>Övrig nettolast</b><b>Laddbox</b></div><small id="note"></small><div id="margin"></div></section>
<section class="row metrics">${['Nätimport','Nätexport','Solproduktion'].map((n,i)=>`<button disabled type="button" class="history" data-key="${keys[[8,9,6][i]]}">${n}<br><b id="p${i}"></b></button>`).join('')}</section>
<div class="info">Begränsande fas · <b id="limiting"></b><br>Stopp via Tibber vid minst 15,5 A i 10 s eller direkt över 16 A. Molnanrop kan dröja eller utebli. Ingen automatisk återstart.</div>
<section><h2>Händelselogg</h2><div id="events" tabindex="0" role="region" aria-label="Senaste händelser">Inga händelser ännu.</div></section></main>`;
    const menu=this.shadowRoot.getElementById('sourceHealth');
    this.historyButtons=this.shadowRoot.querySelectorAll('button.history');
    this.historyButtons.forEach(b=>b.onclick=()=>{
      const entityId=this.data?.entities?.[b.dataset.key];
      if(!this.online||!entityId||!this.h?.states?.[entityId])return;
      menu.open=false;
      this.dispatchEvent(new CustomEvent('hass-more-info',{detail:{entityId},bubbles:true,composed:true}));
    });
    this.outside=e=>{if(menu.open&&!e.composedPath().includes(menu))menu.open=false};
    this.onkeydown=e=>{if(e.key==='Escape'&&menu.open){menu.open=false;this.shadowRoot.getElementById('health').focus()}};
    this.shadowRoot.getElementById('guardToggle').onclick=()=>this.toggleGuard();
  }
  connectedCallback(){
    this.visible=()=>{if(!document.hidden){this.next=0;this.update()}};
    document.addEventListener('pointerdown',this.outside,true);
    document.addEventListener('visibilitychange',this.visible);
    this.tick=setInterval(()=>this.update(),1000);
    this.update()
  }
  disconnectedCallback(){
    clearInterval(this.tick);
    document.removeEventListener('pointerdown',this.outside,true);
    document.removeEventListener('visibilitychange',this.visible);
    this.data=null;this.next=0
  }
  set narrow(v){this.shadowRoot.querySelector('ha-menu-button').narrow=v}
  set hass(h){
    const dark=!!h.themes?.darkMode;
    if(this.dark!==dark){
      this.dark=dark;
      this.toggleAttribute('data-dark',dark);
    }
    this.shadowRoot.querySelector('ha-menu-button').hass=h;
    this.h=h;
    const prev=this.source;
    this.source=h.states[this.sourceId];
    if(!this.source?.attributes.smart_ev_guard){
      this.source=Object.values(h.states).find(x=>x.attributes.smart_ev_guard===true);
      this.sourceId=this.source?.entity_id
    }
    const online=h.connected!==false;
    if(prev!==this.source||online!==this.online){
      this.online=online;
      if(!online||!this.source)this.data=null;
      this.next=0;this.update()
    }
  }
  async toggleGuard(){
    const armed=this.source?.attributes.armed;
    if(!this.online||this.guardBusy||typeof armed!=='boolean'||this.source.state==='unavailable')return;
    if(!armed&&!confirm('Aktivera säkringsvakten? Den kan begära laddstopp via Tibber, även efter omstart. Den återstartar inte laddningen och ersätter inte säkringsskyddet.'))return;
    const feedback=this.shadowRoot.getElementById('guardFeedback');
    feedback.textContent='';
    this.guardBusy=true;this.draw();
    try{
      await this.h.callWS({type:'smart_ev_balancer/set_guard',expected:armed,enabled:!armed,confirmed:!armed});
    }catch(e){
      feedback.textContent=({changed:'Statusen ändrades. Läs av läget igen.',
        tibber_unavailable:'Kontrollera att rätt bil fortfarande är vald i Better Tibber.',
        reload_failed:'Inställningen sparades, men integrationen laddades inte om. Kontrollera status.'})[e?.code]||'Ändringen kunde inte bekräftas. Kontrollera status.';
    }finally{
      this.guardBusy=false;this.next=0;void this.update();
    }
  }
  showEvents(events){
    if(!events?.length||this.since===events[0].id)return;
    const list=this.shadowRoot.getElementById('events'),scroll=list.scrollTop,previous=list.scrollHeight;
    const rows=events.map(event=>{
      const row=document.createElement('div');
      row.className='entry '+event.kind;
      const title=document.createElement('b'),time=document.createElement('time'),reason=document.createElement('small');
      const date=new Date(event.at*1000);
      time.dateTime=date.toISOString();
      time.textContent=date.toLocaleString('sv-SE',{timeZone:this.h?.config?.time_zone,day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',second:'2-digit'});
      title.textContent=event.title;reason.textContent=event.reason;
      row.append(title,time,reason);
      return row
    });
    list.replaceChildren(...rows);
    if(scroll)list.scrollTop=scroll+list.scrollHeight-previous;
    this.since=events[0].id
  }
  async update(){
    if(!this.isConnected||document.hidden)return;
    if(this.online&&this.source&&!this.busy&&!(Date.now()<this.next)){
      this.busy=true;this.next=Date.now()+5000;
      const source=this.source,requested=Date.now();
      try{
        const data=await this.h.callWS({type:'smart_ev_balancer/measurements',since:this.since||''});
        if(this.online&&this.isConnected&&this.source===source){this.requested=requested;this.data=data;this.showEvents(data.events)}
      }catch{this.data=null}
      finally{this.busy=false}
    }
    if(this.isConnected&&!document.hidden)this.draw()
  }
  draw(){
    const el=id=>this.shadowRoot.getElementById(id),put=(id,v)=>{if(el(id).textContent!==v)el(id).textContent=v};
    const armed=this.source?.attributes.armed;
    el('guardToggle').disabled=!!this.guardBusy||!this.online||typeof armed!=='boolean'||this.source?.state==='unavailable';

    // Age reports on the HA clock, conservatively including request latency.
    const d=this.data,now=d?.sample+(Date.now()-this.requested)/1000;
    const live=this.online&&d&&now>=d.sample&&now-d.sample<12;
    this.historyButtons.forEach(b=>{
      const id=d?.entities?.[b.dataset.key];
      b.disabled=!this.online||!id||!this.h?.states?.[id];
      b.title=b.disabled?'Ingen tillgänglig entitet':'Visa historik · '+id;
    });
    const status=live?this.source.state:'unavailable';
    const label={idle:'i beredskap',monitoring:'övervakar',pending:'stoppar…',stale:'mätdata saknas',error:'kontrollera bilen',tibber_unavailable:'Tibber saknas'};
    const button=el('guardToggle'),normal=['idle','monitoring'].includes(status);
    button.setAttribute('aria-pressed',String(armed===true));
    button.className=armed?(normal?'on':'warn'):'';
    button.title=armed?'Stäng av säkringsvakten':'Aktivera säkringsvakten';
    const extra=armed&&!normal?' · '+(label[status]||'ej redo'):'';
    put('guardToggle',this.guardBusy?'Ändrar…':'Säkringsvakt '+(armed===true?'på':armed===false?'av':'–')+extra);
    const selected=k=>!d?.entities||!!d.entities[k];
    const total=keys.filter(selected).length;
    const v=keys.map((k,i)=>{
      const age=now-d?.times?.[k], value=d?.values?.[k];
      const ok=selected(k)&&live&&age>=0&&age<=limits[i]&&Number.isFinite(value);
      el('age'+i).className=ok?'':'warn';
      put('age'+i,!selected(k)?'Ej vald':ok?'OK · '+Math.floor(age)+' s':live&&age>limits[i]?'För gammal · '+Math.floor(age)+' s':'Saknas');
      return ok?value:null;
    });
    const count=v.filter(Number.isFinite).length;
    put('healthCount',count+'/'+total);
    el('sourceHealth').className=total>0&&count===total?'ok':'warn';
    el('health').setAttribute('aria-label','Sensorhälsa, '+count+' av '+total+' aktuella');
    put('stamp',live?'Avläst '+new Date(d.sample*1000).toLocaleTimeString('sv-SE'):'Väntar på mätdata');
    put('car',v[10]==null?'Anslutning okänd':v[10]===0?(v[11]||v[7]>0?'Motstridiga värden':'Urkopplad'):v[11]===1&&v[7]>0.1?'Laddar':'Ansluten');
    put('power',fmt(v[7],'kW'));
    put('mean',meanCurrent(v.slice(3,6)));
    put('ev','Laddbox · '+v.slice(3,6).map((a,i)=>'L'+(i+1)+' '+fmt(a)).join('  ·  '));
    const grid=v.slice(0,3);
    const gray=[],small=[];
    this.shadowRoot.querySelectorAll('.track').forEach((bar,i)=>{
      const a=grid[i],c=v[i+3],name='l'+(i+1);
      put(name,fmt(a));el(name).className=a>=15.5?'hot':'';
      const {pair,reason}=phaseBreakdown(a,c,d?.times?.[name]-d?.times?.['ev'+(i+1)],v[9]);
      if(!pair&&a!=null)gray.push(['L'+(i+1),reason]);
      bar.classList.toggle('single',!pair);
      const parts=pair||[a??0,0];
      bar.title=pair?'Övrigt ≈ '+fmt(parts[0])+' · Laddbox '+fmt(c):a==null?'Ingen nätström att visa':'Endast nätström: '+reason;
      bar.setAttribute('aria-label',bar.title);
      [...bar.children].forEach((seg,j)=>{
        const pct=100*parts[j]/Math.max(16,a??0), width=bar.clientWidth*pct/100;
        seg.style.width=pct+'%';
        seg.textContent=width>=48?fmt(parts[j]):width>=26?fmt(parts[j]).replace(' A',''):'';
        if(pair&&parts[j]>0&&width<26)small.push('L'+(i+1)+(j?' laddbox ':' övrigt ')+fmt(parts[j]));
      });
    });
    put('note',(small.length?small.join(' · ')+'. ':'')+'Övrigt uppskattas som nätström minus laddbox. Fasordning antas.'+(gray.length?' '+grayNote(gray):''));
    const peak=Math.max(...grid);
    put('limiting',grid.every(Number.isFinite)?grid.map((a,i)=>a===peak?'L'+(i+1):null).filter(Boolean).join(' / ')+' · '+fmt(peak):'–');
    put('margin',peak>16?'Över 16 A på L'+(grid.indexOf(peak)+1)+' · '+fmt(peak-16):grid.every(Number.isFinite)?'Nätmarginal till 16 A · '+fmt(16-peak):'Nätmarginal saknas');
    [8,9,6].forEach((k,i)=>put('p'+i,fmt(v[k],'kW')));
  }
}
const tag='smart-ev-live';
if(!customElements.get(tag))customElements.define(tag,SmartEVLive);
