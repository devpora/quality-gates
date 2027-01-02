import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github' / 'workflows'
POLICY = json.loads((ROOT / 'policies' / 'baseline.json').read_text())


def load(name):
    return yaml.load((WORKFLOWS / name).read_text(), Loader=yaml.BaseLoader)


def steps(workflow):
    for job in workflow['jobs'].values():
        yield from job.get('steps', [])


class WorkflowContract(unittest.TestCase):
    def test_external_actions_are_pinned_to_full_sha(self):
        for path in WORKFLOWS.glob('*.yml'):
            with self.subTest(path=path.name):
                workflow = load(path.name)
                for job in workflow['jobs'].values():
                    for entry in [job, *job.get('steps', [])]:
                        ref = entry.get('uses', '')
                        if ref and not ref.startswith('./'):
                            self.assertRegex(ref, r'^[^@]+@[0-9a-f]{40}$')

    def test_reusable_workflows_are_read_only(self):
        for path in WORKFLOWS.glob('*.yml'):
            with self.subTest(path=path.name):
                workflow = load(path.name)
                permissions = workflow.get('permissions')
                self.assertEqual(permissions.get('contents'), 'read')
                self.assertTrue(all(value == 'read' for value in permissions.values()))
                for job in workflow['jobs'].values():
                    self.assertNotEqual(job.get('continue-on-error'), 'true')
                    for step in job.get('steps', []):
                        self.assertNotEqual(step.get('continue-on-error'), 'true')
                        if step.get('uses', '').startswith('actions/checkout@'):
                            self.assertEqual(step['with']['persist-credentials'], 'false')

    def test_node_profiles_delegate_to_one_workflow(self):
        for name in ['next', 'react-vite', 'nuxt', 'node-library']:
            workflow = load(name + '.yml')
            job = workflow['jobs']['verify']
            self.assertEqual(job['uses'], './.github/workflows/node.yml')
            self.assertEqual(set(job['with']), set(workflow['on']['workflow_call']['inputs']))

    def test_node_immutability_and_required_checks(self):
        scripts = POLICY['node']['requiredScripts']
        runs = [step['run'] for step in steps(load('node.yml')) if 'run' in step]
        shell = '\n'.join(runs)
        self.assertIn('npm ci', shell)
        self.assertIn('pnpm install --frozen-lockfile', shell)
        self.assertIn('bun install --frozen-lockfile', shell)
        for script in scripts:
            self.assertIn(f'"$PACKAGE_MANAGER" run {script}', shell)
        self.assertNotIn('--if-present', shell)
        self.assertIn('audit --audit-level', shell)

    def test_registry_authentication_is_scoped(self):
        workflow = load('node.yml')
        self.assertEqual(workflow['permissions']['packages'], 'read')
        self.assertEqual(workflow['on']['workflow_call']['inputs']['github-packages']['default'], 'false')
        for step in steps(workflow):
            env = step.get('env', {})
            if 'NODE_AUTH_TOKEN' in env:
                self.assertIn(step['name'], {'Install locked dependencies', 'Audit dependencies (high and critical)'})
                self.assertIn('inputs.github-packages', env['NODE_AUTH_TOKEN'])

    def test_github_packages_auth_uses_user_npmrc(self):
        workflow = load('node.yml')
        auth = next(s for s in steps(workflow) if s.get('name') == 'Authenticate GitHub Packages')
        self.assertEqual(auth.get('if'), 'inputs.github-packages')
        run = auth.get('run', '')
        self.assertIn('$HOME/.npmrc', run)
        self.assertIn('https://npm.pkg.github.com', run)
        self.assertIn('${NODE_AUTH_TOKEN}', run)
        for scope in ('@telepora', '@devpora', '@playpora'):
            self.assertIn(scope + ':registry=https://npm.pkg.github.com', run)

    def test_laravel_required_scripts_and_audit(self):
        shell = '\n'.join(entry.get('run', '') for entry in steps(load('laravel.yml')))
        for script in POLICY['laravel']['requiredScripts']:
            self.assertIn('composer run ' + script, shell)
        self.assertIn('composer validate --strict', shell)
        self.assertIn('composer audit --locked', shell)

    def test_scanner_blocks_high_and_critical_findings(self):
        for name in ['docker.yml', 'security.yml']:
            scanner = next(s for s in steps(load(name)) if 'trivy-action' in s.get('uses', ''))
            self.assertEqual(scanner['with']['exit-code'], '1')
            self.assertEqual(scanner['with']['severity'], 'HIGH,CRITICAL')
            self.assertEqual(scanner['with']['ignore-unfixed'], 'false')

    def test_no_production_deployment_commands(self):
        for path in WORKFLOWS.glob('*.yml'):
            for step in steps(load(path.name)):
                self.assertNotRegex(step.get('run', ''), re.compile(r'\b(?:wrangler deploy|kubectl apply|docker push|npm publish)\b'))

    def test_templates_reference_existing_profiles(self):
        for path in (ROOT / 'templates').glob('*.yml'):
            content = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
            for job in content['jobs'].values():
                ref = job['uses']
                match = re.fullmatch(r'devpora/quality-gates/\.github/workflows/([^@]+)@REPLACE_WITH_REVIEWED_COMMIT_SHA', ref)
                self.assertIsNotNone(match, path)
                self.assertTrue((WORKFLOWS / match[1]).exists())


class NodeRuntimeFixture(unittest.TestCase):
    def run_checks(self, omit=None, fail=None):
        workflow = load('node.yml')
        commands = [s['run'] for s in steps(workflow)
                    if s.get('name') in {'Lint', 'Type checking', 'Formatting', 'Unit tests', 'Build'}]
        script = '\n'.join(commands)
        with tempfile.TemporaryDirectory() as directory:
            cwd = Path(directory)
            values = {name: 'node -e "process.exit(0)"' for name in POLICY['node']['requiredScripts'] if name != omit}
            if fail:
                values[fail] = 'node -e "process.exit(1)"'
            (cwd / 'package.json').write_text(json.dumps({'name': 'quality-fixture', 'version': '1.0.0', 'scripts': values}))
            return subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', script], cwd=cwd,
                                  env={**os.environ, 'PACKAGE_MANAGER': 'npm'}, capture_output=True, text=True)

    def test_passes_complete_fixture(self):
        self.assertEqual(self.run_checks().returncode, 0)

    def test_missing_required_script_fails(self):
        self.assertNotEqual(self.run_checks(omit='test').returncode, 0)

    def test_failed_required_script_fails(self):
        self.assertNotEqual(self.run_checks(fail='lint').returncode, 0)


class RolloutContract(unittest.TestCase):
    def test_runtime_defaults_are_current(self):
        for name in ['node', 'next', 'react-vite', 'nuxt', 'node-library']:
            inputs = load(name + '.yml')['on']['workflow_call']['inputs']
            self.assertEqual(inputs['node-version']['default'], '26', name)
        self.assertEqual(load('laravel.yml')['on']['workflow_call']['inputs']['php-version']['default'], '8.5')
        self.assertEqual(load('python.yml')['on']['workflow_call']['inputs']['python-version']['default'], '3.14')

    def test_yarn_is_locked_and_audited(self):
        self.assertIn('yarn', POLICY['node']['packageManagers'])
        shell = '\n'.join(step['run'] for step in steps(load('node.yml')) if 'run' in step)
        self.assertIn('yarn.lock is required', shell)
        self.assertIn('yarn install --frozen-lockfile', shell)
        self.assertIn('yarn install --immutable', shell)
        self.assertIn('yarn audit --level high', shell)
        self.assertIn('yarn npm audit --severity high', shell)

    def test_dependabot_templates_are_weekly_and_grouped(self):
        templates = sorted((ROOT / 'templates' / 'dependabot').glob('*.yml'))
        self.assertTrue(templates)
        for path in templates:
            with self.subTest(path=path.name):
                config = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
                self.assertEqual(config['version'], '2')
                ecosystems = [entry['package-ecosystem'] for entry in config['updates']]
                self.assertIn('github-actions', ecosystems)
                for entry in config['updates']:
                    self.assertEqual(entry['schedule']['interval'], 'weekly')
                    self.assertTrue(entry.get('groups'), path.name)


if __name__ == '__main__':
    unittest.main()
