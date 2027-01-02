# Verification policy

## Required checks

Every application must have an identified stack, supported runtime, reproducible dependency installation, deterministic static checks, meaningful tests, and an appropriate production build. Check the resolved versions, not just manifest ranges. A missing check or failed tool must not count as a pass.

| Status | Meaning |
| --- | --- |
| PASS | The required check executed successfully against the target commit. |
| FAIL | The check executed and returned a failure. |
| MISSING | The required check or input is absent. |
| NOT APPLICABLE | An approved, documented reason makes the check irrelevant. |
| UNVERIFIED | Evidence is absent, stale, inaccessible, or the check did not run. |

Dependency advisories are prioritized by severity, reachability, runtime exposure and remediation availability. Verify patch and compatible update availability regularly; major upgrades are reviewed migrations. Never suppress security checks by default. npm-family audit gates fail on high and critical findings; other tools may be stricter. Store and review results privately.

Use least privilege for all CI tokens, immutable Action references, and a separate trusted release process. Laravel test services are opt-in, use digest-pinned images and disposable credentials, and run migrations only when requested. Never provide production database credentials or production environment files to these jobs. Treat Composer authentication as a JSON object containing read-only credentials, expose it only to dependency installation, and do not pass it to untrusted pull requests. The application owner retains authority for exception approval. An exception records check ID, scope, justification, owner, compensating control and expiry. No exception is silently inferred from a missing script.

## Change management

Review policy and workflow changes, run negative and positive fixtures, and publish versioned releases only after pilot validation. Pin callers to a reviewed commit; update them via reviewable pull requests, not a mutable branch reference. Keep private audit evidence and real repository inventories out of this project.
