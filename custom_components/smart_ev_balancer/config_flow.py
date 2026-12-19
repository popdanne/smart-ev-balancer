"""Select actual local entities and bind one specific Tibber vehicle."""
try:
    import probatio as vol
except ImportError:
    import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.selector import EntitySelector, EntitySelectorConfig
from . import DOMAIN,transport
from .watch_alert import mobiles

KEYS=('l1','l2','l3','power','connected','contactor')


EXTRA=('ev1','ev2','ev3','solar','grid_in','grid_out')


class Flow(config_entries.ConfigFlow,domain=DOMAIN):
    VERSION=1

    async def async_step_user(self,user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason='single_instance_allowed')
        return self.form(user_input,None)

    async def async_step_reconfigure(self,user_input=None):
        return self.form(user_input,self._get_reconfigure_entry())

    def form(self,data,entry):
        try:
            _,dev=transport.device(self.hass)
        except (ImportError,AttributeError,ValueError,RuntimeError,KeyError):
            dev=None
        vehicles={'off':'Endast mätning / Monitor only'}
        if dev:
            vehicles[dev.id]=dev.name
        choices={'off':'Av / Off',**{k:'notify.'+k for k in mobiles(self.hass)}}
        fields={vol.Required(k):EntitySelector(EntitySelectorConfig(
            domain='binary_sensor' if k in ('connected','contactor') else 'sensor')) for k in KEYS}
        for key in EXTRA:
            fields[vol.Optional(key)]=EntitySelector(EntitySelectorConfig(domain='sensor'))
        fields[vol.Required('vehicle',default='off')]=vol.In(vehicles)
        fields[vol.Required('mobile',default='off')]=vol.In(choices)
        fields[vol.Required('armed',default=False)]=bool
        errors={}
        if data is not None:
            ids=[data[k] for k in KEYS+EXTRA if data.get(k)]
            if len(set(ids))!=len(ids):
                errors['base']='duplicate'
            elif data['armed'] and (not dev or data['vehicle']!=dev.id):
                errors['base']='tibber'
            elif data['vehicle'] not in vehicles or data['mobile'] not in choices:
                errors['base']='changed'
            else:
                saved=dict(data,home=dev.home_id if dev and data['vehicle']==dev.id else '')
                if entry:
                    return self.async_update_reload_and_abort(entry,data=saved)
                return self.async_create_entry(title='Smart EV Balancer',data=saved)
        values=data or (dict(entry.data,armed=False) if entry else {})
        if values.get('vehicle') not in vehicles:
            values=dict(values,vehicle='off')
        if values.get('mobile') not in choices:
            values=dict(values,mobile='off')
        return self.async_show_form(step_id='reconfigure' if entry else 'user',errors=errors,
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields),values))
