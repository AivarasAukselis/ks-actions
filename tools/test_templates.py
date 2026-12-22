#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Aivaras Aukselis
"""Render the plugin's Home Assistant templates with Jinja2 against a small stand-in for Home Assistant.

The stand-in implements the template functions the templates use (states, expand, device_id, device_entities,
device_attr, area_name, state_attr, state_translated, as_timestamp and the search, match and is_state_attr tests)
the way Home Assistant documents them. It checks what discovery finds and what the live template reports, and
writes the live rows to tests/fixtures/live.json for the Java tests.

Needs jinja2: pip install jinja2
"""
import datetime as dt
import json
import re
import sys
import unittest
from pathlib import Path

from jinja2.sandbox import ImmutableSandboxedEnvironment

ROOT = Path(__file__).resolve().parents[1]
TZ = dt.timezone(dt.timedelta(hours=1))
NOW = dt.datetime(2026, 12, 9, 19, 30, tzinfo=TZ)
_MISSING = object()


class State:
    def __init__(self, entity_id, state, attributes=None, changed=None, updated=None):
        self.entity_id = entity_id
        self.domain = entity_id.split('.')[0]
        self.state = state
        self.attributes = dict(attributes or {})
        self.last_changed = changed or NOW - dt.timedelta(minutes=30)
        self.last_updated = updated or self.last_changed

    @property
    def name(self):
        return self.attributes.get('friendly_name') or self.entity_id.split('.')[1].replace('_', ' ')


class FakeHass:
    def __init__(self):
        self.states = {}
        self.devices = {}  # id -> {name, name_by_user, manufacturer, model, entities: []}
        self.areas = {}  # entity_id -> area name
        self.translations = {}

    def add(self, entity_id, state, attributes=None, device=None, area=None, **times):
        self.states[entity_id] = State(entity_id, state, attributes, **times)
        if device:
            self.devices[device]['entities'].append(entity_id)
        if area:
            self.areas[entity_id] = area

    def device(self, dev, name, manufacturer=None, model=None, name_by_user=None):
        self.devices[dev] = {'name': name, 'name_by_user': name_by_user, 'manufacturer': manufacturer,
                             'model': model, 'entities': []}

    def env(self):
        hass = self

        class Domain:
            def __init__(self, domain):
                self.domain = domain

            def __iter__(self):
                return iter(sorted((s for s in hass.states.values() if s.domain == self.domain),
                                   key=lambda s: s.entity_id))

        class States:
            def __call__(self, entity_id):
                s = hass.states.get(entity_id)
                return s.state if s else 'unknown'

            def __getattr__(self, domain):
                # Jinja's sandbox asks objects for unsafe_callable and alters_data: those are no domains.
                if domain.startswith('_') or domain in ('unsafe_callable', 'alters_data'):
                    raise AttributeError(domain)
                return Domain(domain)

        def expand(*args):
            out = []
            for a in args:
                for i in ([a] if isinstance(a, str) else a):
                    if i in hass.states:
                        out.append(hass.states[i])
            return sorted(out, key=lambda s: s.entity_id)

        def device_id(entity_id):
            for dev, d in hass.devices.items():
                if entity_id in d['entities']:
                    return dev
            return None

        def device_attr(dev, attr):
            return hass.devices.get(dev, {}).get(attr)

        def as_timestamp(value, default=_MISSING):
            try:
                if isinstance(value, dt.datetime):
                    return value.timestamp()
                return dt.datetime.fromisoformat(str(value)).timestamp()
            except (TypeError, ValueError):
                if default is _MISSING:
                    raise
                return default

        def state_attr(entity_id, name):
            s = hass.states.get(entity_id)
            return s.attributes.get(name) if s else None

        def state_translated(entity_id):
            s = hass.states.get(entity_id)
            if s is None:
                return 'unknown'
            return hass.translations.get((entity_id, s.state), s.state)

        def is_state_attr(entity_id, name, value):
            s = hass.states.get(entity_id)
            return bool(s) and s.attributes.get(name) == value

        env = ImmutableSandboxedEnvironment(extensions=['jinja2.ext.loopcontrols'])
        env.globals.update(
            states=States(), expand=expand, device_id=device_id, device_attr=device_attr,
            device_entities=lambda dev: list(hass.devices.get(dev, {}).get('entities', [])),
            area_name=lambda entity_id: hass.areas.get(entity_id), as_timestamp=as_timestamp,
            state_attr=state_attr, state_translated=state_translated, none=None)
        env.filters['regex_replace'] = lambda value, find='', replace='': re.sub(find, replace, value)
        env.filters['tojson'] = lambda value: json.dumps(value, default=str)
        env.tests['search'] = lambda value, pattern: bool(re.search(pattern, str(value)))
        env.tests['match'] = lambda value, pattern: bool(re.match(pattern, str(value)))
        env.tests['is_state_attr'] = is_state_attr
        return env

    def render(self, name, **variables):
        text = (ROOT / 'assets/templates' / name).read_text()
        return json.loads(self.env().from_string(text).render(**variables))


def house():
    h = FakeHass()
    # A Home Connect dishwasher from a custom integration: capitalized states, no device, time left in hours.
    h.add('sensor.dishwasher_operation_state', 'Run', {'friendly_name': 'Dishwasher Operation State'},
          area='Kitchen', changed=NOW - dt.timedelta(minutes=48))
    h.add('sensor.dishwasher_remaining_program_time', '1.25', {'unit_of_measurement': 'h'},
          updated=NOW - dt.timedelta(minutes=1))
    h.add('sensor.dishwasher_program_progress', '47', {'unit_of_measurement': '%'})
    h.add('sensor.dishwasher_program_phase', 'Drying')
    h.add('sensor.dishwasher_active_program', 'Eco 50°C')
    # Core Home Connect washer: enum state, a device, a finish timestamp and a select for the program.
    h.device('dev_washer', 'Washing machine', 'Bosch', 'WAX32M42')
    h.add('sensor.washer_operation_state', 'finished',
          {'device_class': 'enum', 'options': ['inactive', 'ready', 'delayedstart', 'run', 'pause',
                                               'actionrequired', 'finished', 'error', 'aborting']},
          device='dev_washer', area='Utility room', changed=NOW - dt.timedelta(minutes=12))
    h.add('sensor.washer_program_progress', '100', {'unit_of_measurement': '%'}, device='dev_washer')
    h.add('sensor.washer_program_finish_time', (NOW - dt.timedelta(minutes=12)).isoformat(),
          {'device_class': 'timestamp'}, device='dev_washer')
    h.add('select.washer_active_program', 'laundry_care_washer_program_cotton', device='dev_washer')
    h.translations[('select.washer_active_program', 'laundry_care_washer_program_cotton')] = 'Cotton'
    # Miele dryer: enum status named after the appliance, remaining minutes.
    h.device('dev_dryer', 'Tumble dryer', 'Miele', 'TWV780')
    h.add('sensor.tumble_dryer', 'in_use', {'device_class': 'enum', 'options': ['off', 'on', 'in_use', 'end']},
          device='dev_dryer')
    h.add('sensor.tumble_dryer_remaining_time', '35', {'unit_of_measurement': 'min'}, device='dev_dryer')
    h.add('sensor.tumble_dryer_program_phase', 'drying', device='dev_dryer')
    h.translations[('sensor.tumble_dryer_program_phase', 'drying')] = 'Drying'
    # A Bosch hob: its own status sensor and one for each cooking zone, all on one device. In power level mode it
    # reports 100% progress and no time left. The zones come first in the device's entities.
    h.device('dev_hob', 'Bosch Hob', 'Bosch', 'PXV821DV5E')
    for zone, state in [(100, 'Ready'), (200, 'Ready'), (500, 'Running')]:
        h.add(f'sensor.bosch_hob_zone_{zone}_operation_state', state, device='dev_hob')
        h.add(f'sensor.bosch_hob_zone_{zone}_program_progress', '0', {'unit_of_measurement': '%'}, device='dev_hob')
        h.add(f'sensor.bosch_hob_zone_{zone}_remaining_program_time', '0', {'unit_of_measurement': 'h'},
              device='dev_hob')
    h.add('sensor.bosch_hob_operation_state', 'Running', device='dev_hob', area='Kitchen',
          changed=NOW - dt.timedelta(minutes=3))
    h.add('sensor.bosch_hob_program_progress', '100', {'unit_of_measurement': '%'}, device='dev_hob')
    h.add('sensor.bosch_hob_remaining_program_time', '0', {'unit_of_measurement': 'h'}, device='dev_hob',
          updated=NOW - dt.timedelta(minutes=3))
    h.add('sensor.bosch_hob_active_program', 'Power Level Mode', device='dev_hob')
    h.add('select.bosch_hob_selected_program', 'Power Level Mode', device='dev_hob')
    # Matches by name but is never live.
    h.add('sensor.heat_pump_operation_state', 'heating')
    # Timer, vacuum, running sensor.
    h.add('timer.pasta', 'active', {'friendly_name': 'Pasta', 'duration': '0:10:00',
                                    'finishes_at': (NOW + dt.timedelta(minutes=4)).isoformat()})
    h.add('timer.idle', 'idle', {'duration': '0:05:00'})
    h.add('vacuum.roborock', 'cleaning', {'friendly_name': 'Roborock', 'battery_level': 67})
    h.add('binary_sensor.compressor', 'on', {'device_class': 'running'})
    # Problems.
    h.device('dev_leak', 'Leak sensor', 'Aqara', 'SJCGQ11LM')
    h.add('binary_sensor.kitchen_leak', 'on', {'device_class': 'problem', 'friendly_name': 'Kitchen leak',
                                               'last_seen': '2026-12-09T18:00:00', 'linkquality': 120},
          device='dev_leak', area='Kitchen', changed=NOW - dt.timedelta(hours=2))
    # A device watchdog: what is wrong is a list of texts.
    h.device('dev_attic', 'Attic Door', 'Third Reality', 'Door sensor')
    h.add('binary_sensor.attic_door_needs_attention', 'on',
          {'device_class': 'problem', 'friendly_name': 'Attic Door Needs attention',
           'issues': ['Measurement stuck: voltage stuck at 3000 for 5 days, while the other values of this sensor '
                      'went on changing', 'Low signal']},
          device='dev_attic', area='Attic', changed=NOW - dt.timedelta(hours=6))
    h.add('binary_sensor.boiler_fault', 'off', {'device_class': 'problem'})
    h.add('binary_sensor.ignored_problem', 'on', {'device_class': 'problem'})
    # Battery Notes on a door sensor, next to the device's own battery-low sensor.
    h.device('dev_door', 'Front door', 'Aqara', 'MCCGQ11LM')
    h.add('binary_sensor.front_door_battery_plus_low', 'on',
          {'device_class': 'battery', 'friendly_name': 'Front door Battery+ low', 'battery_type': 'CR1632',
           'battery_quantity': 1, 'battery_type_and_quantity': 'CR1632', 'note': 'Twist the cover anticlockwise',
           'battery_last_replaced': '2026-03-14T10:00:00+00:00', 'device_id': 'dev_door'},
          device='dev_door', area='Hall', changed=NOW - dt.timedelta(days=1))
    h.add('binary_sensor.front_door_battery_low', 'on', {'device_class': 'battery'}, device='dev_door')
    h.add('sensor.front_door_battery_plus', '8', {'device_class': 'battery', 'unit_of_measurement': '%'},
          device='dev_door')
    h.add('sensor.front_door_battery_type', 'CR1632', {'battery_quantity': 1, 'note': 'Twist the cover anticlockwise'},
          device='dev_door')
    # A battery-low sensor without Battery Notes.
    h.device('dev_remote', 'Remote', 'IKEA', 'E1524')
    h.add('binary_sensor.remote_battery_low', 'on', {'device_class': 'battery', 'friendly_name': 'Remote battery low'},
          device='dev_remote', area='Living room')
    h.add('sensor.remote_battery', '5', {'device_class': 'battery', 'unit_of_measurement': '%'}, device='dev_remote')
    # A car charging, set up as an activity.
    h.add('sensor.car_charging_state', 'Charging', {'friendly_name': 'Car charging state'})
    h.add('sensor.car_battery', '63', {'unit_of_measurement': '%'})
    return h


OPTS = {'appliances': True, 'timers': True, 'vacuums': True, 'running': False, 'problems': True, 'batteries': True}
IGNORE = ['binary_sensor.ignored_problem']
MANUAL = [{'entity': 'sensor.car_charging_state', 'states': ['charging'], 'name': 'Car', 'icon': 'mdi:car-electric',
           'progress': 'sensor.car_battery', 'remaining': '', 'detail': ''}]


class TemplatesTest(unittest.TestCase):
    def setUp(self):
        self.h = house()
        self.d = self.h.render('discover.jinja', opts=OPTS, ignore=IGNORE)

    def test_discovery_finds_appliances_and_their_siblings(self):
        apps = {a[0]: a for g in self.d['app'] for a in g}
        self.assertEqual(apps['sensor.dishwasher_operation_state'], [
            'sensor.dishwasher_operation_state', 'sensor.dishwasher_program_progress',
            'sensor.dishwasher_remaining_program_time', None, 'sensor.dishwasher_program_phase',
            'sensor.dishwasher_active_program'])
        self.assertEqual(apps['sensor.washer_operation_state'][1:], [
            'sensor.washer_program_progress', None, 'sensor.washer_program_finish_time', None,
            'select.washer_active_program'])
        self.assertEqual(apps['sensor.tumble_dryer'][2], 'sensor.tumble_dryer_remaining_time')
        self.assertIn('sensor.heat_pump_operation_state', apps)
        self.assertNotIn('sensor.dishwasher_program_progress', apps)

    def test_one_appliance_per_device(self):
        hob = [g for g in self.d['app'] if g[0][0].startswith('sensor.bosch_hob')]
        self.assertEqual(len(hob), 1)
        self.assertEqual([a[0] for a in hob[0]], [
            'sensor.bosch_hob_operation_state', 'sensor.bosch_hob_zone_100_operation_state',
            'sensor.bosch_hob_zone_200_operation_state', 'sensor.bosch_hob_zone_500_operation_state'])
        # The hob's details are its own, a zone's are the zone's.
        self.assertEqual(hob[0][0][1:], ['sensor.bosch_hob_program_progress', 'sensor.bosch_hob_remaining_program_time',
                                         None, None, 'sensor.bosch_hob_active_program'])
        self.assertEqual(hob[0][3][1:3], ['sensor.bosch_hob_zone_500_program_progress',
                                          'sensor.bosch_hob_zone_500_remaining_program_time'])

    def test_one_row_per_device(self):
        rows = self.h.render('live.jinja', d=self.d, manual=[], lite=False)['rows']
        hob = [r for r in rows if r['t'] == 'app' and r['n'] == 'Bosch Hob']
        self.assertEqual(len(hob), 1)
        self.assertEqual((hob[0]['id'], hob[0]['s'], hob[0]['p'], hob[0]['pg']),
                         ('sensor.bosch_hob_operation_state', 'running', '100', 'Power Level Mode'))
        # With the hob itself not running, a running zone still shows it, once.
        self.h.states['sensor.bosch_hob_operation_state'].state = 'Ready'
        rows = self.h.render('live.jinja', d=self.d, manual=[], lite=False)['rows']
        hob = [r for r in rows if r['t'] == 'app' and r['n'] == 'Bosch Hob']
        self.assertEqual([r['id'] for r in hob], ['sensor.bosch_hob_zone_500_operation_state'])

    def test_discovery_lists_by_class_and_ignores(self):
        self.assertEqual(self.d['timer'], ['timer.idle', 'timer.pasta'])
        self.assertEqual(self.d['vac'], ['vacuum.roborock'])
        self.assertEqual(self.d['run'], [])
        self.assertEqual(self.d['prob'], ['binary_sensor.attic_door_needs_attention', 'binary_sensor.boiler_fault',
                                          'binary_sensor.kitchen_leak'])
        self.assertEqual(sorted(self.d['bat']), ['binary_sensor.front_door_battery_low',
                                                 'binary_sensor.front_door_battery_plus_low',
                                                 'binary_sensor.remote_battery_low'])

    def test_discovery_options(self):
        d = self.h.render('discover.jinja', opts={**OPTS, 'appliances': False, 'running': True, 'batteries': False},
                          ignore=[])
        self.assertEqual(d['app'], [])
        self.assertEqual(d['run'], ['binary_sensor.compressor'])
        self.assertEqual(d['bat'], [])
        self.assertIn('binary_sensor.ignored_problem', d['prob'])

    def test_live_rows(self):
        rows = self.h.render('live.jinja', d=self.d, manual=MANUAL, lite=False)['rows']
        by = {(r['t'], r['id']): r for r in rows}
        dish = by[('app', 'sensor.dishwasher_operation_state')]
        self.assertEqual((dish['s'], dish['n'], dish['p'], dish['r'], dish['ru'], dish['ph'], dish['pg'], dish['ar']),
                         ('run', 'Dishwasher Operation State', '47', '1.25', 'h', 'Drying', 'Eco 50°C', 'Kitchen'))
        # The newest update of all its entities: the time left, a minute ago.
        self.assertEqual(dish['up'], (NOW - dt.timedelta(minutes=1)).timestamp())
        washer = by[('app', 'sensor.washer_operation_state')]
        self.assertEqual((washer['s'], washer['n'], washer['pg'], washer['mf']),
                         ('finished', 'Washing machine', 'Cotton', 'Bosch'))
        self.assertEqual(by[('app', 'sensor.tumble_dryer')]['ph'], 'Drying')
        self.assertNotIn(('app', 'sensor.heat_pump_operation_state'), by)
        self.assertIn(('timer', 'timer.pasta'), by)
        self.assertNotIn(('timer', 'timer.idle'), by)
        self.assertEqual(by[('vac', 'vacuum.roborock')]['bl'], 67)
        car = by[('manual', 'sensor.car_charging_state')]
        self.assertEqual((car['n'], car['ic'], car['p']), ('Car', 'mdi:car-electric', '63'))
        leak = by[('prob', 'binary_sensor.kitchen_leak')]
        self.assertEqual((leak['dn'], leak['md'], leak['ar']), ('Leak sensor', 'SJCGQ11LM', 'Kitchen'))
        self.assertEqual(dict(leak['at']), {'last_seen': '2026-12-09T18:00:00', 'linkquality': '120'})
        self.assertNotIn(('prob', 'binary_sensor.boiler_fault'), by)
        issues = dict(by[('prob', 'binary_sensor.attic_door_needs_attention')]['at'])['issues']
        self.assertEqual(len(issues), 2)
        self.assertTrue(issues[0].endswith('went on changing'), 'a list keeps its whole texts')
        plus = by[('bat', 'binary_sensor.front_door_battery_plus_low')]
        self.assertEqual((plus['bt'], plus['lvl'], plus['note'], plus['bn']),
                         ('CR1632', '8', 'Twist the cover anticlockwise', True))
        raw = by[('bat', 'binary_sensor.front_door_battery_low')]
        self.assertEqual((raw['bt'], raw['bn']), ('CR1632', True))
        remote = by[('bat', 'binary_sensor.remote_battery_low')]
        self.assertEqual((remote['bt'], remote['lvl'], remote['bn']), (None, '5', False))

    def test_lite_leaves_out_attributes(self):
        rows = self.h.render('live.jinja', d=self.d, manual=[], lite=True)['rows']
        leak = [r for r in rows if r['id'] == 'binary_sensor.kitchen_leak'][0]
        self.assertEqual(leak['at'], [])

    def test_long_lists_are_cut(self):
        self.h.states['binary_sensor.kitchen_leak'].attributes['issues'] = [f'Issue {i}' for i in range(11)]
        rows = self.h.render('live.jinja', d=self.d, manual=[], lite=False)['rows']
        leak = [r for r in rows if r['id'] == 'binary_sensor.kitchen_leak'][0]
        self.assertEqual(dict(leak['at'])['issues'][-2:], ['Issue 7', '+3 more'])

    def test_size_stays_small(self):
        text = json.dumps(self.h.render('live.jinja', d=self.d, manual=MANUAL, lite=False))
        self.assertLess(len(text), 30_000)


def write_fixture():
    h = house()
    d = h.render('discover.jinja', opts=OPTS, ignore=IGNORE)
    live = h.render('live.jinja', d=d, manual=MANUAL, lite=False)
    out = {'now': int(NOW.timestamp() * 1000), 'discovery': d, 'live': live}
    path = ROOT / 'tests/fixtures/live.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    write_fixture()
    unittest.main(argv=[sys.argv[0]])
