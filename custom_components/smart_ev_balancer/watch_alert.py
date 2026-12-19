"""Optional HA Companion alerts, independent of charger transport."""
import asyncio
import logging
import re
import time
from collections import deque

_LOGGER=logging.getLogger(__name__)


def mobiles(hass):
    return sorted(k for k in hass.services.async_services().get('notify',{})
                  if re.fullmatch('mobile_app_[a-z0-9_]+',k))


def payload(event):
    stage=event['stage']
    title={'trip':'Säkringsvakt · hög belastning','ok':'Säkringsvakt · stopp bekräftat',
           'cancel':'Säkringsvakt · stopp avbrutet','error':'Säkringsvakt · kontrollera bilen'}[stage]
    text=event['message']
    data={'push':{'sound':{'name':'default','critical':1,'volume':1.0}}} if stage in ('trip','error') else {}
    return dict(title=title,message=text,data=data)


def fmt(v):
    return f'{v:.2f}'.rstrip('0').rstrip('.').replace('.',',')


class Alerts:
    def __init__(self,hass,target):
        self.hass,self.target=hass,target
        self.rows=deque(maxlen=32)
        self.tasks=set()

    def observe(self,p):
        if not self.rows or p['times']!=self.rows[-1]['times']:
            self.rows.append(p)

    async def close(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks,return_exceptions=True)

    def start(self,peak):
        self.start_time=time.time()
        self.recipient=self.target()
        self.peak=peak
        key=peak[:2].lower()
        history={}
        for p in self.rows:
            t=p['times'].get(key)
            if t and key in p['values'] and 0<=self.start_time-t<=60:
                history[t]=p['values'][key]
        line=' → '.join(fmt(v) for v in list(history.values())[-4:])
        v=self.rows[-1]['values']
        stamp=time.strftime('%H:%M:%S',time.localtime(self.start_time))
        self.prefix=f'{stamp} · {peak}'
        self.emit('trip',f'{self.prefix}. Laddning {fmt(v["power"])} kW. {key.upper()} senast: {line} A. Stopp begärs via Tibber. Kontrollera bilen.')

    def finish(self,stage):
        seconds=round(time.time()-self.start_time)
        result={'ok':f'Stopp bekräftat efter {seconds} s. Kontaktor öppen, effekt under 0,1 kW.',
                'cancel':'Ingen stopporder skickades. Kontrollera läget.',
                'error':'Stopp ej bekräftat. Kontrollera laddning och fasström nu.'}[stage]
        self.emit(stage,self.prefix+'. '+result)


    def emit(self,stage,message):
        recipient=self.recipient
        if not recipient or recipient=='off':
            return
        async def send():
            try:
                if recipient!=self.target() or recipient not in mobiles(self.hass):
                    _LOGGER.warning('Vald mobiltjänst saknas eller har ändrats')
                    return
                async with asyncio.timeout(15):
                    await self.hass.services.async_call('notify',recipient,
                        payload(dict(stage=stage,message=message)),blocking=True)
            except Exception:
                _LOGGER.warning('Kunde inte skicka avisering om säkringsvakten')
        task=self.hass.async_create_task(send())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
