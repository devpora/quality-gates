import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.load((ROOT / '.github/workflows/laravel.yml').read_text(), Loader=yaml.BaseLoader)
JOB = WORKFLOW['jobs']['verify']
START = '$' + '{{'


def evaluate(expression, inputs):
    """Evaluate the boolean and string expressions used by service image selection."""
    if not expression.startswith(START):
        return expression
    body = expression.strip()[3:-2].strip()
    tokens = re.findall(r"'[^']*'|inputs\[[^]]+\]|inputs\.[\w-]+|&&|\|\||==|!=|[()]", body)
    output = []
    for token in tokens:
        if token.startswith('inputs['):
            output.append(repr(inputs[token.split("'")[1]]))
        elif token.startswith('inputs.'):
            output.append(repr(inputs[token.split('.', 1)[1]]))
        else:
            output.append({'&&': 'and', '||': 'or'}.get(token, token))
    return eval(' '.join(output), {'__builtins__': {}}, {})


def step(name):
    return next(entry for entry in JOB['steps'] if entry.get('name') == name)


def defaults():
    result = {}
    for name, config in WORKFLOW['on']['workflow_call']['inputs'].items():
        value = config.get('default', '')
        result[name] = value == 'true' if config['type'] == 'boolean' else value
    return result


def active_services(**overrides):
    inputs = {**defaults(), **overrides}
    result = {}
    for name, service in JOB['services'].items():
        image = evaluate(service['image'], inputs)
        if image:
            result[name] = image
    return result


class LaravelServiceContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cwd = self.root / 'app'
        self.cwd.mkdir()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.log = self.root / 'commands.jsonl'
        self.github_env = self.root / 'github-env'
        self.github_env.touch()
        php = shutil.which('php')
        if not php:
            for candidate in ['/workspace/php85/php', '/workspace/.phpbin/php']:
                if Path(candidate).exists():
                    php = candidate
                    break
        self.assertTrue(php, 'PHP is required to test the Laravel workflow')
        (self.bin / 'php').symlink_to(php)
        self.script('composer', """
import json, os, sys
entry = {'tool': 'composer', 'args': sys.argv[1:],
         'auth': os.environ.get('COMPOSER_AUTH'),
         'has_auth': 'COMPOSER_AUTH' in os.environ,
         'leaked_input': 'COMPOSER_AUTH_INPUT' in os.environ}
with open(os.environ['TEST_LOG'], 'a') as f:
    f.write(json.dumps(entry) + '\\n')
""")
        self.script('docker', """
import json, os, sys
with open(os.environ['TEST_LOG'], 'a') as f:
    f.write(json.dumps({'tool': 'docker', 'args': sys.argv[1:], 'sql': sys.stdin.read()}) + '\\n')
""")
        (self.cwd / 'artisan').write_text("""<?php
file_put_contents(getenv('TEST_LOG'), json_encode(['tool' => 'artisan', 'args' => array_slice($argv, 1)]) . "\\n", FILE_APPEND);
if ($argv[1] === 'key:generate') {
    if (getenv('TEST_KEY_FAILURE')) { exit(0); }
    $content = file_get_contents('.env.testing');
    $key = 'base64:' . base64_encode(random_bytes(32));
    file_put_contents('.env.testing', preg_replace('/^APP_KEY=/m', 'APP_KEY=' . $key, $content, 1));
}
""")

    def script(self, name, content):
        path = self.bin / name
        path.write_text('#!/usr/bin/env python3\n' + content)
        path.chmod(0o755)

    def run_step(self, name, **overrides):
        env = {
            'PATH': str(self.bin) + os.pathsep + os.environ.get('PATH', ''),
            'HOME': str(self.root),
            'TEST_LOG': str(self.log),
            'GITHUB_ENV': str(self.github_env),
            'APP_ENV': 'testing',
            'QG_DATABASE': 'mysql',
            'QG_DATABASE_VERSION': '',
            'QG_DATABASE_NAME': 'laravel_test',
            'QG_ADDITIONAL_DATABASES': '',
            'QG_RUN_MIGRATIONS': 'false',
            'QG_REDIS': 'false',
            'QG_MYSQL_CONTAINER': 'mysql-container',
            'QG_MARIADB_CONTAINER': 'mariadb-container',
            'QG_POSTGRES_CONTAINER': 'postgres-container',
            'COMPOSER_AUTH_INPUT': '',
        }
        env.update(overrides)
        return subprocess.run(
            ['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', step(name)['run']],
            cwd=self.cwd, env=env, capture_output=True, text=True,
        )

    def commands(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def exported(self):
        return dict(line.split('=', 1) for line in self.github_env.read_text().splitlines())

    def write(self, name, content):
        (self.cwd / name).write_text(content)

    def test_defaults_preserve_existing_behavior(self):
        config = WORKFLOW['on']['workflow_call']['inputs']
        self.assertEqual(defaults()['database'], 'none')
        self.assertEqual(defaults()['database-version'], '')
        self.assertFalse(defaults()['redis'])
        self.assertFalse(defaults()['run-migrations'])
        self.assertTrue(all(value['required'] == 'false' for value in config.values()))
        self.assertEqual(active_services(), {})
        self.assertTrue(step('Validate test service inputs')['if'].startswith("inputs.database != 'none'"))
        self.assertEqual(step('Prepare test environment')['if'], "inputs.database != 'none' || inputs.redis")
        self.assertEqual(step('Run test migrations')['if'], 'inputs.run-migrations')
        self.assertNotIn('env', WORKFLOW)
        self.assertNotIn('env', JOB)
        self.assertEqual(WORKFLOW['permissions'], {'contents': 'read'})
        self.assertNotIn('permissions', JOB)
        self.assertEqual(WORKFLOW['on']['workflow_call']['secrets']['composer-auth']['required'], 'false')

    def test_services_are_conditional_pinned_and_healthy(self):
        expected = {
            'mysql': ['8.4', '8.0', '9.7'],
            'mariadb': ['11.8', '11.4', '12.3'],
            'postgres': ['18', '17'],
        }
        for database, versions in expected.items():
            self.assertEqual(set(active_services(database=database)), {database})
            self.assertTrue(active_services(database=database)[database].startswith(f'{database}:{versions[0]}'))
            for version in versions:
                with self.subTest(database=database, version=version):
                    selected = active_services(database=database, **{'database-version': version})
                    self.assertEqual(set(selected), {database})
                    self.assertTrue(selected[database].startswith(f'{database}:{version}'))
        self.assertEqual(active_services(database='sqlite'), {})
        self.assertEqual(set(active_services(redis=True)), {'redis'})
        self.assertEqual(set(active_services(database='mysql', redis=True)), {'mysql', 'redis'})
        self.assertEqual(active_services(database='mysql', **{'database-version': 'latest'}), {})
        for name, service in JOB['services'].items():
            with self.subTest(service=name):
                images = re.findall(r"'" + name + r":([^']+)'", service['image'])
                self.assertTrue(images)
                for image in images:
                    self.assertRegex(image, r'^\d+(\.\d+)*@sha256:[0-9a-f]{64}$')
                self.assertIn('--health-cmd=', service['options'])
                self.assertIn('--health-retries=', service['options'])
                self.assertNotIn('credentials', service)

    def test_valid_inputs_pass(self):
        for database, version in [('mysql', ''), ('mysql', '8.4'), ('mariadb', '11.8'),
                                  ('postgres', '17'), ('sqlite', ''), ('none', '')]:
            with self.subTest(database=database, version=version):
                result = self.run_step('Validate test service inputs', QG_DATABASE=database, QG_DATABASE_VERSION=version)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_invalid_inputs_fail(self):
        cases = [
            {'QG_DATABASE': 'unknown'},
            {'QG_DATABASE': 'mysql', 'QG_DATABASE_VERSION': 'latest'},
            {'QG_DATABASE': 'sqlite', 'QG_DATABASE_VERSION': '8.4'},
            {'QG_DATABASE': 'none', 'QG_RUN_MIGRATIONS': 'true'},
            {'QG_DATABASE_NAME': 'test; DROP DATABASE x'},
            {'QG_DATABASE_NAME': 'mysql'},
            {'QG_DATABASE': 'sqlite', 'QG_DATABASE_NAME': 'custom_test'},
            {'QG_DATABASE': 'sqlite', 'QG_ADDITIONAL_DATABASES': '{"DB_AUDIT":"audit_test"}'},
            {'QG_ADDITIONAL_DATABASES': 'not-json'},
            {'QG_ADDITIONAL_DATABASES': '[]'},
            {'QG_ADDITIONAL_DATABASES': '{"PATH":"audit_test"}'},
            {'QG_ADDITIONAL_DATABASES': '{"DB":"audit_test"}'},
            {'QG_ADDITIONAL_DATABASES': '{"DB_AUDIT":"laravel_test"}'},
            {'QG_ADDITIONAL_DATABASES': '{"DB_AUDIT":"x;drop"}'},
        ]
        for case in cases:
            with self.subTest(case=case):
                result = self.run_step('Validate test service inputs', **case)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('::error::', result.stdout)

    def test_environment_file_precedence(self):
        cases = [
            ({'.env.example': 'APP_KEY=\nSOURCE=example\n'}, 'example'),
            ({'.env.example': 'APP_KEY=\nSOURCE=example\n', '.env.ci': 'APP_KEY=\nSOURCE=ci\n'}, 'ci'),
            ({'.env.example': 'APP_KEY=\nSOURCE=example\n', '.env.ci': 'APP_KEY=\nSOURCE=ci\n',
              '.env.testing': 'APP_KEY=\nSOURCE=testing\n'}, 'testing'),
        ]
        for files, expected in cases:
            with self.subTest(expected=expected):
                for path in self.cwd.glob('.env*'):
                    path.unlink()
                for name, content in files.items():
                    self.write(name, content)
                result = self.run_step('Prepare test environment')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f'SOURCE={expected}\n', (self.cwd / '.env.testing').read_text())

    def test_missing_environment_and_symlink_fail(self):
        result = self.run_step('Prepare test environment')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('No test environment found', result.stdout)
        self.write('outside', 'APP_KEY=\n')
        (self.cwd / '.env.testing').symlink_to(self.cwd / 'outside')
        result = self.run_step('Prepare test environment')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.cwd / 'outside').read_text(), 'APP_KEY=\n')

    def test_generates_missing_or_empty_application_key(self):
        for content in ['APP_KEY=\n', 'APP_KEY=""\n', "APP_KEY=''\n", 'APP_KEY=null\n', 'APP_ENV=local']:
            with self.subTest(content=content):
                self.log.unlink(missing_ok=True)
                self.write('.env.testing', content)
                result = self.run_step('Prepare test environment')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertRegex((self.cwd / '.env.testing').read_text(), r'(?m)^APP_KEY=base64:.+$')
                self.assertEqual(self.commands(), [{
                    'tool': 'artisan',
                    'args': ['key:generate', '--env=testing', '--force', '--no-interaction'],
                }])

    def test_preserves_existing_key_and_detects_failed_generation(self):
        original = 'APP_KEY=base64:existing-test-key\n'
        self.write('.env.testing', original)
        result = self.run_step('Prepare test environment')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.cwd / '.env.testing').read_text(), original)
        self.assertEqual(self.commands(), [])
        self.write('.env.testing', 'APP_KEY=\n')
        result = self.run_step('Prepare test environment', TEST_KEY_FAILURE='1')
        self.assertNotEqual(result.returncode, 0)

    def test_exports_database_connections(self):
        for database, driver, port in [
            ('mysql', 'mysql', '3306'),
            ('mariadb', 'mariadb', '3306'),
            ('postgres', 'pgsql', '5432'),
        ]:
            with self.subTest(database=database):
                self.github_env.write_text('')
                self.write('.env.example', 'APP_KEY=test-key\nDB_URL=old\n')
                result = self.run_step('Prepare test environment', QG_DATABASE=database)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                env = self.exported()
                keys = ['DB_CONNECTION', 'DB_HOST', 'DB_PORT', 'DB_DATABASE', 'DB_USERNAME', 'DB_PASSWORD']
                self.assertEqual(
                    {key: env[key] for key in keys},
                    {'DB_CONNECTION': driver, 'DB_HOST': '127.0.0.1', 'DB_PORT': port,
                     'DB_DATABASE': 'laravel_test', 'DB_USERNAME': 'laravel',
                     'DB_PASSWORD': 'ci-only-laravel-password'},
                )
                self.assertEqual(env['DB_URL'], '(null)')
                self.assertEqual(env['APP_ENV'], 'testing')
                self.assertNotIn('REDIS_HOST', env)
        self.assertEqual(self.commands(), [])

    def test_sqlite_and_redis(self):
        self.write('.env.example', 'APP_KEY=test-key\n')
        result = self.run_step('Prepare test environment', QG_DATABASE='sqlite', QG_REDIS='true')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        env = self.exported()
        self.assertEqual(env['DB_CONNECTION'], 'sqlite')
        self.assertEqual(env['DB_DATABASE'], str((self.cwd / 'database/database.sqlite').resolve()))
        self.assertTrue(Path(env['DB_DATABASE']).is_file())
        self.assertEqual(env['REDIS_HOST'], '127.0.0.1')
        self.assertEqual(env['REDIS_PORT'], '6379')
        self.assertNotIn('CACHE_STORE', env)

        self.github_env.write_text('')
        result = self.run_step('Prepare test environment', QG_DATABASE='none', QG_REDIS='true')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn('DB_CONNECTION', self.exported())
        self.assertEqual(self.exported()['REDIS_HOST'], '127.0.0.1')

    def test_additional_databases(self):
        for database in ['mysql', 'mariadb', 'postgres']:
            with self.subTest(database=database):
                self.log.unlink(missing_ok=True)
                self.github_env.write_text('')
                self.write('.env.testing', 'APP_KEY=test-key\n')
                inputs = dict(QG_DATABASE=database, QG_DATABASE_NAME='app_test',
                              QG_ADDITIONAL_DATABASES=json.dumps({'DB_AUDIT': 'audit_test'}))
                valid = self.run_step('Validate test service inputs', **inputs)
                self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
                result = self.run_step('Prepare test environment', **inputs)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                env = self.exported()
                self.assertEqual(env['DB_DATABASE'], 'app_test')
                self.assertEqual(env['DB_AUDIT_DATABASE'], 'audit_test')
                self.assertEqual(env['DB_AUDIT_USERNAME'], env['DB_USERNAME'])
                self.assertEqual(env['DB_AUDIT_HOST'], '127.0.0.1')
                command = self.commands()[0]
                self.assertEqual(command['tool'], 'docker')
                self.assertIn(f'{database}-container', command['args'])
                self.assertIn('CREATE DATABASE', command['sql'])
                self.assertIn('audit_test', command['sql'])

    def test_migrations_run_in_testing_environment(self):
        result = self.run_step('Run test migrations')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.commands(), [{
            'tool': 'artisan',
            'args': ['migrate', '--env=testing', '--force', '--no-interaction'],
        }])
        names = [entry.get('name') for entry in JOB['steps']]
        self.assertLess(names.index('Install locked dependencies'), names.index('Prepare test environment'))
        self.assertLess(names.index('Prepare test environment'), names.index('Run test migrations'))
        self.assertLess(names.index('Run test migrations'), names.index('Format, analysis and tests'))

    def test_empty_composer_auth_is_not_exported(self):
        for value in [{}, {'COMPOSER_AUTH': 'stale'}]:
            with self.subTest(value=value):
                self.log.unlink(missing_ok=True)
                result = self.run_step('Install locked dependencies', COMPOSER_AUTH_INPUT='', **value)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                command = self.commands()[0]
                self.assertFalse(command['has_auth'])
                self.assertFalse(command['leaked_input'])
                self.assertEqual(self.github_env.read_text(), '')

    def test_valid_composer_auth_is_scoped_to_installation(self):
        auth = '{\n  "github-oauth": {"github.com": "fixture-token"}\n}\n'
        result = self.run_step('Install locked dependencies', COMPOSER_AUTH_INPUT=auth)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        command = self.commands()[0]
        self.assertEqual(command['auth'], auth)
        self.assertFalse(command['leaked_input'])
        self.assertNotIn('fixture-token', result.stdout + result.stderr)
        self.assertEqual(self.github_env.read_text(), '')
        for entry in JOB['steps']:
            if 'secrets.' in json.dumps(entry):
                self.assertEqual(entry.get('name'), 'Install locked dependencies')

    def test_invalid_composer_auth_fails_without_disclosing_secret(self):
        for auth in ['private-fixture-token', '[]', 'null', '"private-fixture-token"', '123', 'true', ' ', '{"a":']:
            with self.subTest(auth=auth):
                result = self.run_step('Install locked dependencies', COMPOSER_AUTH_INPUT=auth)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('The composer-auth secret is invalid', result.stdout)
                self.assertNotIn('private-fixture-token', result.stdout + result.stderr)
                self.assertEqual(self.commands(), [])

    def test_no_direct_interpolation_in_shell(self):
        for entry in JOB['steps']:
            self.assertNotIn(START, entry.get('run', ''))

    def test_template_documents_available_inputs(self):
        template = (ROOT / 'templates/laravel.yml').read_text()
        for name in ['database', 'database-version', 'database-name', 'additional-databases', 'redis', 'run-migrations']:
            self.assertIn(name + ':', template)
        for name in WORKFLOW['on']['workflow_call']['inputs']:
            self.assertIn(name, (ROOT / 'docs/integration.md').read_text())


if __name__ == '__main__':
    unittest.main()
