# ADR-0011: Evidence integrity — attribution, input manifests, seals and append-only verdicts

- **Status:** Accepted (implemented; advisory, nothing enforced)
- **Date:** 2026-12-17
- **Related:** ADR-0008 (engine v3 evidence levels), ADR-0009 (runtime runner evidence intake), ADR-0010 (inventory),
  verdict_reviews (append-only human review)

## Context

A verdict is only as trustworthy as two things: whether the evidence it cites really belongs to the code being
verified, and whether the stored verdict is still what the engine concluded. An audit of both found the following.

**Already sound, and left unchanged.** Runtime-runner evidence intake (`runtime_evidence.py`):
- same commit only;
- authorization re-checked at load time against live, same-workspace test targets;
- an observation's artifact must be a hash the API itself recorded for that job;
- a pass without an artifact never counts.

Citations are re-validated against the snapshot (`provenance.check_citations`), and the AI cannot issue a verdict.

**Defects found:**

1. **Executed results were attributed by test name only.** `tests_analysis` built `{run.name: run}`. A passing
   `test_list` from any file, including one that does not exist in the repository, made every `test_list` case
   "executed and passed". That can raise a requirement to `executed_test`, the level security-critical requirements
   need before `verified`. When two results shared a name, the last one silently won.
2. **Flaky results were hidden.** The runner loader kept "the latest finished job's outcome" per test. A test that
   failed in one job and passed in a rerun on the same commit counted as passing. A rerun of the same code is not a
   fix.
3. **A stored verdict did not record what it was computed from.** Only the snapshot digest was stored. The executed
   results, the runtime evidence, the requirement text and the engine code were not, so two verdicts could not be
   shown to rest on the same inputs.
4. **Stored verdicts could be rewritten in place.** No application code updates `requirement_verifications` or
   `verification_shadow_results`, but nothing in the database prevented it. An edited verdict was indistinguishable
   from an original.

## Decision

### Attribution (`tests_analysis.attribute_runs`)

An executed result is evidence for **exactly one** test case:
- **Name:** pytest parameters (`test_x[a]`) and `file::` / `Class::` prefixes are removed before matching.
- **File:** when the result names a file, the case's file must match by whole path segments. The result can name it
  as a relative path, an absolute CI path, a `file::test` id, or a JUnit classname (`tests.test_coupons`,
  `tests.test_coupons.TestX`, `com.acme.CouponTest`).
- **Nothing in this repository:** a result naming a file or module that is not here credits nothing.
- **Suite titles:** a "path" that is clearly not one (it contains whitespace, as jest suite titles do) falls back to
  the name, but only when the name is unique.
- **Several matches:** a result that fits more than one case credits none of them. A verdict limitation says how
  many results were set aside.
- **Mixed outcomes:** the results for one case are combined. Any failure fails the case. Passed **and** failed on the
  same commit is `flaky`, which never counts as passing: the criterion falls back to `test` level, with a gap and a
  limitation naming the test.

The runner loader now keeps every distinct outcome, so flakiness reaches the engine instead of being overwritten.

### Input manifest (`integrity.inputs_manifest`, stored as `inputs` on every v3 verdict)

The manifest holds hashes and identifiers, never customer content:
- engine version and a SHA-256 of the engine's own source files;
- SHA-256 of the requirement text;
- commit, snapshot-manifest digest and completeness;
- SHA-256 of the diff;
- count, sources and SHA-256 of the executed results (independent of order);
- for each runtime observation: method, result, authorization, artifact hash and criterion, with the **target host
  only** (URLs can carry tokens).

Equal manifests mean the same inputs were judged by the same code.

### Seal (`integrity.seal` / `verify_seal`, stored as `integrity` on every v3 verdict)

`Verdict.to_dict()` is the one place both the primary and the shadow paths serialise a v3 verdict. It seals the
canonical JSON (sorted keys, compact, UTF-8) of everything except the seal itself.

- **With a key:** HMAC-SHA256 when `VERIFICATION_SEAL_KEY` is set. The seal records a key id, never the key.
- **Without a key:** plain SHA-256, recorded as `keyed: false`. It detects edits, not a forger who recomputes it, and
  the result says so.
- **Verification** returns `valid`, `tampered`, `unsealed` or `unverifiable`. `unverifiable` covers a keyed seal
  checked without the key or with a different (rotated) key. It also covers an **unkeyed seal while a key is
  configured**: otherwise a forger could edit a verdict and re-seal it unkeyed. That downgrade was caught by the
  tests while this was built.
- The seal survives the JSON round trip through the database; a test checks this.

`app/verification/seal_audit.py` and `scripts/verify_verdict_seals.py [--workspace <id>]` re-check every stored v3
verdict, read-only. The script exits 1 if any is `tampered`. v1/v2 and manual verdicts are counted as `not_v3`, not
as failures. The audit filters by workspace.

### Append-only verdict tables (migration `f3a9c1e7b254`)

`BEFORE UPDATE` triggers reject any change to `requirement_verifications` and `verification_shadow_results`, the same
pattern as `verdict_reviews`. DELETE is still allowed (project removal cascades, and workspace erasure must remove
everything). There is one exception, for the update Postgres itself issues: when a primary verification is deleted,
the shadow row's `primary_verification_id` is set to NULL (`ON DELETE SET NULL`). The trigger allows exactly that
change, and nothing else, by comparing the row with that column removed.

## Evidence

- `tests/test_evidence_integrity.py`, 15 tests:
  - a result from another file is not evidence;
  - classname and absolute-path forms still count;
  - flaky cases, parameter combinations and ambiguity across files;
  - suite-title fallback;
  - segment-exact path matching;
  - the manifest leaks no customer content (diff, file text, requirement title, URL token) and changes only with the
    evidence;
  - seal edits detected after a JSON round trip;
  - keyed seals: forging without the key, rotation, and the downgrade attempt;
  - database UPDATE refused;
  - SET NULL on primary deletion still works;
  - the seal audit counts valid, tampered and unsealed rows per workspace.
- Migration applied, rolled back and re-applied on the test database.
- **Verdict-neutral on the corpora.** Development and legacy benchmark verdicts and evidence levels are identical to
  the committed baselines (0 changed). Fault injection still gives 0 verified. All 13 executed results in the
  development corpus carry a file path and are still credited to the same cases. This is a check that the change did
  not move the corpus, not a measure of accuracy.
- Full suite 716 passed; mypy and the CI ruff gates are clean.

## Limits

- **Key access.** A keyed seal stops a forger who can write the database but does not have the key. Anyone with
  both the key and write access to the database can still forge a verdict. Anyone with superuser access can drop the
  triggers. Keep the key in the deployment secret store, separate from `JWT_SECRET` and away from database
  credentials. External anchoring (e.g. periodically publishing a digest of all seals) is not done.
- **Earlier verdicts.** Verdicts written before this change are `unsealed`. They cannot be retroactively proven
  unedited.
- **Who ran the tests.** Attribution establishes which test a result belongs to, not that the result is genuine.
  Results from customer CI are trusted as reported, at their source label (`ci`). Results from the runner are only as
  genuine as the runner's attestation (ADR-0009), and the fleet is not provisioned.
- **Snapshot content.** The manifest records the snapshot by digest; its content is not retained. A replay of a
  stored verdict is only possible while the commit is still readable from GitHub.

## Rollback

Every piece reverts on its own:
- **Database guard:** `alembic downgrade e7c3b5a9d214` drops the triggers.
- **Seal and manifest:** removing the field and the seal call in `model.py` and `pipeline.py` stops sealing. Stored
  seals are inert JSON.
- **Attribution:** reverting `attribute_runs` restores name-only matching. Doing so brings back defect 1.
