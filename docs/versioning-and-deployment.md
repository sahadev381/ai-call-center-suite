# Versioning, CI and rollback

## Feature-wise changes

Keep each feature or fix in its own pull request, and describe its scope, tests,
configuration changes and database migrations in the PR. Merge it as one
squash commit where practical. This makes a feature easier to identify and
revert independently; features that share code or schema changes may still
need additional fixes when reverted. Do not commit secrets or `.env` files.

GitHub Actions runs on pushes, pull requests and manual dispatch. It installs
frontend dependencies from `package-lock.json`, checks frontend types, runs
frontend tests, builds the frontend, installs backend dependencies, checks Python syntax, runs backend
unit tests and stores the frontend build and tracked backend source as
SHA-named artifacts for 14 days. On pull requests, the SHA may identify GitHub's
test merge commit; use artifacts from the merged release commit for deployment.
A separate MySQL integration job exercises the username migration and selected
database writes on disposable MySQL 8 databases. A green check does **not**
verify an existing production schema, telephony, AI integrations or production
deployment. Add further integration tests as
those services become available. Configure branch protection in GitHub to
require these checks and review before merging; the workflow alone does not
protect a branch.

## Releases and deployment

After CI passes, identify a release by its Git commit SHA and optionally a
semantic version tag (for example `v1.0.0`). Record the SHA, frontend artifact,
backend revision, configuration and migration version in release notes. Keep
release artifacts and database backups according to your deployment policy;
CI artifacts expire and are not a permanent release archive.

There is no automated deployment in this repository: hosting, credentials and
a deployment mechanism have not been configured. Deploy the verified frontend
artifact and matching backend revision using your hosting provider's process.
Never put credentials into workflow files or artifacts; use GitHub secrets and
protected environments when a deployment workflow is configured.

## Revert a feature

1. Find the feature's squash commit SHA in the merged PR or Git history. If a PR
   contains multiple commits, identify all relevant commits and dependencies.
2. Create a revert PR from the current default branch. For a squash or ordinary
   commit, run `git revert <commit-sha>` on that PR branch. For a merge commit,
   inspect its parents and use `git revert -m 1 <merge-commit-sha>` only if the
   first parent is the target branch. Resolve conflicts and test the result.
3. Review and merge the revert PR after CI passes, then deploy the new revision
   using the normal deployment process. Reverting source code alone does not
   change a running deployment. A later reintroduction normally requires
   reverting the revert or applying a new fix.

## Roll back a deployment

Select a previously verified release SHA and redeploy both its frontend and
backend with compatible configuration. Check database compatibility first:
rolling back code does not undo data or migrations. Back up data, use tested
reversible migrations or a separately reviewed recovery plan, and never restore
an old database blindly because it may discard newer records. Verify health,
call handling and integrations afterward. Record the rollback and fix forward
or revert the offending feature in Git to prevent accidental redeployment.
