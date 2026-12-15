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
        self.work = Path(temp.name)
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
        return subprocess.run([str(ROOT / 'configure'), '-n', '-r', 'default', '-c', mode,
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
                self.assertEqual(self.configure(mode, '-s').returncode, 0)
                default = yaml.safe_load(self.out.read_text())
                self.assertEqual(self.configure(mode, '-s', '-v', '18').returncode, 0)
                self.assertEqual(default, yaml.safe_load(self.out.read_text()))
                self.assertEqual(default['all']['vars']['pg_locale'], 'C.UTF-8')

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
                    aliases = yaml.safe_load(path.read_text())['package_map']
                    self.assertEqual(aliases['java-runtime'], runtime)
                    self.assertEqual(aliases['kafka-stack'].split(), ['kafka', 'kafka-exporter', 'jmx-exporter'])
                    # Single aliases are portable even when a build is hidden or unavailable.
                    for name in ('pg_ducklake', 'pg_strom', 'pg_table_range', 'codesystem', 'pg_lease',
                                 'encsearch', 'db2_fdw', 'informix_fdw', 'debversion'):
                        pattern = name + '_$v' if os_code.startswith('el') else 'postgresql-$v-' + name.replace('_', '-')
                        self.assertEqual(aliases.get(name), pattern, name)
                    if os_code != 'el8':
                        ducklake = aliases['pg_ducklake'].replace('$v', '19')
                        self.assertEqual(aliases['pg19-olap'].split().count(ducklake), 1, ducklake)
                    for prefix in ('pgsql', 'pg15', 'pg16', 'pg17', 'pg18', 'pg19'):
                        if prefix == 'pg19' and os_code == 'el8':
                            continue
                        version = '$v' if prefix == 'pgsql' else prefix[2:]
                        self.assertNotIn(aliases['pg_strom'].replace('$v', version), aliases[prefix + '-olap'].split())

    def test_pg19_packages(self):
        config = yaml.safe_load((ROOT / 'conf/pg19.yml').read_text())['all']
        self.assertIn('pg_repack', config['children']['pg-meta']['vars']['pg_extensions'])
        self.assertIn('pg_repack', config['vars']['repo_extra_packages'])

    def test_pg19_kernels(self):
        for mode in ('fork/pgsql', 'fork/pgedge'):
            with self.subTest(mode=mode):
                self.assertEqual(self.configure(mode, '-s').returncode, 0)
                self.assertEqual(yaml.safe_load(self.out.read_text())['all']['vars']['pg_version'], 18)
                self.assertEqual(self.configure(mode, '-s', '-v', '19').returncode, 0)
                self.assertEqual(yaml.safe_load(self.out.read_text())['all']['vars']['pg_version'], 19)
                self.assertNotEqual(self.configure(mode, '-s', '-v', '14').returncode, 0)

    def test_citus_pg19(self):
        self.assertEqual(self.configure('ha/citus', '-s', '-v', '19').returncode, 0)
        config = yaml.safe_load(self.out.read_text())['all']
        self.assertEqual(config['vars']['pg_version'], 19)
        shard = config['children']['pg-citus']['vars']
        self.assertIn('citus', shard['pg_extensions'])
        self.assertIn('citus', shard['pg_libs'])
        self.assertIn('citus', shard['pg_databases'][0]['extensions'])

    def test_pg19_timescaledb(self):
        for mode in ('rich', 'fat', 'docker', 'supabase', 'app/supa', 'fork/pgsql', 'demo/demo', 'demo/saas'):
            with self.subTest(mode=mode):
                self.assertEqual(self.configure(mode, '-s').returncode, 0)
                self.assertEqual(yaml.safe_load(self.out.read_text())['all']['vars']['pg_version'], 18)
                self.assertEqual(self.configure(mode, '-s', '-v', '19').returncode, 0)
                config = yaml.safe_load(self.out.read_text())['all']
                self.assertEqual(config['vars']['pg_version'], 19)
                scopes = [config['vars']] + [g.get('vars', {}) for g in config['children'].values()]
                pg = next(s for s in scopes if 'timescaledb' in s.get('pg_libs', ''))
                packages = pg.get('pg_extensions', config['vars'].get('pg_extensions', []))
                self.assertTrue('timescaledb' in packages or 'pg19-time' in packages)
                self.assertIn('timescaledb', [e['name'] if isinstance(e, dict) else e
                                              for db in pg['pg_databases'] for e in db.get('extensions', [])])
        self.assertEqual(self.configure('vibe', '-s', '-v', '19').returncode, 2)

    def test_pg19_override_keeps_offline_cache(self):
        try:
            from jinja2.nativetypes import NativeEnvironment
        except ImportError:
            self.skipTest('rendering the fat template cache requires Jinja2')
        source = yaml.safe_load((ROOT / 'conf/fat.yml').read_text())['all']
        cache = source['children']['infra']['vars']['repo_packages']
        defaults = ['pgsql-main']
        for major in (17, 18, 19):
            with self.subTest(major=major):
                self.assertEqual(self.configure('fat', '-s', '-v', str(major)).returncode, 0)
                config = yaml.safe_load(self.out.read_text())['all']
                self.assertEqual(config['vars']['pg_version'], major)
                extensions = config['children']['pg-meta']['vars']['pg_extensions']
                self.assertIn('pg%d-time' % major, extensions)
                self.assertIn('pg%d-olap' % major, extensions)
                infra = config['children']['infra']['vars']
                self.assertEqual(infra['repo_packages'], cache)
                extras = NativeEnvironment().from_string(infra['repo_extra_packages'])
                selected = extras.render(pg_version=major, pg_extensions=extensions, repo_packages=cache,
                                         repo_extra_packages_default=defaults)
                self.assertEqual(selected, ['pgsql-full'] + extensions if major == 19 else defaults)


if __name__ == '__main__':
    unittest.main()
