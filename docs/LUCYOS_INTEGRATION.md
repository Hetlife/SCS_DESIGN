# LucyOS integration — candidate package v0.1.0

SCS Design is a business-domain package, not a new OS. Claude and Codex can read its existing SOPs directly. LucyOS/AION should govern its future execution through the existing registry, worker, tasks, approvals, LearnRepo and canonical SQLite state.

The first two jobs, schedules and BOQs, now run through native LucyOS tasks and approvals: see [Running company work through LucyOS](LUCYOS_AUTOMATION.md). The rest of this page covers the disabled catalog and what a wider rollout needs.

## Compatibility

Read against LucyOS commit `bc5d923075ab8e43138d2da06112eadd5b1fc8fe` (Hetlife/lucyos-). Its native implementation is `aion_core/skills.py`, its manifest schema is `skills/manifest.schema.json`, and the CLI is `aion skills sync`. The registry discovers `*.manifest.json` under `skills/catalog/` and only inserts missing candidate rows; it does not interpret executable hooks. The SCS export is deliberately a direct match for the native v1 catalog format. No core changes or new scheduler are necessary for discovery.

The package emits namespaced IDs such as `scs-design.gst-billing` with a company-specific draft capability. The catalog maps these to existing generic `business.*`, `docs.*` and `dev.*` capabilities for reuse, not replacement. No runtime entitlements are granted by these labels.

## 1. Discover (reviewable and disabled)

From a clean, reviewed SCS Design checkout:

```sh
python -m scs_design validate
python -m unittest discover tests
python -m scs_design list
python -m scs_design export-lucyos --source-ref "$(git rev-parse HEAD)" --output exports/lucyos
```

Pin the exact SCS commit, not a branch. Review the generated manifests. They contain **no real business data**, and every candidate is `DISCOVERED` / `enabled=false`.

In a separate LucyOS feature worktree, stage the candidate manifests under `skills/catalog/business/scs-design/`. The exporter can do this directly by setting `--output` to that explicit directory; it refuses to overwrite a different existing manifest. Review the diff before committing. Do not run this in a production checkout.

From the reviewed LucyOS worktree, using a **fresh test AION_HOME** with no AION_DB override:

```sh
unset AION_DB
export AION_HOME="$(mktemp -d)"
./aion skills sync
./aion skills status
./aion skills list
```

Check that all SCS IDs in the catalog are present, disabled and DISCOVERED, then repeat sync: no duplicate SCS entries should appear. The core may also discover unrelated existing catalog entries. Do not use registry overwrite or force lifecycle flags. To exercise the actual native registry from SCS itself without changing the LucyOS checkout or its live DB, run `LUCYOS_COMPAT_ROOT=/path/to/reviewed/lucyos python -m unittest discover tests -p test_portability.py`; this test uses a temporary catalog and temporary AION_HOME. Existing rows are intentionally preserved by native sync; later version changes need a reviewed migration.

## 2. Register workflow proposals

The workflow definitions are provider-neutral proposals, not a native AION scheduling format. Preview a particular company/project event locally:

```sh
python -m scs_design plan project.weekly-review --company demo-co --project demo-site --event-key 2027-W01 --source-ref "$(git rev-parse HEAD)"
```

Finance workflows additionally require an opaque `--registration reg-demo` (not a GSTIN). The result names the pinned source, company/project/registration scope, required inputs, outputs, review and an event-scoped idempotency key. No task or schedule is created. LucyOS should bind a registered company, resolve private artifact IDs, verify input completeness, authorize a scoped worker and create native tasks. Use the existing AION idempotency, approvals and task evidence mechanisms; do not add a business database or scheduler to this repository. The standalone local development mailbox is advisory only.

The `adapter_contract` section maps seven skills to real Python CLI builders and four to SOPs. Argument templates are **documentation for the future reviewed adapter**, not shell strings to execute. Billing/documents/presentations must use SAMPLE mode; never pass `--register`, `--replace` or `--final` in an unattended draft. GST working papers use immutable sales/purchase snapshots; specify both start/end even when monthly and explicitly supply opening credit amounts. Verify current tax rules with the CA. No automatic issuance, filing, payment, client messaging, structural sign-off or live state mutation is part of this package.

## 3. Pilot one capability, then expand

- LearnRepo must separately review the SCS source, license and dependencies (including bundled fonts), security, resource bounds, benchmark, and architecture. Review source pin and package version before each update. Do not infer licensing from public visibility.
- Add a narrow LucyOS-controlled adapter in a reviewed feature branch. It should select only an allowlisted script (no shell, user-supplied flags or arbitrary code), resolve approved input artifacts, validate all nested file references and symlinks against a company-specific input sandbox, run with a private per-job output directory, an isolated Python environment and blocked network. No credentials in its environment. Set bounded timeout, CPU, memory and file size; capture redacted evidence.
- Reject missing data, invalid scope, unexpected file access, stale tax references and any request beyond draft mode. Never treat output generated by a builder as verified simply because the exit code was zero.
- Retain job source revision, input/output artifact IDs and digests, policy decision, reviewer and result in LucyOS. Retry the SAME event key by reusing verified results or an isolated scratch attempt; never allocate invoice numbers twice or silently regenerate an approved artifact.
- Use LucyOS native architecture review and lifecycle gates, installed-disabled and tested first. Owner separately authorizes activation. Start with a synthetic schedule draft, then a real scoped schedule; only later add site reports, billing and tax working papers.
- Disable through LucyOS if unsafe/drifting, stop pending schedules/tasks through native control, revoke adapter access and keep evidence. Remove staged catalog manifests through a reviewed commit if no longer needed. Removing files does not automatically delete previously synchronized registry rows.

## Company isolation and data

Runtime records live outside Git in LucyOS-controlled private storage. Use an opaque legal-entity company ID, explicit jurisdiction and project ID (required for project recipes). A GST registration ID/profile/snapshot is an additional mandatory finance scope; multiple registrations must never share counters or registers. Bind every artifact to the legal company and project where applicable, verify scope before use and deny cross-company access. Store logo, bank details, client documents, drawings, rates, payment evidence and tax files as private artifact references, not in source code, workflow IDs, prompts or manifests. Use local models by default for confidential content; no cloud fallback without LucyOS data policy and owner approval. Company timezone, currency, region and legal requirements come from verified company configuration, not a hard-coded global default.

## How to add a skill

1. Reuse an existing SOP, builder and house design tokens. If you need a new skill, add a single `.claude/skills/<name>/SKILL.md`, script and synthetic examples as appropriate.
2. Add one unique catalog entry with a stable ID, owner role, scoped action, reviewed input/output contract, risk/data classes and related native capabilities. Add/extend an agent only when needed.
3. Add a disabled workflow recipe if useful; validate, test, bump package version and regenerate candidates with a pinned commit.
4. Keep pending work in the roadmap, not the active catalog. Enable only through LucyOS.

## Standalone peer coordination migration

The local `scs_design.coord` mailbox is only for advisory development coordination before LucyOS is attached. Once LucyOS owns a task, use its native `lucy-envelope/1` transport, canonical task claims, review receipts and dispute triage. Do not operate duplicate leases or approval authorities. See [AI coordination](AI_COORDINATION.md) for the mapping and boundary.
