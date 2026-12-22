# TESSRYX zone formalization

This note defines the two consumption zones the TESSRYX v1.0.0 rebuild is meant to serve, the rubric used to place a consumer in one of them, and the acceptance gate a consumer must clear to reach Zone 3. It is the reusable frame for the roster work in intention 14; the roster itself is filled in as each consumer is inspected.

## Zones

| Zone | Audience | Distribution | Allowed coupling |
| --- | --- | --- | --- |
| Zone 2 - commercial tier | Ordinary portfolio products, internal tools, client work | `pip install tessryx==<version>` from the published package | Public facade, at most one domain pack, bitemporal storage only through the public API |
| Zone 3 - high-stakes / govt | Regulated, audited or government-grade deployments | Private fork of the v1.0.0 tag, pinned by commit SHA, shipped from its own private repo | Fork may carry hardening patches, but must pass the full YUMA acceptance suite |

Zone 1 is the TESSRYX core itself and is out of scope here.

## Coupling-depth rubric

Assign one level per consumer. The level drives whether the consumer can be a plain Zone 2 dependency or needs migration first.

- **L0 - none.** The project does not import TESSRYX. Listed only for completeness.
- **L1 - surface consumer.** Imports only the public facade (`import tessryx` / `from tessryx import ...`), no private modules, no direct storage access. Cheapest to keep current.
- **L2 - facade plus domain pack.** Uses the facade and one documented domain pack. Storage reads and writes go through the bitemporal API. Still a normal pip consumer.
- **L3 - tight core integration.** Imports internal modules, monkeypatches internals, reaches into the storage schema directly, or vendors a copy of the source. Must be migrated to the facade before it can pin a Zone 2 release.
- **L4 - fork.** Carries its own patched copy. Either fold the patch upstream or move it under the Zone 3 fork process.

## Tiering matrix

For each consumer record: project, repo path, current coupling depth, imported surface, storage mode, current TESSRYX version, target zone, migration work, and owner. The machine-readable shape lives in `roster.template.json`. The step-by-step procedure for producing one record from a consumer's repo lives in `audit-procedure.md`; `zone_audit.py` is its executable form (scan a checkout to a candidate record, validate a finished roster, enforce the pin policy). Placement rule:

1. Regulated, audited or government-facing use is Zone 3 regardless of coupling depth.
2. Everything else is Zone 2. L3 and L4 consumers stay in Zone 2 only after migration work is scheduled; until then they are flagged `blocked_on_migration` and keep their current pin.
3. A consumer with no TESSRYX usage is L0 and stays out of both zones.

## Zone 2 packaging policy

- Zone 2 consumers depend on the published package with an exact pin in production: `tessryx==1.0.0`. No ranges in production requirements.
- Dev and CI may float to the next minor (`tessryx>=1.0.0,<1.1`) to catch breakage early, but the deploy pin stays exact.
- Pin changes are their own commit with the upgrade note, never bundled with feature work.
- A consumer may not import private modules. If it needs one, that need is an upstream facade gap to file against TESSRYX, not a local workaround.

### Packaging (implemented in this repo)

The package itself is a PEP 621 project in `pyproject.toml`:

- `[project] name = "tessryx"` and `version = "1.0.0"` (the exact Zone 2 pin string is `tessryx==1.0.0`).
- The version also lives in `tessryx/version.py` as `__version__` and `ZONE2_PIN`, re-exported from `tessryx`.
- `tessryx/release.py` is the executable release contract. `python3 -m tessryx.release` (or `--json`) prints the name, version, exact Zone 2 pin, `requires-python` and public surface, and exits non-zero if `pyproject.toml`, `tessryx.version.__version__` and the Zone 2 baseline disagree, or if a frozen v1 facade name is missing.
- `tests/test_tessryx_release.py` ties `pyproject.toml`, `tessryx.version`, `zone_audit.BASELINE` and `roster.template.json`'s `tessryx_baseline` to the same `1.0.0`, so a version bump in one place without the others fails CI.

## Zone 3 fork policy

- Separate private repo, created from the `v1.0.0` tag, with `upstream` pointing at the public TESSRYX repo.
- Hardening patches live as discrete commits on a `hardening` branch; rebases onto new upstream tags are explicit, recorded commits.
- Deployments pin the fork by commit SHA, not a floating branch.
- The fork release is blocked until the YUMA test suite passes against that exact SHA.
- Each release carries: reproducible build instructions, an SBOM, and a signed tag.

### YUMA acceptance gate

A Zone 3 candidate SHA is accepted only when all of the following hold:

1. Full YUMA suite passes against the candidate SHA, with the run's report attached to the release.
2. Provenance and blast-radius behaviour is unchanged from the v1.0.0 baseline unless a hardening patch explicitly targets it, and that patch is called out in the release note.
3. Bitemporal storage round-trips and migration tests pass.
4. The public facade is byte-for-byte compatible with v1.0.0; hardening must not remove or rename public API.
5. No new outbound network dependency is introduced by a hardening patch.

Any failed item blocks the release; the fork is not published.

## What this note does not do

It does not name the consumers, because the roster was not recorded in this repo and the run that produced this note could not read the other checkouts. That roster is the next step, and it needs the authoritative list from David before it can be filled in. `audit-procedure.md` lists a few unconfirmed candidate paths noticed on the filesystem as a seed for that list, but it is not the roster either.

## Executable audit

`zone_audit.py` (stdlib only) runs the mechanical part of `audit-procedure.md` steps 1-4 and 6 against one checkout:

```bash
python3 docs/zone-tiers/zone_audit.py <consumer-root> \
    --project name --repo org/name --owner David --commercial
python3 docs/zone-tiers/zone_audit.py <consumer-root> --regulated   # forces Zone 3
python3 docs/zone-tiers/zone_audit.py --validate roster.json        # roster + placement rules
python3 docs/zone-tiers/zone_audit.py <consumer-root> --validate roster.json
```

It emits a candidate record plus `evidence` and `review_flags`. It refuses to guess regulatory status: without `--commercial` or `--regulated` the candidate zone is `unclassified`, so a regulated consumer cannot be silently placed in Zone 2. `--validate` enforces the placement rules above and, when a root is supplied, the Zone 2 pin policy (exact `tessryx==1.0.0` in production; `--allow-dev-float` permits the `>=1.0.0,<1.1` dev/CI float). Tests: `python3 -m unittest tests.test_zone_audit`.
