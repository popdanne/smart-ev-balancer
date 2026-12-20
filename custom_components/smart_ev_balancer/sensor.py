"""One event-driven HA entity, with a durable lock against ambiguous retries."""
import asyncio
import math
import time
try:
    import probatio as vol
except ImportError:
    import voluptuous as vol
from datetime import timedelta
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import callback
from homeassistant.auth.permissions.const import POLICY_READ
from homeassistant.components import websocket_api
from homeassistant.helpers.event import async_track_state_change_event,async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers import config_validation as cv
from . import DOMAIN,transport
from .guard import Guard
from .watch_alert import Alerts

KEYS=('l1','l2','l3','power','connected','contactor')
EXTRA=('ev1','ev2','ev3','solar','grid_in','grid_out')


def packet(hass,config,now,keys=KEYS,*,signed_card_export=False):
    values,times={},{}
    for k in keys:
        if not config.get(k):
            continue
        state=hass.states.get(config[k])
        if not state or state.attributes.get('restored'):
            continue
        if k in ('connected','contactor'):
            if state.state not in ('on','off'):
                continue
            v=int(state.state=='on')
        else:
            unit=state.attributes.get('unit_of_measurement')
            if unit not in (('W','kW') if k in ('power','solar','grid_in','grid_out') else ('A',)):
                continue
            try:
                v=float(state.state)
            except (TypeError,ValueError):
                continue
            if not math.isfinite(v):
                continue
            if signed_card_export and k=='grid_out':
                v=abs(v)
            elif v<0:
                continue
            if unit=='W':
                v/=1000
        values[k]=v
        times[k]=state.last_reported.timestamp()
    return dict(sample=now,values=values,times=times)


@websocket_api.websocket_command({'type':DOMAIN+'/measurements',vol.Optional('since'):str})
@websocket_api.require_admin
@callback
def measurements(hass,connection,msg):
    entries=hass.config_entries.async_entries(DOMAIN)
    if len(entries)!=1 or entries[0].state.value!='loaded':
        connection.send_error(msg['id'],'not_loaded','Integration unloaded')
        return
    entry=entries[0]
    result=packet(hass,entry.data,time.time(),KEYS+EXTRA)
    result['entities']={k:entry.data[k] for k in KEYS+EXTRA if entry.data.get(k)}
    events=getattr(entry,'runtime_data',None) or []
    if events and msg.get('since')!=events[0]['id']:
        result['events']=list(events)
    connection.send_result(msg['id'],result)


CARD_KEYS=('l1','l2','l3','ev1','ev2','ev3','grid_in','grid_out','power')


@websocket_api.websocket_command({'type':DOMAIN+'/card',
    vol.Optional('entities'):{vol.Optional(k):cv.entity_id for k in CARD_KEYS}})
@callback
def card_data(hass,connection,msg):
    # Only the selected, readable sensors. Never send guard events or configuration.
    entries=hass.config_entries.async_entries(DOMAIN)
    if len(entries)!=1 or entries[0].state.value!='loaded':
        connection.send_error(msg['id'],'not_loaded','Integration unloaded')
        return
    config={**entries[0].data,**msg.get('entities',{})}
    user=connection.user
    ids={k:config[k] for k in CARD_KEYS
         if (config.get(k) or '').startswith('sensor.') and (user.is_admin or user.permissions.check_entity(config[k],POLICY_READ))}
    connection.send_result(msg['id'],dict(packet(hass,ids,time.time(),ids,signed_card_export=True),entities=ids))


async def apply_guard(hass, config_entry, *, expected, enabled, confirmed):
    if config_entry.data['armed'] != expected:
        return 'changed'
    if enabled == expected:
        return None
    if enabled:
        if not confirmed:
            return 'confirm_required'
        try:
            transport.match(hass, config_entry.data)
        except (ImportError, AttributeError, ValueError, RuntimeError, KeyError):
            return 'tibber_unavailable'
    hass.config_entries.async_update_entry(
        config_entry, data=dict(config_entry.data, armed=enabled))
    if not await hass.config_entries.async_reload(config_entry.entry_id):
        return 'reload_failed'
    return None


@websocket_api.websocket_command({
    'type': DOMAIN+'/set_guard', vol.Required('expected'): bool,
    vol.Required('enabled'): bool, vol.Required('confirmed'): bool,
})
@websocket_api.require_admin
@websocket_api.async_response
async def set_guard(hass, connection, msg):
    async with hass.data[DOMAIN]:
        entries=hass.config_entries.async_entries(DOMAIN)
        if len(entries)!=1 or entries[0].state.value!='loaded':
            connection.send_error(msg['id'],'not_loaded','Integration unloaded')
            return
        error=await apply_guard(hass,entries[0],expected=msg['expected'],
                               enabled=msg['enabled'],confirmed=msg['confirmed'])
        if error:
            connection.send_error(msg['id'],error,'Guard state could not be confirmed')
        else:
            connection.send_result(msg['id'],{'armed':msg['enabled']})


ARMED_TITLE='Säkringsvakten aktiverad'
OFF_TITLE='Säkringsvakten av'


def clean_history(rows):
    # Stored newest first. Keep the original timestamp of each transition.
    history=[]
    for row in reversed(rows):
        if (history and row['title'] in (ARMED_TITLE,OFF_TITLE)
                and history[-1]['title']==row['title']):
            continue
        history.append(row)
    return history[::-1][:50]


def store_key(entry):
    return DOMAIN+'.'+entry.entry_id


async def async_setup_entry(hass,entry,async_add_entities):
    async_add_entities([Monitor(entry)])


class Monitor(SensorEntity):
    _attr_should_poll=False
    _attr_has_entity_name=True
    _attr_translation_key='fuse_guard'
    _attr_device_class=SensorDeviceClass.ENUM
    _attr_options=['off','idle','monitoring','pending','error','stale','tibber_unavailable']

    @property
    def suggested_object_id(self):
        return 'smart_ev_balancer_fuse_guard'

    _attr_icon='mdi:shield-car'

    def __init__(self,entry):
        self.entry=entry
        self._attr_unique_id=entry.entry_id+'_status'
        self.guard=Guard()
        self.pending=None
        self.alerts=None
        self.running=False
        self.detail=''
        self.published=None

    async def async_added_to_hass(self):
        self.cfg=self.entry.data
        self.log_store=Store(self.hass,1,store_key(self.entry)+'.events')
        saved=await self.log_store.async_load() or []
        self.events=clean_history(saved)
        if saved!=self.events:
            self.log_store.async_delay_save(lambda:list(self.events),5)
        self.entry.runtime_data=self.events
        self.store=Store(self.hass,1,store_key(self.entry))
        self.failed=bool(await self.store.async_load())
        if not self.cfg['armed']:
            if self.failed:
                await self.store.async_remove()
                self.failed=False
            self.publish('off')
            return
        if self.failed:
            self.publish('error')
            return
        self.running=True
        if self.cfg['mobile']!='off':
            self.alerts=Alerts(self.hass,lambda:self.cfg['mobile'])
        self.async_on_remove(async_track_state_change_event(self.hass,
            [self.cfg[k] for k in KEYS],self.check))
        self.async_on_remove(async_track_time_interval(self.hass,self.check,timedelta(seconds=2)))
        self.check()

    def log(self,kind,title,reason):
        self.events.insert(0,dict(id=str(time.time_ns()),at=time.time(),
                                  kind=kind,title=title,reason=reason,armed=self.cfg['armed']))
        del self.events[50:]
        self.log_store.async_delay_save(lambda:list(self.events),5)

    async def async_will_remove_from_hass(self):
        self.running=False
        if self.alerts:
            await self.alerts.close()
        if self.pending:
            self.pending.cancel()
            await asyncio.gather(self.pending,return_exceptions=True)
            self.log('error','Kontrollen avbröts','Stoppet är inte bekräftat. Kontrollera bilen.')
        await self.log_store.async_save(list(self.events))

    @callback
    def check(self,*_):
        if not self.running or not self.entry.data.get('armed') or self.failed or self.pending:
            return
        now=time.time()
        p=packet(self.hass,self.cfg,now)
        if self.alerts:
            self.alerts.observe(p)
        status,peak=self.guard.evaluate(p,now)
        if status=='trip':
            self.detail=peak
            status='pending'
            self.pending=self.hass.async_create_task(self.trip())
            if self.alerts:
                self.alerts.start(peak)
        elif status=='charging':
            try:
                transport.match(self.hass,self.cfg)
                status='monitoring'
            except (ImportError,AttributeError,ValueError,RuntimeError,KeyError):
                status='tibber_unavailable'
        self.publish(status)

    @callback
    def publish(self,status):
        if self.published==(status,self.detail):
            return
        initial=self.published is None
        previous=self.events[0] if self.events else {}
        # Older events without an armed flag could only be logged while
        # armed, except for the explicit off event.
        same=initial and bool(previous) and previous.get(
            'armed',previous.get('title')!=OFF_TITLE)==self.cfg['armed']
        if initial and not same:
            self.log('info',ARMED_TITLE if self.cfg['armed'] else OFF_TITLE,
                     'Övervakning vid laddning.' if self.cfg['armed'] else 'Enbart mätning. Inga automatiska stopp.')
        unchanged=same and previous['title']=={
            'error':'Stopp inte bekräftat','stale':'Mätdata saknas',
            'tibber_unavailable':'Tibber otillgänglig','monitoring':'Övervakar laddning',
            'idle':'I beredskap'}.get(status)
        if status=='pending':
            self.triggered=time.monotonic()
            self.log('warn','Gränsen passerad',self.detail+' · Kontrollerar om Tibber kan stoppa laddningen.')
        elif unchanged:
            pass
        elif status=='error' and initial:
            self.log('error','Stopp inte bekräftat','Tidigare stoppförsök är oklart. Kontrollera bilen.')
        elif status=='stale':
            self.log('warn','Mätdata saknas','En eller flera rapporter saknas eller är för gamla.')
        elif status=='tibber_unavailable':
            self.log('warn','Tibber otillgänglig','Kontrollera anslutning och valt fordon.')
        elif status=='monitoring':
            self.log('info','Övervakar laddning','Vakten följer strömmen på varje fas.')
        elif status=='idle':
            self.log('info','I beredskap','Ingen aktiv laddning uppmätt.')
        self.published=(status,self.detail)
        self._attr_native_value=status
        self._attr_extra_state_attributes={'last_event':self.detail,
            'smart_ev_guard':True,'armed':self.cfg['armed']}
        self.async_write_ha_state()

    def valid(self):
        now=time.time()
        return self.running and self.entry.data.get('armed') and self.guard.evaluate(packet(self.hass,self.cfg,now),now)[0]=='trip'

    async def request(self):
        # HA Store can log a write failure without raising it. Verify the
        # marker before any cloud action, including after a disk-full error.
        marker={'unconfirmed':True,'attempt':time.time_ns()}
        await self.store.async_save(marker)
        if await self.store.async_load()!=marker:
            return 'error'
        if not await transport.stop(self.hass,self.cfg,self.valid):
            return 'cancel'
        after=time.time()
        self.log('warn','Stopp begärt via Tibber',self.detail+' · Väntar på laddboxens bekräftelse.')
        for _ in range(12):
            await asyncio.sleep(5)
            now=time.time()
            p=packet(self.hass,self.cfg,now)
            if all(after<p['times'].get(k,0)<=now and now-p['times'][k]<=35 for k in ('power','contactor')):
                if not p['values']['contactor'] and p['values']['power']<0.1:
                    status,_=await transport.read(self.hass,self.cfg)
                    if status=='not_charging':
                        return 'ok'
        return 'error'

    async def trip(self):
        try:
            outcome=await asyncio.wait_for(self.request(),80)
            if outcome!='error':
                await self.store.async_remove()
        except Exception:
            outcome='error'
        self.failed=outcome=='error'
        seconds=round(time.monotonic()-self.triggered)
        if outcome=='ok':
            self.log('ok','Stopp bekräftat',f'{self.detail} · Efter {seconds} s var kontaktorn öppen och effekten under 0,1 kW.')
        elif outcome=='cancel':
            self.log('info','Stopp avbrutet',self.detail+' · Villkoren ändrades före sändning.')
        else:
            self.log('error','Stopp inte bekräftat',self.detail+' · Kontrollera bilen och Tibber. Nya försök spärrade.')
        self.detail+=' · '+outcome
        if self.running and self.alerts:
            self.alerts.finish(outcome)
        self.pending=None
        self.guard.windows.clear()
        if self.failed and self.running:
            self.publish('error')
        else:
            self.check()
