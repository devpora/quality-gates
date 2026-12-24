# Quality Gates

Reusable GitHub Actions workflows for consistent, reproducible project verification. Each application retains its own tool configuration and release process; this repository defines the common execution contract.

## Profiles

| Workflow | Required verification |
| --- | --- |
| `next.yml` | ESLint, TypeScript, formatting, unit tests, Next build, dependency audit |
| `react-vite.yml` | ESLint, TypeScript, formatting, unit tests, Vite build, dependency audit |
| `nuxt.yml` | Vue/Nuxt lint and type checking, formatting, tests, production build, dependency audit |
| `node-library.yml` | Lint, type checking, formatting, tests, build, dependency audit |
| `laravel.yml` | Composer validation and platform checks, Pint, PHPStan/Larastan, tests, dependency audit |
| `python.yml` | Hash-locked dependencies, Ruff, mypy, pytest, dependency audit |
| `flutter.yml` | Locked dependencies, Dart formatting, analysis, tests, Android debug or web build |
| `unity.yml` | EditMode and PlayMode tests, target player build |
| `jvm.yml` | Gradle or Maven wrapper verification and build |
| `docker.yml` | Local image build and high/critical vulnerability scan |
| `security.yml` | Filesystem vulnerability, secret and configuration scan |

Combine the relevant language profile with `security.yml`. The generic check names are intentional: local implementations may vary with framework versions. See [integration](docs/integration.md), [policy](docs/policy.md), [maintenance](docs/maintenance.md), and [limitations](docs/limitations.md).

## Adopt a profile

Copy the appropriate caller from `templates/` into `.github/workflows/quality.yml` in the application. Replace the illustrative reference with the full commit SHA of a reviewed release of Quality Gates. The caller runs in the application's repository; its code, logs, configuration and build output are not published to this repository.

The repository is private during development. Cross-account reuse must be enabled and verified before rollout. Public release of this repository would make the workflow implementation available to other accounts, not disclose callers' source code.

## Development

```sh
python3 -m pip install -r requirements-dev.txt
python3 -m unittest discover -s tests -v
actionlint
```

Changes require successful contract checks and runtime smoke tests. Review third-party Action changes against upstream release metadata before updating their pinned commit. The workflows do not deploy applications, and a successful build is not a security certification.
