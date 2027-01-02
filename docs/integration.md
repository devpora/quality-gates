# Integration

## JavaScript and TypeScript

Expose these non-interactive scripts. Each exits nonzero on failure; formatting checks must not modify tracked files. The following is an illustrative Next.js configuration, not a universal dependency or version prescription:

```json
{
  "scripts": {
    "lint": "eslint .",
    "typecheck": "tsc --noEmit",
    "format:check": "prettier --check .",
    "test": "vitest run",
    "build": "next build",
    "check": "npm run lint && npm run typecheck && npm run format:check && npm test && npm run build"
  }
}
```

Use `vue-tsc`/`nuxt typecheck` for Nuxt, `vite build` for Vite, and an appropriate compiler or bundler for libraries. Tests must discover meaningful tests; do not use `--passWithNoTests`. For a genuinely untyped JavaScript library, define an appropriate static check or obtain a documented exception before adoption. Commit exactly one supported lockfile for the selected package manager. npm, pnpm, Yarn and Bun are supported by the workflow contract. Supply the package-manager version for pnpm/Bun and pin a supported Node version in the caller; ensure it also matches production. The default Node version is the current LTS line (26).

For Yarn, set `package-manager: yarn` and commit `yarn.lock`. Yarn is provided through Corepack, which ships with Node: the version comes from the `packageManager` field in `package.json`, or from `package-manager-version` when set. Yarn 1 installs with `--frozen-lockfile` and audits with `yarn audit --level high`; Yarn 2 and later install with `--immutable` and audit with `yarn npm audit --severity high`. A missing `yarn.lock` fails the gate. Authenticated GitHub Packages installs for Yarn are not covered by the contract; verify them before enabling `github-packages` for a Yarn project.

For dependencies hosted in GitHub Packages, grant the calling repository read access under the package's **Manage Actions access** settings. Set `github-packages: true` and give the calling verification job `contents: read` and `packages: read`. Commit a registry-specific `.npmrc` referencing `${NODE_AUTH_TOKEN}` rather than a literal token. The reusable workflow exposes its short-lived GitHub token only to installation and auditing, not lint, tests or build. No personal access token is required when the package grants access to the caller.

## Laravel

Define the following scripts in `composer.json`, adapting the test bootstrap to isolated test services:

```json
{
  "scripts": {
    "lint": "vendor/bin/pint --test",
    "analyse": "vendor/bin/phpstan analyse --no-progress",
    "test": "@php artisan test",
    "check": ["@lint", "@analyse", "@test"]
  }
}
```

Commit `composer.lock`, PHPStan configuration and meaningful tests. Set `working-directory` when the Laravel application is in a subdirectory. Do not copy production `.env` into CI. Projects requiring extra extensions beyond those enabled below or bespoke setup need an adapted, reviewed workflow before enforcing the gate.

#### Laravel test services

All service inputs are optional. With `database: none` and `redis: false`, the workflow starts no services and preserves the previous test environment behaviour.

| Input | Default | Description |
| --- | --- | --- |
| `database` | `none` | `none`, `mysql`, `mariadb`, `postgres` or `sqlite` |
| `database-version` | empty | MySQL `8.4` (default), `8.0`, `9.7`; MariaDB `11.8` (default), `11.4`, `12.3`; PostgreSQL `18` (default), `17`. Leave empty for SQLite. |
| `database-name` | `laravel_test` | Name of the primary database for MySQL, MariaDB or PostgreSQL. Starts with a letter and contains only letters, digits and underscores (maximum 63 characters). |
| `additional-databases` | empty | JSON object mapping prefixes beginning with `DB_` to additional database names, for example `{"DB_AUDIT":"audit_test"}`. Exports `DB_AUDIT_HOST`, `DB_AUDIT_PORT`, `DB_AUDIT_DATABASE`, `DB_AUDIT_USERNAME` and `DB_AUDIT_PASSWORD`. |
| `redis` | `false` | Starts Redis 8.2 and exports `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD` and `REDIS_URL`. Does not change cache, session or queue drivers. |
| `run-migrations` | `false` | Runs `php artisan migrate --env=testing --force --no-interaction` on the default connection before the tests. Requires a selected database. |

```yaml
jobs:
  verify:
    uses: devpora/quality-gates/.github/workflows/laravel.yml@REPLACE_WITH_REVIEWED_COMMIT_SHA
    with:
      php-version: '8.5'
      database: mysql
      database-version: '8.4'
      redis: true
      run-migrations: true
```

The workflow starts only the selected services, using digest-pinned images and health checks, and installs the corresponding PHP extensions. All container credentials are disposable CI-only values; no repository secrets are needed. Do not reuse these credentials outside these disposable jobs.

When a database or Redis is enabled, the workflow prepares `.env.testing` after installing dependencies. It preserves an existing `.env.testing`; otherwise it copies `.env.ci` if present, or else `.env.example`. If none exists, the job fails. It then runs `php artisan key:generate --env=testing` only when `APP_KEY` is missing or empty. A selected database exports `DB_CONNECTION`, `DB_HOST=127.0.0.1`, `DB_PORT`, `DB_DATABASE`, `DB_USERNAME` and `DB_PASSWORD`. PostgreSQL uses Laravel's `pgsql` driver. SQLite uses `database/database.sqlite`. `DB_URL` and `DB_SOCKET` are cleared so that values from an example file cannot redirect the selected connection.

These exported variables take precedence over `.env.testing`. Check `phpunit.xml` for hardcoded database settings, and use `force="true"` only when the tests should override the workflow. With `RefreshDatabase` or equivalent test setup, leave `run-migrations` disabled. Migrations on additional connections must be run by the application tests.

#### Composer authentication

The optional `composer-auth` secret is for trusted CI and read-only package credentials; use no credentials for untrusted pull requests. If it is empty, the workflow leaves `COMPOSER_AUTH` unset. If it is set, it must be a JSON object such as `{"github-oauth":{"github.com":"<read-only-token>"}}`; invalid values fail the installation step without printing the secret. The credential is available only during dependency installation.

## Python

Commit a fully pinned, hash-locked `requirements-ci.txt` containing application dependencies and CI tools (Ruff, mypy, pytest, pip-audit). Keep language-tool configuration in `pyproject.toml` or the supported native config files. The workflow currently installs from the lock file and expects imports to resolve in the checkout; packaging/install steps for nonstandard layouts need validation. Generate locks with the project's approved lock tool, then review and commit the diff.

## Flutter, Unity, JVM and containers

- Flutter: commit the app lockfile and pin a Flutter release; choose Android or web for the Linux verification build. iOS release signing requires a separate trusted macOS pipeline.
- Unity: commit `ProjectSettings/ProjectVersion.txt`, package manifests/lock and LFS pointers as appropriate. Set project path and build target. Restrict licensed workflow execution to trusted refs. Use separate release and platform-specific acceptance workflows where required.
- JVM: commit Gradle/Maven wrappers and dependency locking/verification metadata; configure lint/static-analysis tools as part of the selected build lifecycle.
- Docker: use a reviewed Dockerfile with pinned base image digests. The generic workflow builds without passing production secrets. Scan the actual release image again before publishing it.

## Dependency updates

Copy `templates/dependabot/<profile>.yml` to `.github/dependabot.yml`. Each template updates GitHub Actions and the profile's package ecosystem weekly, with all updates of one ecosystem grouped into a single pull request. For JVM projects use `gradle.yml` or `maven.yml`. Dependabot uses the `npm` ecosystem for npm, pnpm, Yarn and Bun lockfiles. Review major updates manually and never merge an update pull request whose quality gates did not pass.

## Verification before deploying

Run quality jobs on pull requests and the protected release branch. Use required status checks where your repository plan permits them; otherwise enforce the same successful commit in the actual deployment pipeline. A separate CI workflow is insufficient if an external platform automatically deploys the unverified push. Test the failure path explicitly before switching production deployments. No workflow in this repository has deployment credentials or deployment steps.
