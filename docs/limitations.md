# Scope and limitations

The initial implementation provides reusable quality workflows and a local contract test suite. It does not claim that every tool or application integrates without adaptation.

- GitHub-hosted end-to-end execution for all profiles requires pilot repositories, appropriate runner environments and (for Unity) valid licensing. Static validation and local fixtures are not a substitute.
- Framework-specific security checks, SAST, dependency/license policy, SBOM, outdated package checks, signed provenance, integration services and E2E tests require dedicated rollout work. The filesystem and image scanner is a baseline, not a complete security audit.
- Dependency scanners do not prove application-level exploitability or absence of vulnerabilities. Private registry access, transitive dependency coverage, scanner support and failure semantics must be checked during adoption.
- Laravel supports disposable MySQL, MariaDB, PostgreSQL and Redis services on GitHub-hosted Linux runners. Other integration services and bespoke database initialization remain outside the generic workflow.
- Unity licensing, iOS builds, container registry publishing and production secrets are outside the generic verification job. Never supply these to arbitrary pull requests.
- The workflow calls preserve application-specific deployment responsibility. They do not change branch rules or external hosting configuration.
