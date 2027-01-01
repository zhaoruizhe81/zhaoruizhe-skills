"""Independent option and inheritance checks against small, isolated catalogs."""
import unittest
from pathlib import Path

from scripts.apps import catalog
from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import read_requests
from scripts.core import request
from scripts.core.plan import make_plans
from scripts.core.validation import Validation
from scripts.plugins.discovery import GUI_ROOT, Plugin, Snapshot, read_plugin
from scripts.plugins.lifecycle import PluginRegistry


def registry(*plugins):
    return PluginRegistry(snapshot=Snapshot(plugins, plugins, frozenset(), ()))


def builtin(name):
    return read_plugin(GUI_ROOT / name, builtin=True)


def addon(name, *fields):
    group = dict(name='LocalOptions', fields=list(fields))
    views = [dict(view='main', options=[f['name'] for f in fields]), dict(view='other')]
    data = dict(name=name, default='main', views=views, option_groups=[group], aliases=[name + '-alias'])
    return Plugin(name, Path(name), data)


class ViewScope(unittest.TestCase):
    def test_unclaimed_fields_are_rejected_without_their_providers(self):
        with registry(builtin('jianying')).use():
            parser = make_parser()
            for key, value in [('record', 2), ('icon_color', 'blue'), ('show_ports', True), ('rows', 3),
                               ('breakpoints', '1'), ('database', 'demo'), ('tabs', 'other')]:
                with self.subTest(key=key):
                    self.assertFalse(any(key in spec.options for spec in catalog.ALL_SPECS))
                    flag = '--' + key.replace('_', '-')
                    args = ['--app', 'jy', flag, *([] if value is True else [str(value)]), '-o', 'unused.png']
                    with self.assertRaisesRegex(ValueError, flag):
                        next(make_plans(next(read_requests(args, parser))))
                    data = dict(version=2, defaults=dict(app='jy'), items=[{key: value}])
                    with self.assertRaisesRegex(ValueError, rf'item 1: item\.{key}'):
                        next(batch_items(Path('batch.json'), parser, data=data))
            self.assertEqual(Validation(dict(preset='jy', width=1280, project='Ocean')).resolve()[1].app, 'jianying')

    def test_explicit_flag_is_view_scoped_even_when_false(self):
        data = dict(version=2, items=[dict(app='jy', show_ports=False)])
        with self.assertRaisesRegex(ValueError, 'item.show_ports'):
            next(batch_items(Path('batch.json'), make_parser(), data=data))
        req = request.Request.from_values(dict(preset='jy', output=Path('unused.png'), show_ports=False))
        with self.assertRaisesRegex(ValueError, '--show-ports'):
            next(make_plans(req))

    def test_metadata_and_private_values_follow_the_selected_owner(self):
        a = addon('alpha', dict(name='selection', type='int', tab_names='labels'), dict(name='labels'))
        b = addon('beta', dict(name='selection', choices=['one', 'two']))
        with registry(a, b).use():
            parser = make_parser()
            defaults = dict(app='alpha-alias', labels='X,Y', selection=2, dpi=144)
            items = [dict(app='beta'), dict(app='beta-alias', selection='two'), {}, dict(view='other')]
            data = dict(version=2, defaults=defaults, items=items)
            switched, explicit, same, other = batch_items(Path('jobs.json'), parser, data=data)
            self.assertEqual(switched[1], dict(preset='beta', dpi=144))
            self.assertEqual(explicit[1]['selection'], 'two')
            self.assertEqual(explicit[2]['selection'], 'item')
            self.assertEqual(same[1]['selection'], 2)
            self.assertNotIn('selection', other[1])
            for row, error in [(dict(selection=3), 'exceeds'), (dict(view='other', selection=1), 'not supported')]:
                with self.subTest(row=row), self.assertRaisesRegex(ValueError, error):
                    next(batch_items(Path('jobs.json'), parser, data={**data, 'items': [row]}))

    def test_protected_input_cannot_turn_into_an_unrelated_setting(self):
        a = addon('alpha', dict(name='source_file', type='path', clear_explicitly='requires alpha'))
        b = addon('beta', dict(name='source_file', type='int'))
        with registry(a, b).use():
            parser = make_parser()
            data = dict(version=2, defaults=dict(app='alpha', source_file='x.txt'), items=[dict(app='beta')])
            with self.assertRaisesRegex(ValueError, 'defaults.source_file.*source_file:null'):
                next(batch_items(Path('jobs.json'), parser, data=data))
            data['items'] = [dict(app='beta', source_file=None), dict(app='beta', source_file=5)]
            cleared, replaced = batch_items(Path('jobs.json'), parser, data=data)
            self.assertNotIn('source_file', cleared[1])
            self.assertEqual(replaced[1]['source_file'], 5)

    def test_switch_checks_protected_inputs_before_applying_target_groups(self):
        a = addon('alpha', dict(name='slot', type='path', clear_explicitly='requires alpha'))
        b = addon('beta', dict(name='slot', exclusive='source'))
        with registry(a, b).use():
            parser = make_parser()
            defaults = dict(app='alpha', slot='source.txt')
            data = dict(version=2, defaults=defaults, items=[dict(app='beta-alias', text='new')])
            with self.assertRaisesRegex(ValueError, r'defaults\.slot.*slot:null'):
                next(batch_items(Path('jobs.json'), parser, data=data))
            data['items'] = [dict(app='beta', slot=None, text='new'), dict(text='same owner')]
            cleared, same = batch_items(Path('jobs.json'), parser, data=data)
            self.assertEqual(cleared[1], dict(preset='beta', text='new'))
            self.assertEqual(same[1]['slot'], Path('source.txt'))

    def test_target_hook_sees_only_compatible_defaults(self):
        a = addon('alpha', dict(name='selection', type='int'))
        b = addon('beta', dict(name='selection'))
        with registry(a, b).use():
            seen = []

            def record(inherited, defaults, item):
                seen.append((inherited.copy(), defaults.copy()))

            catalog.REGISTRY.inheritance['beta'] = record
            data = dict(version=2, defaults=dict(app='alpha', selection=3, dpi=140),
                        items=[dict(app='beta'), dict(app='beta', selection='new'), {}])
            _, _, same = batch_items(Path('jobs.json'), make_parser(), data=data)
            self.assertEqual(len(seen), 2)
            for inherited, defaults in seen:
                self.assertNotIn('selection', inherited)
                self.assertNotIn('selection', defaults)
                self.assertEqual(defaults['dpi'], 140)
            self.assertEqual(same[1]['selection'], 3)

    def test_catalog_inference_and_diagnostics_are_generation_local(self):
        with registry(builtin('keil'), builtin('navicat')).use():
            parser = make_parser()
            args = ['--app', 'keil', '--frame', 'none', '--text', 'Build target 1', '-o', 'unused.png']
            self.assertEqual(next(make_plans(next(read_requests(args, parser)))).spec.view, 'build')
            self.assertEqual(catalog.resolve({'grid': True})[:2], ('navicat', 'result'))
            with registry().use():
                self.assertEqual(catalog.DIAGNOSTICS, {})
                self.assertEqual(catalog.DATABASE_VIEWS, {})
                with self.assertRaisesRegex(ValueError, 'no enabled plugin'):
                    catalog.resolve({'grid': True})
                with self.assertRaisesRegex(ValueError, '--width'):
                    Validation(dict(text='generic', width=800)).resolve()
            self.assertEqual(next(make_plans(next(read_requests(args, parser)))).spec.view, 'build')
            self.assertEqual(catalog.resolve({'grid': True})[:2], ('navicat', 'result'))
