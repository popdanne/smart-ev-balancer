"""Offline HA entity exercise. Run as python -m tests.ha_smoke from the repository."""
import asyncio
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch,AsyncMock,Mock
from homeassistant.core import HomeAssistant
from custom_components.smart_ev_balancer import sensor


async def run(folder):
    hass=HomeAssistant(folder)
    from custom_components.smart_ev_balancer.config_flow import Flow
    flow=Flow()
    flow.hass=hass
    assert flow.form(None,None)['type']=='form'
    cfg={k:('binary_sensor.' if k in ('connected','contactor') else 'sensor.')+k for k in sensor.KEYS}
    cfg.update(armed=True,mobile='off')
    formdata=dict(cfg,vehicle='off')
    assert flow.form(formdata,None)['errors']['base']=='tibber'
    assert flow.form(dict(formdata,armed=False),None)['type']=='create_entry'
    entry=SimpleNamespace(entry_id='offline',data=cfg)
    def state(k,v,unit=None):
        hass.states.async_set(cfg[k],str(v),{'unit_of_measurement':unit} if unit else {})
    for k in ('l1','l2','l3'):
        state(k,10,'A')
    state('power',6100,'W')
    state('connected','on')
    state('contactor','on')
    assert sensor.packet(hass,cfg,sensor.time.time())['values']['power']==6.1
    entry.state=SimpleNamespace(value='loaded')
    cfg['grid_in']='sensor.grid_in'
    state('grid_in',7200,'W')
    connection=SimpleNamespace(user=SimpleNamespace(is_admin=True),send_result=Mock())
    api=SimpleNamespace(config_entries=SimpleNamespace(async_entries=lambda _: [entry]),states=hass.states)
    sensor.measurements(api,connection,{'id':1})
    assert connection.send_result.call_args.args[1]['values']['grid_in']==7.2
    assert 'grid_in' not in sensor.packet(hass,cfg,time.time())['values']
    from homeassistant.exceptions import Unauthorized
    guard_msg={'id':2,'type':'smart_ev_balancer/set_guard',
               'expected':False,'enabled':True,'confirmed':True}
    sensor.set_guard._ws_schema(guard_msg)
    try:
        sensor.set_guard(hass,SimpleNamespace(user=SimpleNamespace(is_admin=False)),guard_msg)
    except Unauthorized:
        pass
    else:
        raise AssertionError('non-admin was allowed to control guard')
    updated=Mock(side_effect=lambda entry, data: setattr(entry,'data',data))
    reload=AsyncMock(return_value=True)
    guard_hass=SimpleNamespace(config_entries=SimpleNamespace(
        async_update_entry=updated,async_reload=reload))
    toggled=SimpleNamespace(entry_id='toggle-test',data=dict(cfg,armed=False,vehicle='7x',home='lab'))
    async def arm(expected=False,enabled=True,confirmed=True):
        return await sensor.apply_guard(guard_hass,toggled,expected=expected,
                                        enabled=enabled,confirmed=confirmed)
    assert await arm(confirmed=False)=='confirm_required'
    with patch.object(sensor.transport,'match',side_effect=ValueError):
        assert await arm()=='tibber_unavailable'
    updated.assert_not_called()
    with patch.object(sensor.transport,'match',return_value=None) as match:
        assert await arm() is None
        match.assert_called_once()
    assert toggled.data['armed'] is True and toggled.data['vehicle']=='7x'
    assert await arm()=='changed'
    with patch.object(sensor.transport,'match',side_effect=AssertionError):
        assert await arm(expected=True,enabled=False,confirmed=False) is None
    assert toggled.data['armed'] is False
    assert reload.await_count==2

    async def create():
        m=sensor.Monitor(entry)
        m.hass=hass
        m.async_write_ha_state=Mock()
        m.entity_id='sensor.offline'
        await m.async_added_to_hass()
        return m
    with patch.object(sensor.transport,'match',return_value=None),patch.object(
            sensor.transport,'stop',new=AsyncMock(side_effect=TimeoutError)) as stop:
        m=await create()
        assert m.native_value=='monitoring'
        assert 'measurements' not in m.extra_state_attributes
        m.async_write_ha_state.reset_mock()
        before=time.perf_counter()
        for _ in range(10000):
            m.check()
        elapsed=time.perf_counter()-before
        print(f'10000 active checks: {elapsed:.3f}s, writes={m.async_write_ha_state.call_count}')
        m.async_write_ha_state.assert_not_called()
        stop.assert_not_awaited()
        assert m.device_class.value=='enum'
        assert m.suggested_object_id=='smart_ev_balancer_fuse_guard'
        for lang in ('sv','en'):
            path=Path(sensor.__file__).parent/'translations'/(lang+'.json')
            states=json.loads(path.read_text())['entity']['sensor'][m.translation_key]['state']
            assert set(states)==set(m.options)
        state('contactor','off')
        state('power',0,'W')
        m.check()
        assert m.native_value=='idle'
        state('l1','unavailable','A')
        m.check()
        assert m.native_value=='stale'
        state('l1',10,'A')
        state('contactor','on')
        state('power',6100,'W')
        with patch.object(sensor.transport,'match',side_effect=ValueError):
            m.check()
            assert m.native_value=='tibber_unavailable'
        m.check()
        assert m.native_value=='monitoring'
        state('l2',18.4,'A')
        m.check()
        assert m.native_value=='pending'
        await asyncio.sleep(0)
        if m.pending:
            await m.pending
        assert m.native_value=='error',m.native_value
        await m.async_will_remove_from_hass()
        n=await create()
        assert n.native_value=='error'
        assert stop.await_count==1
        await n.async_will_remove_from_hass()
        cfg['armed']=False
        with patch.object(sensor,'async_track_time_interval') as timer,patch.object(sensor,'async_track_state_change_event') as listener:
            off=await create()
            timer.assert_not_called()
            listener.assert_not_called()
        off.check()
        assert off.native_value=='off'
        assert stop.await_count==1
        print('HA smoke passed: 6.1 kW, L2, one attempt, lock restored, disable')
    await hass.async_stop(force=True)


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(run(folder))
