"""Smart EV Balancer. Nothing runs without a configured entry."""
import asyncio

DOMAIN = 'smart_ev_balancer'
CARD='/smart_ev_balancer_live/card.js'
MODULE=CARD+'?v=0.3.4-compact1'


async def async_setup_entry(hass, entry):
    from pathlib import Path
    from homeassistant.components import frontend, panel_custom, websocket_api
    from homeassistant.components.http import StaticPathConfig
    url='/smart_ev_balancer_live/panel.js'
    if DOMAIN not in hass.data:
        await hass.http.async_register_static_paths([
            StaticPathConfig(url,str(Path(__file__).with_name('panel.js')),False),
            StaticPathConfig(CARD,str(Path(__file__).with_name('card.js')),False)])
        from .sensor import measurements, set_guard, card_data
        websocket_api.async_register_command(hass,card_data)
        websocket_api.async_register_command(hass,measurements)
        websocket_api.async_register_command(hass,set_guard)
        hass.data[DOMAIN]=asyncio.Lock()
    await hass.config_entries.async_forward_entry_setups(entry,['sensor'])
    try:
        await panel_custom.async_register_panel(hass,frontend_url_path='smart-ev-balancer',
            webcomponent_name='smart-ev-live',sidebar_title='Lastbalansering',
            sidebar_icon='mdi:shield-car',module_url=url+'?v=0.3.4',require_admin=True)
        frontend.add_extra_js_url(hass,MODULE)
    except Exception:
        await hass.config_entries.async_unload_platforms(entry,['sensor'])
        raise
    return True


async def async_unload_entry(hass,entry):
    from homeassistant.components import frontend
    if not await hass.config_entries.async_unload_platforms(entry,['sensor']):
        return False
    frontend.remove_extra_js_url(hass,MODULE)
    frontend.async_remove_panel(hass,'smart-ev-balancer')
    return True


async def async_remove_entry(hass,entry):
    from homeassistant.helpers.storage import Store
    from .sensor import store_key
    await Store(hass,1,store_key(entry)).async_remove()
    await Store(hass,1,store_key(entry)+'.events').async_remove()
