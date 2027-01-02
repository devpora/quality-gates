# Changelog

## Unreleased

- Write GitHub Packages registry authentication to the user-level npmrc so pnpm 12 can install private @telepora, @devpora and @playpora packages.

## 1.1.0

- Add optional Laravel test services for MySQL, MariaDB, PostgreSQL, SQLite and Redis, with digest-pinned service images, custom and additional databases, test environment preparation and opt-in migrations.
- Leave `COMPOSER_AUTH` unset when the optional Composer secret is empty, and fail with a clear message when a provided secret is not a JSON object.
- Add Laravel runtime smoke tests to the repository's self-test workflow.

## 1.0.0

- Update default runtimes to Node 26 (current LTS), PHP 8.5 and Python 3.14; run the self-test on Python 3.14.
- Update actions/checkout to v7.0.1 and aquasecurity/trivy-action to v0.36.0, pinned by commit SHA.
- Update actions/setup-node to v7.2.0, actions/setup-python to v7.1.0, actions/setup-java to v6.3.0 and pnpm/action-setup to v6.1.1.
- Update game-ci/unity-builder to v6.0.1 and pin the game-ci CLI to v0.1.86.
- Update PyYAML development dependency to 6.0.5.
- Support Yarn 1 and Yarn 2+ with locked installs and high/critical dependency audits.
- Add a caller template for `node.yml` and Dependabot configuration templates for consumer repositories.
- Document the public repository and SHA pinning of tagged releases.

### Earlier unreleased changes

- Initial reusable verification profiles and integration contracts.
- Baseline filesystem and container vulnerability scanning.
- Workflow reference validation and contract tests.
- Support authenticated GitHub Packages installations and report individual Node verification steps.
