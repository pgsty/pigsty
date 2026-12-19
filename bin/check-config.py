#!/usr/bin/env python3
# -*- coding: utf-8 -*- #
#==============================================================#
# File      :   check-config.py
# Desc      :   test inventory generation and validation offline
# Ctime     :   2026-12-13
# Mtime     :   2026-12-16
# Path      :   bin/check-config.py
# Deps      :   PyYAML, configure, bin/validate
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#
"""Offline regression tests for configure and bin/validate."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


class InventoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.configure_path = ROOT / 'configure'
        self.out = self.work / 'inventory.yml'
        self.env = {k: v for k, v in os.environ.items() if not k.lower().endswith('_proxy')}
        self.env['PATH'] = str(self.work) + os.pathsep + os.environ['PATH']
        # Exercise the admin-only path without SSH, sudo or OS package checks.
        self.stub('uname', 'echo Darwin')

    def stub(self, name, command):
        path = self.work / name
        path.write_text('#!/bin/sh\n' + command + '\n')
        path.chmod(0o700)

    def configure(self, mode, *args, output=None):
        template = ['-c', mode] if mode else []
        return subprocess.run([str(self.configure_path), '-n', '-r', 'default', *template,
                               '-o', str(output or self.out), *args], env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)

    def validate(self, source):
        self.out.write_text(source)
        return subprocess.run([str(ROOT / 'bin/validate'), str(self.out)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)

    def test_write_failure(self):
        self.out.write_text('original')
        result = self.configure('meta', '-s', output=self.out / 'child.yml')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('pigsty configured', result.stdout)
        self.stub('sed', 'exit 1')
        self.assertNotEqual(self.configure('meta', '-s').returncode, 0)
        self.assertEqual(self.out.read_text(), 'original')
        self.assertFalse(list(self.work.glob('.configure.*')))

    def test_validation_failure_keeps_previous_inventory(self):
        self.out.write_text('original')
        self.env['HTTP_PROXY'] = 'http://invalid"quote'
        result = self.configure('meta', '-x', '-s')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('failed validation', result.stdout)
        self.assertEqual(self.out.read_text(), 'original')

    def test_address_collision(self):
        self.out.write_text('original')
        for mode, ip in [('trio', '10.10.10.11'), ('demo/mysql', '10.10.10.11'),
                         ('ha/citus', '10.10.10.21')]:
            with self.subTest(mode=mode):
                result = self.configure(mode, '-i', ip)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('already a host', result.stdout)
                self.assertEqual(self.out.read_text(), 'original')

    def test_address_and_permissions(self):
        for args, expected in [(('-i', '10.10.10.100'), '10.10.10.100'), (('-s',), '10.10.10.10')]:
            self.assertEqual(self.configure('trio', *args).returncode, 0)
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)
            inventory = yaml.safe_load(self.out.read_text())['all']
            hosts = inventory['children']['pg-meta']['hosts']
            self.assertEqual(len(hosts), 3)
            self.assertEqual(hosts[expected]['pg_role'], 'primary')
            self.assertEqual(inventory['vars']['admin_ip'], expected)

    def test_default_locale(self):
        for mode in ('demo/bare', 'ha/simu', 'app/maybe'):
            with self.subTest(mode=mode):
                default = self.generated(mode)
                self.assertTrue(default == self.generated(mode, '-v', '19'))
                self.assertEqual(default['vars']['pg_locale'], 'C.UTF-8')

    def generated(self, mode, *args):
        self.assertEqual(self.configure(mode, '-s', *args).returncode, 0)
        return yaml.safe_load(self.out.read_text())['all']

    def test_template_defaults(self):
        pins = {'vibe': 18, 'app/discourse': 18, 'app/keycloak': 18, 'app/insforge': 18, 'fork/oriole': 18,
                'fork/mssql': 18, 'fork/agens': 18, 'fork/polar': 17}
        for path in sorted((ROOT / 'conf').rglob('*.yml')):
            mode = path.relative_to(ROOT / 'conf').with_suffix('').as_posix()
            if mode in ('infra', 'demo/kafka', 'demo/kernel', 'demo/minio', 'demo/mysql',
                        'demo/redis', 'demo/remote', 'demo/vault'):
                continue
            with self.subTest(mode=mode):
                config = yaml.safe_load(path.read_text())['all']
                scopes = [config['vars']] + [g.get('vars', {}) for g in config['children'].values()]
                self.assertEqual({s['pg_version'] for s in scopes if 'pg_version' in s}, {pins.get(mode, 19)})
                # Extension categories must use the target release's package list.
                for scope in scopes:
                    for key in ('pg_packages', 'pg_extensions', 'repo_packages', 'repo_extra_packages'):
                        groups = set(re.findall(r'\bpgsql-[a-z0-9_-]+', str(scope.get(key, ''))))
                        self.assertFalse(groups - {'pgsql-main', 'pgsql-core', 'pgsql-full', 'pgsql-common', 'pgsql-utility'})
        meta = self.generated(None)
        self.assertEqual(meta['vars']['pg_version'], 19)
        self.assertEqual(meta['vars']['pg_packages'], ['pgsql-main', 'pgsql-common'])
        self.assertTrue(meta == self.generated('meta', '-v', '19'))

    def test_package_overrides(self):
        for mode in ('docker', 'vibe', 'ha/trio', 'ha/simu', 'build/oss', 'rich', 'app/supa'):
            for major in (15, 18, 19):
                if mode == 'vibe' and major == 19:
                    continue
                with self.subTest(mode=mode, major=major):
                    config = self.generated(mode, '-v', str(major))
                    self.assertEqual(config['vars']['pg_version'], major)
                    scopes = [config['vars']] + [g.get('vars', {}) for g in config['children'].values()]
                    groups = [name for s in scopes for key in ('pg_extensions', 'repo_packages', 'repo_extra_packages')
                              for name in s.get(key, []) if re.match(r'pg\d+-', name)]
                    self.assertTrue(groups)
                    self.assertTrue(all(name.startswith('pg%d-' % major) for name in groups), groups)
        self.assertEqual(self.generated('fork/mssql', '-v', '17')['children']['pg-meta']['vars']['pg_version'], 17)

    def test_pins_and_invalid_versions(self):
        kernel = yaml.safe_load((ROOT / 'conf/demo/kernel.yml').read_text())['all']['children']

        def majors(groups):
            return {k: v.get('vars', {}).get('pg_version') for k, v in groups.items()}
        self.assertEqual(majors(self.generated('demo/kernel')['children']), majors(kernel))
        for mode, version in [('meta', ''), ('rich', '20'), ('meta', '19x'), ('demo/kernel', '19'),
                              ('pg19', '18'), ('fork/polar', '19'), ('fork/agens', '19'),
                              ('fork/mssql', '19'), ('fork/oriole', '19'), ('vibe', '19'),
                              ('conf/app/keycloak.yml', '19'), ('insforge', '19'),
                              ('discourse', '19'), ('discourse', '17'),
                              ('conf/./app/discourse.yml', '19'), ('app//discourse', '19'),
                              ('infra', '19')]:
            with self.subTest(mode=mode, version=version):
                self.out.write_text('original')
                self.assertNotEqual(self.configure(mode, '-s', '-v', version).returncode, 0)
                self.assertEqual(self.out.read_text(), 'original')

    def test_legacy_inventory(self):
        config = yaml.safe_load((ROOT / 'conf/demo/bare.yml').read_text())
        del config['all']['vars']['pg_version']
        self.assertEqual(self.validate(yaml.safe_dump(config)).returncode, 0)
        config['all']['children']['pg-meta']['vars']['pg_version'] = 18
        self.assertEqual(self.validate(yaml.safe_dump(config)).returncode, 0)

    def test_role_and_cmdb_defaults(self):
        for role in ('pgsql', 'pg_monitor', 'pg_exporters', 'pg_remove', 'infra', 'repo'):
            defaults = yaml.safe_load((ROOT / 'roles' / role / 'defaults/main.yml').read_text())
            self.assertEqual(defaults['pg_version'], 19, role)
        self.assertIn("'pg_version', '19', 'PGSQL'", (ROOT / 'files/cmdb.sql').read_text())

    def test_duplicate_keys_and_merges(self):
        source = (ROOT / 'conf/demo/bare.yml').read_text()
        invalid = source.replace('pg_role: primary', 'pg_role: replica, "pg_role": primary')
        result = self.validate(invalid)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('duplicate YAML key at line', result.stdout)
        merged = source.replace('pg_seq: 1, pg_role: primary', '<<: *member, pg_role: primary')
        merged = merged.replace('all:\n', 'defaults: &member {pg_seq: 1, pg_role: replica}\nall:\n')
        self.assertEqual(self.validate(merged).returncode, 0)

    def test_one_primary_per_effective_cluster(self):
        source = (ROOT / 'conf/ha/citus.yml').read_text()
        self.assertEqual(self.validate(source).returncode, 0)
        for role, count in [('primary', 2), ('replica', 0)]:
            changed = yaml.safe_load(source)
            for member in changed['all']['children']['pg-citus']['hosts'].values():
                if member['pg_cluster'] == 'pg-citus1':
                    member['pg_role'] = role
            result = self.validate(yaml.safe_dump(changed))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('pg-citus1 requires exactly one primary, found %d' % count, result.stdout)

    def test_platform_package_aliases(self):
        platforms = ROOT / 'roles/node_id/vars'
        for os_code in ('el8', 'el9', 'el10', 'd12', 'd13', 'u22', 'u24', 'u26'):
            java = 21 if os_code in ('el10', 'd13') else 17
            runtime = ('java-%d-openjdk-headless' if os_code.startswith('el') else 'openjdk-%d-jre-headless') % java
            for arch in ('x86_64', 'aarch64'):
                path = platforms / f'{os_code}.{arch}.yml'
                with self.subTest(platform=path.stem):
                    platform = yaml.safe_load(path.read_text())
                    aliases = platform['package_map']
                    release = int(re.search(r'\d+', os_code).group())
                    sources = {s['name'] for s in platform['repo_upstream_default']
                               if s['module'] == 'pgsql' and release in s['releases'] and arch in s['arch']}
                    self.assertIn('pigsty-pgsql', sources)
                    majors = [v for v in range(15, 20) if f'pg{v}-core' in aliases]
                    self.assertTrue(majors)
                    major = str(max(majors))
                    if os_code.startswith('el'):
                        for v in majors:
                            self.assertIn(f'pgdg{v}', sources)
                    else:
                        self.assertIn('pgdg', sources)
                    self.assertEqual(aliases['java-runtime'], runtime)
                    self.assertEqual(aliases['kafka-stack'].split(), ['kafka', 'kafka-exporter', 'jmx-exporter'])
                    # Single aliases are portable even when a build is hidden or unavailable.
                    for name in ('pg_ducklake', 'pg_strom', 'pg_table_range', 'codesystem', 'pg_lease',
                                 'encsearch', 'db2_fdw', 'informix_fdw', 'debversion'):
                        pattern = name + '_$v' if os_code.startswith('el') else 'postgresql-$v-' + name.replace('_', '-')
                        self.assertEqual(aliases.get(name), pattern, name)
                    if 19 in majors:
                        ducklake = aliases['pg_ducklake'].replace('$v', '19')
                        self.assertEqual(aliases['pg19-olap'].split().count(ducklake), 1, ducklake)
                    group = 'pg' + major + '-'
                    # Only the kernel groups are portable. Extension lists vary by major.
                    for version in majors:
                        for name in ('core', 'main', 'full'):
                            generic = aliases['pgsql-' + name].replace('$v', str(version))
                            self.assertEqual(generic.split(), aliases[f'pg{version}-{name}'].split())
                    for ext, category in [('pg_repack', 'main'), ('pgvector', 'main'), ('postgis', 'gis'),
                                          ('timescaledb', 'time'), ('pg_wait_sampling', 'stat')]:
                        self.assertIn(aliases[ext].replace('$v', major), aliases[group + category].split())
                    self.assertIn(aliases['age'].replace('$v', '18'), aliases['pg18-feat'].split())
                    self.assertEqual(aliases['ivorysql'], 'ivorysql-$v ivorysql-$v-contrib')
                    for retired in ('openhalo-19', 'openhalo19', 'ivorysql18', 'ivorysql19'):
                        self.assertNotIn(retired, aliases)
                    for cat in ('time', 'gis', 'rag', 'fts', 'olap', 'feat', 'lang', 'type',
                                'util', 'func', 'admin', 'stat', 'sec', 'fdw', 'sim', 'etl'):
                        self.assertEqual(aliases['pgsql-' + cat].replace('$v', major).split(),
                                         aliases[group + cat].split(), cat)
                    for prefix in ['pgsql'] + [f'pg{v}' for v in majors]:
                        version = '$v' if prefix == 'pgsql' else prefix[2:]
                        self.assertNotIn(aliases['pg_strom'].replace('$v', version), aliases[prefix + '-olap'].split())

    def test_pg19_packages(self):
        config = self.generated('pg19')
        self.assertTrue(config == self.generated('pg19', '-v', '19'))
        self.assertEqual(config['vars']['pg_version'], 19)
        self.assertEqual(config['vars']['pg_packages'], ['pgsql-core', 'pgsql-common'])
        self.assertIn('pg_repack', config['children']['pg-meta']['vars']['pg_extensions'])
        self.assertIn('pg_repack', config['vars']['repo_extra_packages'])

    def test_render_package_cache(self):
        try:
            from jinja2 import Template
        except ImportError:
            self.skipTest('rendering package batches requires Jinja2')
        batches = Template((ROOT / 'roles/repo/templates/packages.j2').read_text())
        for platform in ('el9.x86_64', 'd13.aarch64', 'u24.x86_64'):
            defaults = yaml.safe_load((ROOT / 'roles/node_id/vars' / (platform + '.yml')).read_text())
            aliases = defaults['package_map']
            self.assertIn(aliases['pg_repack'].replace('$v', '19'), batches.render(**defaults).split())
            for mode in ('pg19', 'rich', 'fat'):
                with self.subTest(platform=platform, mode=mode):
                    inv = yaml.safe_load((ROOT / 'conf' / (mode + '.yml')).read_text())['all']
                    # Keep infra and pg-meta scopes independent so split-node caches stay self-contained.
                    infra_scope = {**defaults, **inv['vars'], **inv['children']['infra']['vars']}
                    pg_scope = {**defaults, **inv['vars'], **inv['children']['pg-meta']['vars']}
                    cache = set(batches.render(**infra_scope).split())
                    install = dict(pg_scope, repo_packages=pg_scope['pg_packages'],
                                   repo_extra_packages=pg_scope['pg_extensions'])
                    required = set(batches.render(**install).split())
                    self.assertFalse(required - cache, sorted(required - cache))
                    extensions = ['postgis', 'pgvector', 'pg_repack']
                    if mode in ('rich', 'fat'):
                        extensions += ['timescaledb', 'pg_wait_sampling']
                    for ext in extensions:
                        self.assertIn(aliases[ext].replace('$v', '19'), required)
                    if mode == 'fat':
                        for major in range(15, 20):
                            self.assertIn(aliases['pg_repack'].replace('$v', str(major)), cache)

    def test_pg19_kernels(self):
        for mode in ('fork/pgsql', 'fork/pgedge'):
            with self.subTest(mode=mode):
                default = self.generated(mode)
                self.assertEqual(default['vars']['pg_version'], 19)
                self.assertTrue(default == self.generated(mode, '-v', '19'))
                self.assertNotEqual(self.configure(mode, '-s', '-v', '14').returncode, 0)

    def test_citus_pg19(self):
        config = self.generated('ha/citus', '-v', '19')
        self.assertEqual(config['vars']['pg_version'], 19)
        shard = config['children']['pg-citus']['vars']
        self.assertIn('citus', shard['pg_extensions'])
        self.assertIn('citus', shard['pg_libs'])
        self.assertIn('citus', shard['pg_databases'][0]['extensions'])

    def test_pg19_timescaledb(self):
        for mode in ('rich', 'fat', 'docker', 'supabase', 'app/supa', 'fork/pgsql', 'demo/demo', 'demo/saas'):
            with self.subTest(mode=mode):
                config = self.generated(mode)
                self.assertEqual(config['vars']['pg_version'], 19)
                self.assertTrue(config == self.generated(mode, '-v', '19'))
                scopes = [config['vars']] + [g.get('vars', {}) for g in config['children'].values()]
                pg = next(s for s in scopes if 'timescaledb' in s.get('pg_libs', ''))
                packages = pg.get('pg_extensions', config['vars'].get('pg_extensions', []))
                self.assertTrue('timescaledb' in packages or 'pg19-time' in packages)
                self.assertIn('timescaledb', [e['name'] if isinstance(e, dict) else e
                                              for db in pg['pg_databases'] for e in db.get('extensions', [])])
        self.assertEqual(self.configure('vibe', '-s', '-v', '19').returncode, 2)

    def test_pg19_override_keeps_offline_cache(self):
        source = yaml.safe_load((ROOT / 'conf/fat.yml').read_text())['all']
        cache = source['children']['infra']['vars']['repo_packages']
        self.assertEqual({p for p in cache if p.endswith('-full')},
                         {'pg15-full', 'pg16-full', 'pg17-full', 'pg18-full', 'pg19-full'})
        for major in (15, 16, 17, 18, 19):
            with self.subTest(major=major):
                config = self.generated('fat', '-v', str(major))
                self.assertEqual(config['vars']['pg_version'], major)
                extensions = config['children']['pg-meta']['vars']['pg_extensions']
                self.assertIn('pg%d-time' % major, extensions)
                self.assertIn('pg%d-olap' % major, extensions)
                self.assertEqual(config['children']['infra']['vars']['repo_packages'], cache)


if __name__ == '__main__':
    unittest.main()
