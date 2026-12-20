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
from homeassistant.components import websocket_api
from homeassistant.helpers.event import async_track_state_change_event,async_track_time_interval
from homeassistant.helpers.storage import Store
from . import DOMAIN,transport
from .guard import Guard
from .watch_alert import Alerts

KEYS=('l1','l2','l3','power','connected','contactor')
EXTRA=('ev1','ev2','ev3','solar','grid_in','grid_out')


def packet(hass,config,now,keys=KEYS):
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
            if not math.isfinite(v) or v<0:
                continue
            if unit=='W':
                v/=1000
        values[k]=v
        times[k]=state.last_reported.timestamp()
    return dict(sample=now,values=values,times=times)


@websocket_api.websocket_command({'type':DOMAIN+'/measurements'})
@websocket_api.require_admin
@callback
def measurements(hass,connection,msg):
    entries=hass.config_entries.async_entries(DOMAIN)
    if len(entries)!=1 or entries[0].state.value!='loaded':
        connection.send_error(msg['id'],'not_loaded','Integration unloaded')
        return
    connection.send_result(msg['id'],packet(hass,entries[0].data,time.time(),KEYS+EXTRA))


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

    async def async_will_remove_from_hass(self):
        self.running=False
        if self.alerts:
            await self.alerts.close()
        if self.pending:
            self.pending.cancel()
            await asyncio.gather(self.pending,return_exceptions=True)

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
        self.published=(status,self.detail)
        self._attr_native_value=status
        self._attr_extra_state_attributes={'last_event':self.detail,
            'smart_ev_guard':True,'armed':self.cfg['armed']}
        self.async_write_ha_state()

    def valid(self):
        now=time.time()
        return self.running and self.entry.data.get('armed') and self.guard.evaluate(packet(self.hass,self.cfg,now),now)[0]=='trip'

    async def request(self):
        await self.store.async_save({'unconfirmed':True})
        if not await transport.stop(self.hass,self.cfg,self.valid):
            return 'cancel'
        after=time.time()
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
        self.detail+=' · '+outcome
        if self.running and self.alerts:
            self.alerts.finish(outcome)
        self.pending=None
        self.guard.windows.clear()
        if self.failed and self.running:
            self.publish('error')
        else:
            self.check()
