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
    assert connection.send_result.call_args.args[1]['entities']['grid_in']=='sensor.grid_in'
    assert 'solar' not in connection.send_result.call_args.args[1]['entities']
    assert 'grid_in' not in sensor.packet(hass,cfg,time.time())['values']
    card={'id':3,'type':'smart_ev_balancer/card','entities':{'l1':'sensor.l3','power':'sensor.grid_in'}}
    sensor.card_data._ws_schema(card)
    sensor.card_data(api,connection,card)
    result=connection.send_result.call_args.args[1]
    assert result['values']['power']==7.2 and result['entities']['l1']=='sensor.l3'
    assert result['values']['grid_in']==7.2 and result['entities']['grid_in']=='sensor.grid_in'
    assert 'events' not in result and 'connected' not in result['entities']
    limited=SimpleNamespace(user=SimpleNamespace(is_admin=False,permissions=SimpleNamespace(
        check_entity=lambda entity,action:entity=='sensor.l3')),send_result=Mock())
    sensor.card_data(api,limited,card)
    result=limited.send_result.call_args.args[1]
    assert set(result['values'])==set(result['times'])==set(result['entities'])=={'l1','l3'}
    cfg['grid_out']='sensor.grid_out'
    for value,unit,expected in ((-2400,'W',2.4),(2.4,'kW',2.4),(0,'W',0),('unavailable','W',None)):
        state('grid_out',value,unit)
        sensor.card_data(api,connection,card)
        assert connection.send_result.call_args.args[1]['values'].get('grid_out')==expected
        if isinstance(value,(int,float)) and value<0:
            assert 'grid_out' not in sensor.packet(hass,cfg,time.time(),sensor.EXTRA)['values']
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
        assert m.events[0]['kind']=='error'
        assert '18,40' in m.events[0]['reason']
        last=m.events[0]['id']
        sensor.measurements(api,connection,{'id':1,'since':last})
        assert 'events' not in connection.send_result.call_args.args[1]
        await m.async_will_remove_from_hass()
        n=await create()
        assert n.native_value=='error'
        assert n.events[0]['id']==last
        for i in range(60):
            n.log('info',str(i),'test')
        assert len(n.events)==50 and n.events[-1]['title']=='10'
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
        original=off.events[0].copy()
        for i in range(2):
            off.log('info','Säkringsvakten av','Enbart mätning. Inga automatiska stopp.')
        await off.async_will_remove_from_hass()
        for i in range(3):
            off=await create()
            assert off.events[0]==original and off.events[1]['title']!='Säkringsvakten av'
            await off.async_will_remove_from_hass()
        state('l2',10,'A')
        cfg['armed']=True
        active=await create()
        saved=list(active.events)
        await active.async_will_remove_from_hass()
        active=await create()
        assert active.events==saved
        await active.async_will_remove_from_hass()
        cfg['armed']=False
        off=await create()
        assert [e['title'] for e in off.events[:4]]==['Säkringsvakten av','Övervakar laddning','Säkringsvakten aktiverad','Säkringsvakten av']
        await off.async_will_remove_from_hass()
        print('Verified duplicate cleanup, 3 disabled reloads, armed reload and off-on-off')
        print('HA smoke passed: 6.1 kW, L2, one attempt, lock restored, disable')
    # Exercise the complete monitor and adapter with a fake cloud client.
    cfg.update(armed=True,vehicle='car',home='lab')
    dev=SimpleNamespace(id='car',home_id='lab')
    action='grpc.vehicle.stopCharging:test'
    def response(status):
        return {'me':{'vehicle':{'chargingStatus':status,'actionButtons':[
            {'action':'grpc.vehicle.startCharging','enabled':True},
            {'action':action,'enabled':True}]}}}
    async def cloud(query,*args,**kwargs):
        if query=='fake mutation':
            async def report():
                await asyncio.sleep(0.05)
                state('contactor','off')
                state('power',0,'W')
            hass.async_create_task(report())
            return {}
        return response('charging' if not args and hass.states.get(cfg['contactor']).state=='on' else 'not_charging')
    client=SimpleNamespace(gql=AsyncMock(side_effect=cloud))
    with patch.dict('sys.modules',{'custom_components.tibber_app.queries':
            SimpleNamespace(SET_VEHICLE_SETTINGS='fake mutation')}),patch.object(
            sensor.transport,'device',return_value=(client,dev)):
        m=await create()
        with patch.object(m.store,'async_save',new=AsyncMock()):
            assert await m.request()=='error'
            client.gql.assert_not_awaited()
        dev.home_id='other'
        try:
            await sensor.transport.stop(hass,cfg,lambda:True)
        except ValueError:
            pass
        else:
            raise AssertionError('wrong home accepted')
        client.gql.assert_not_awaited()
        dev.home_id='lab'
        state('l2',17,'A')
        m.check()
        task=m.pending
        for _ in range(20):
            m.check()
        await task
        assert m.native_value=='idle'
        assert [e['title'] for e in m.events[:4]]==[
            'I beredskap','Stopp bekräftat','Stopp begärt via Tibber','Gränsen passerad']
        calls=client.gql.await_args_list
        assert len(calls)==3 and all(c.kwargs=={'retries':1} for c in calls)
        assert calls[1].args==('fake mutation',dict(vehicleId='car',homeId='lab',
            settings=[dict(key='action',value=action)]))
        assert not await m.store.async_load()
        client.gql.side_effect=[response('charging')]
        assert not await sensor.transport.stop(hass,cfg,lambda:False)
        assert client.gql.await_count==4
        await m.async_will_remove_from_hass()
        print('Verified write failure, wrong home, one stop, fresh confirmation and cancelled action')
    await hass.async_stop(force=True)


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(run(folder))
