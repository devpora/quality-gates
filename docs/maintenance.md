# Maintenance and release procedure

1. Review dependency and Action updates, including upstream advisories and the resolved commit.
   Review and update the digest-pinned Laravel service images manually; Dependabot does not update these Docker images.
2. Run the contract suite and `actionlint`; ensure positive and negative fixtures behave as expected.
3. Run real pilot workflows for each supported profile; record the runner, runtime versions and commit tested. Verify missing tests and failed checks block the gate.
4. Review the release diff for unintended privileges, external data transfer and deployment behavior. Publish a release only after the pilot succeeds.
5. Update application caller references through reviewable pull requests, with rollback to the previous verified SHA if necessary. Do not copy deployment secrets into generic verification jobs.

## Ongoing dependency management

Enable Dependabot security alerts and updates where available. Application repositories should configure updates for their package ecosystems and GitHub Actions; `templates/dependabot/` contains ready-made weekly, grouped configurations. Run package-manager outdated checks in a scheduled *reporting* job (outdated does not automatically mean vulnerable). Confirm that lockfiles are updated when manifests change. Avoid automatically accepting breaking upgrades or suppressing audit results.

## Reporting

Reports should distinguish configured checks from checks executed on a specific revision. Include failing check ID, tool output with secrets removed, affected dependency version and advisory (if applicable), remediation, and verification criteria. Treat stale and missing evidence separately from failure. Keep application-specific reports private.
