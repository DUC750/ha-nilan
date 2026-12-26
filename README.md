# Nilan

Home Assistant integration for Nilan ventilation and heat pump units with a **CTS602**
controller (Modbus), domain `nilan`.

It is based on [veista/nilan](https://github.com/veista/nilan) by **Taneli Veistinen**
(Apache License 2.0, see [NOTICE](NOTICE)): the register map, the device selection and the
decoding of every value are his work. This repository replaces the transport and the polling
underneath.

## What changed compared to veista/nilan

| Area | Change |
| --- | --- |
| Transport | Home Assistant's shared Modbus connection (`homeassistant.components.modbus.connection`, library `modbus-connection`) for Modbus TCP and for serial ports, including serial ports Home Assistant hands out as URLs (for example an ESPHome serial proxy such as the Home Assistant Connect AUX-2). No own Modbus client, no own reconnect logic. |
| Polling | One `DataUpdateCoordinator` every 30 s. It reads the registers in blocks (holding and input separately) instead of one request per entity. Entities are unavailable while the device does not answer (`last_update_success`). |
| Block plan | Learned from the decoding itself: the first round reads each register once, later rounds read them in blocks. A block the controller refuses is read register by register from then on. |
| Writes | Register by register, as before, followed by a refresh. |
| Device type 11 (VP 18comp) | Entity mapping, pressure switch inputs P_HI / P_LO and `hw_version` as string, carried over from the fork DUC750/nilan. |

Unchanged on purpose: domain `nilan`, config entry format (version 3) and every entity
`unique_id`. An existing entry of veista/nilan or DUC750/nilan keeps its entities, entity IDs,
history and statistics when this integration replaces the old files.

## Requirements

- Home Assistant **2026.11.0** or newer (shared Modbus connection).
- A Modbus link to the CTS602: a Modbus TCP gateway, a USB–RS485 adapter, or a serial port
  selected in Home Assistant. Serial line: 19200 baud, 8E1. Default unit ID 30.

## Installation

### HACS

Add this repository as a custom repository (type *Integration*), install *Nilan*, restart
Home Assistant, then add *Nilan* under *Settings → Devices & services*.

### Replacing veista/nilan or DUC750/nilan

Both install into `custom_components/nilan`. Removing one HACS repository deletes that
directory even when another repository installed it, so:

1. Copy `custom_components/nilan` aside.
2. Install this repository in HACS, then remove the old one, then check that
   `custom_components/nilan` still holds this integration (reinstall if not).
3. Restart Home Assistant. Do **not** add a second entry; the existing one is used.

### Switching the transport of an entry

*Nilan → ⋮ → Reconfigure* → Modbus TCP or serial port. The entry and all entities stay.

## Supported devices

CTS602 device types as listed in `device_map.py` (Comfort, VP 18 series, Compact, COMBI,
VENTEC, CompactP AIR/GEO and others). Tested on a VP 18comp (software 3.6.64, ModBus version 23).

## Alarms

| Entity | Content |
| --- | --- |
| *Active Alarm* | Text of the first active alarm, for example "E19 Change Air Filter". The raw state is the code (`0` = no alarm), the attribute `codes` lists all active alarms (the controller reports up to three). In templates, `state_translated()` returns the text. |
| *Alarms Active* | Number of active alarms. |
| *Reset Alarm* | Offers the active codes, and "All Alarms" when there is more than one. Selecting one writes the reset to the unit. |

The AIR/GEO heat pump has its own alarm count and reset; its alarms are not part of
*Active Alarm*.

## Temperature sensors

Which sensors exist depends on the model. Two of them are easy to misread:

- **T6** sits at the evaporator and measures the air leaving the house. While the compressor runs
  it is far colder than the air extracted from the rooms (T10). That is not a fault.
- **T5** sits at the condenser of the supply air. On units with a hot water tank it does not show
  the temperature at which the tank is heated.

*External Heating Offset* (register 1800, -5 to 5 °C, factory setting -1) decides at which distance
from the room setpoint an external heating system is released. Up to 2.0.2 it was named "Room
Temperature Neutral Zone" and accepted only 0 to 10. Its `unique_id` still carries the old name,
so existing entity IDs stay.

## Blueprints

| Blueprint | What it does | |
| --- | --- | --- |
| Report and reset alarms | Sends the alarm text to the Home Assistant app, with a button that resets the alarm | [Import](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDUC750%2Fha-nilan%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnilan%2Falarm_notification.yaml) |
| After-heater only with supply air | Switches an external after-heater off when the supply air fan stops. Does not replace the heater's own overheating protection | [Import](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2FDUC750%2Fha-nilan%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fnilan%2Fafter_heater_interlock.yaml) |

## Development

```bash
python -m pip install -r requirements_test.txt
python -m pytest            # all tests (needs Home Assistant, Linux)
python -m pytest tests/unit # cache and decoding only (no Home Assistant needed)
```

## License

Apache License 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE).
