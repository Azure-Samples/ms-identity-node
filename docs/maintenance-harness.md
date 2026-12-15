# Maintaining the Express sample

Inventory: upstream `main` at `3192c270152f4c77f9d0f46b3c7530e425e91050`.
One server (`App/bin/www`), one manifest and npm v3 lock, no committed tests, workflows,
agent definitions or build step. GitHub's dynamic CodeQL check is independent and unchanged.
The [reference design](https://github.com/Azure-Samples/active-directory-aspnetcore-webapp-openidconnect-v2/tree/6d7240ee0aebf52c260a26e65c6d212d643468f1)
informed the split publisher and protected live stage, not the sample inventory.

| Sample / scenario | Dependency / feed | Runtime on hosted Linux | Command | Expected result / resource | Coverage |
|---|---|---|---|---|---|
| Express startup and session | `@azure/msal-node`, npmjs.org; initially `^2.6.2`, locked `2.6.2` | Node 16, 18, 20 | `bash maintenance/check.sh` | Strict locked install, syntax check; real app listens on loopback | Build |
| Sign-in, form-post callback, logout | Same | Same | `cd App && npm test` | PKCE verifier matches challenge, cookie authenticates subsequent requests, old cookie rejected after logout | Mock identity client |
| Profile | Same | Same | Same | Token cache restored, delegated `User.Read`, HTTP GET with bearer token to configured `/v1.0/me`, response rendered | HTTP mock |
| Browser profile | Same | Node 20 + Chrome | Dispatch **Protected browser validation** on `main` | Interactive session renders the **lab user's object ID** in the sample's Graph table | Protected live; requires approval |
| Planner and independent diff check | npm `latest`, MSAL JS GitHub release/tag and source manifest | Python 3 on Linux | `python maintenance/test_updater.py` | Offline discovery, skip, overlap, invalid/migration and diff-policy cases | Offline |

The sample has no engines policy of its own. Although npm declares `>=16`, the
[locked SDK's support table](https://github.com/AzureAD/microsoft-authentication-library-for-js/blob/msal-node-v2.6.2/lib/msal-node/README.md)
lists **16, 18 and 20** for 2.x. These are compatibility gates, not recommendations
to deploy EOL runtimes. Additional local probes on 22 and 24 passed; on 26 the locked
`buffer-equal-constant-time@1.0.1` fails at import because `SlowBuffer` is absent.
Do not treat an unbounded npm engines range as tested SDK support, shim crypto, or
report Node 26 as passing. Live sign-in is run once, not once per Node version.
No Windows-specific sample code, public clients, daemon flows, custom API, transitive
MSAL Common updates in isolation, additional samples or tenant-wide tests are in scope.
`AppCreationScripts` is legacy interactive provisioning, not a second application.

## Updating

Dispatch **Plan and publish MSAL Node update** on the reviewed default branch only.
The read-only planner checks the locked direct dependency, official registry integrity,
stable GitHub release, package source at the tag, engines and open PR files (including
renames). An identical version or overlapping open PR produces no branch. Evidence
failure, unknown ranges or a higher runtime floor block publication. For a runtime
migration, first review the release/source links and approve a separate policy PR
covering the sample minimum, test/CI matrix, lab and documentation. Do not edit the
matrix in an unattended candidate. A fork fixture also needs an approved compatible
baseline; an incompatible outdated version is a test of blocking, not publication.

Only the manifest and lock are transferred as data. Validators bound the diff to the
dependency closure, run strict installs and exercise all mock scenarios. The publisher
rechecks the base, plan and duplicates before minting the App token. It never installs
or runs candidate code. Changes are proposed, never approved, merged or repaired.

* **GitHub owner:** restrict `maintenance-publisher` to the protected default branch
  and required reviewers, without self-approval/bypass. Restrict changes to workflows,
  maintenance scripts and environments. Verify the installation in Settings > GitHub
  Apps: `id4s-sample-maintenance-automation`, selected repository only, contents and
  pull requests write, metadata read. Put `MAINTENANCE_APP_CLIENT_ID` (variable) and
  `MAINTENANCE_APP_PRIVATE_KEY` (secret) in that environment, **not at repo scope**.
  Rotate through approved storage; revoke replaced keys. No PAT, approval or merge rights.
* **Fork owner:** the only test destination is `hossnrabbit/ms-identity-node`. Enable
  `MAINTENANCE_FORK_TEST=true` only there. Set repo variable `MAINTENANCE_FORK_APP_SLUG`
  to a separately owned test App installed **only** on the fork. Use the same environment
  key names with that App's values. A second key of the upstream App is **not** isolated.
  Fork code never receives upstream credentials. Branches, PRs and statuses target
  the current repository only. Do not run secrets on fork pull requests.

## Protected lab checklist (repeat by resource ID, not display name)

1. **Lab owner:** in an isolated tenant inventory an existing confidential **Web**
   registration and ordinary non-admin cloud-only lab user. Record ownership, tenant,
   app and user object IDs in the lab inventory. Reuse only if already in the same
   trust boundary; otherwise obtain approval to create one single-tenant registration
   and one test user. No API app, implicit grants or application roles.
2. Compare before adding settings: exact Web callback `http://localhost:3000/auth/redirect`,
   signed-out return `http://localhost:3000`, delegated Microsoft Graph `User.Read`.
   Have that user consent under existing policies before automation. MFA, federation,
   consent or Conditional Access that prevents noninteractive browser driving is a
   blocker; do not bypass it, grant admin consent or switch to password-grant tokens.
3. Use an existing approved vault and read-only Key Vault service connection. In a linked
   Azure Pipelines group `ms-identity-node-lab-kv` map `lab-tenant-id`, `lab-client-id`,
   `lab-client-secret`, `lab-user-id` (user object ID), `lab-username`, `lab-password`.
   Reuse current valid secrets; rotate before expiry, test replacement, then revoke old.
   Never write values into tracked dotenv files, screenshots, command arguments or logs.
   Do not run the legacy cleanup/configure pair as an idempotency strategy.
4. **Azure DevOps owner:** bind a private pipeline to [the live YAML](../build/azure-pipelines-live.yml)
   using a read-only GitHub connection for this repository. No CI/PR triggers or queue-time
   YAML overrides. Authorize the vault connection, group and `ms-identity-node-lab` environment
   for that pipeline only. Put protected branch-control checks (`refs/heads/main`, require
   protection, reject unknown) and independent owner approvals **on the resources outside YAML**.
   Protect pipeline-definition edits and deny arbitrary queue users. Use clean disposable
   Microsoft-hosted agents. Do not enable secrets for builds of forks. Never reuse the
   upstream connection, environment, vault or lab for fork verification.
5. **Status integration owner:** use a dedicated workload identity with Azure DevOps
   view/queue permission only for this pipeline; federate only the GitHub environment
   `maintenance-live-dispatch` in the intended repository. No subscription role is needed.
   Restrict the environment to reviewed `main` and required reviewers. Set its variables
   `ADO_QUEUE_CLIENT_ID`, `ADO_TENANT_ID`, `ADO_PROJECT_URL` (`https://dev.azure.com/ORG/PROJECT`),
   `ADO_PIPELINE_ID`. No status-writer secret or publisher credential is used.
6. Review the updater PR and its **exact head**, including lock changes. Dispatch the
   protected browser workflow with the PR number and SHA. Approvers verify those parameters,
   the GitHub run and Azure source revision before releasing credentials. The trusted
   default-branch pipeline fetches that exact PR head; only the approved sample gets the
   lab app credential. It publishes only a fixed-label result. The bridge posts
   `lab/browser-graph` pending then success/failure on that SHA, with a run link. Mock CI
   also runs on updater branch pushes. Configure required checks in branch rules after
   verifying context names and app sources. Confirm both a successful run and an owner-
   approved negative run (e.g. mismatching expected object ID); inspect the **PR commit**
   statuses, not merely a pipeline badge. Re-run for a changed head.
7. Record GitHub and Azure run URLs, SHAs, App authorship and actual per-scenario results.
   Retire only uniquely test-owned PR branches, credentials, registrations and user;
   revoke access and remove temporary connections. Leave shared resources untouched.
   No tenant policy changes, paid resources or privileged grants are part of this harness.

## Fork acceptance order

Open the **draft upstream implementation PR first**. After independent review, a fork
owner may put that revision on the fork's protected default branch; record both SHAs and
any fixture-only delta. Verify installation, key isolation, approvals and lab before
dispatch. Exercise a latest-version no-op, then a controlled compatible older baseline.
Expect exactly one new App-authored **fork-to-fork** dependency PR. Re-dispatch to verify
overlap suppression. Verify every build/mock check and protected positive/negative
status on the exact generated head. Attach evidence or explicit blockers to the upstream
draft. Do not merge the implementation or dependency PR as a validation shortcut.
