"""Isolated adapter for Better Tibber 0.5.0. Stop only."""
import json


def device(hass):
    from custom_components.tibber_app.const import GIZMO_ELECTRIC_VEHICLE
    entry,=hass.config_entries.async_entries('tibber_app')
    co=entry.runtime_data.coordinator
    dev,=co.devices_of_type(GIZMO_ELECTRIC_VEHICLE)
    return co.client,dev


def match(hass,config):
    client,dev=device(hass)
    if dev.id!=config['vehicle'] or dev.home_id!=config['home']:
        raise ValueError('Vehicle or home changed')
    return client,dev


async def read(hass,config):
    client,dev=match(hass,config)
    q='{me{vehicle(id:'+json.dumps(dev.id)+'){chargingStatus actionButtons{enabled action}}}}'
    node=(await client.gql(q,retries=1))['me']['vehicle']
    action=next((b['action'] for b in node.get('actionButtons') or []
                 if b.get('enabled') is True and (b.get('action') or '').split(':')[0]=='grpc.vehicle.stopCharging'),None)
    return node['chargingStatus'],action


async def stop(hass,config,valid):
    from custom_components.tibber_app.queries import SET_VEHICLE_SETTINGS
    status,action=await read(hass,config)
    if not valid():
        return False
    if not action or status!='charging':
        raise ValueError('Stop unavailable')
    client,dev=match(hass,config)
    await client.gql(SET_VEHICLE_SETTINGS,dict(vehicleId=dev.id,homeId=dev.home_id,
                     settings=[dict(key='action',value=action)]),retries=1)
    return True
