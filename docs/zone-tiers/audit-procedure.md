# Consumer audit procedure

This operationalizes intention 14, steps 1-2: given read access to a candidate
consumer repo, how to produce one filled record of `roster.template.json`
without guesswork. It assumes the rubric and placement rules already defined
in `README.md`. It does not replace the roster - it is the checklist to run
against each repo once the roster's project list exists (see NEEDS DAVID in
the dated next-steps note).

## Per-consumer checklist

1. **Confirm usage.** Search dependency manifests (`requirements.txt`,
   `pyproject.toml`, `Pipfile`, `poetry.lock`, or a JS `package.json` if the
   consumer wraps TESSRYX from another language) and source files for
   `tessryx`. No hit anywhere → `coupling_depth: L0`, `zone: none`, stop.

2. **Determine imported surface.**
   - Only top-level `import tessryx` / `from tessryx import <public name>` →
     candidate `L1`.
   - The same, plus use of one documented domain pack (a submodule the
     TESSRYX v1.0.0 docs list as a public domain pack, not an internal
     module) → candidate `L2`.
   - Any `from tessryx.<internal submodule> import ...` where the submodule
     is not a documented public domain pack, or any monkeypatching of
     `tessryx` internals (`setattr(tessryx...`, `mock.patch("tessryx....`,
     reassigning attributes on an imported `tessryx` module) → candidate
     `L3`.
   - A vendored copy of TESSRYX source living inside the consumer's own tree
     (a `tessryx/` or `_vendor/tessryx` directory of source rather than an
     installed dependency) → `L4`.

3. **Determine storage mode.**
   - Calls go only through the public facade's documented bitemporal methods
     (per the TESSRYX v1.0.0 API reference - not reproduced here, since no
     TESSRYX code or API doc lives in this repo; cross-reference the
     published package's own docs) → `bitemporal API`.
   - The consumer instead queries or writes TESSRYX's storage tables/schema
     directly (raw SQL, a shared ORM model, or a shared database connection
     string pointed at TESSRYX's own store) → `direct schema access`.
   - No storage interaction at all → `none`.

4. **Record the current pin.** Read the manifest entry for `tessryx`: exact
   version (`==x.y.z`), a range, a git SHA/branch, or `none` if vendored with
   no manifest entry at all.

5. **Check regulatory status.** Confirm whether the consumer is regulated,
   audited, or government-facing. This alone forces Zone 3 regardless of the
   coupling depth found in steps 2-3 (placement rule 1 in `README.md`).

6. **Classify.** Take the highest coupling level triggered by steps 2-3 (an
   L3 signal anywhere in the codebase outranks an L1 signal found elsewhere
   in the same codebase), then apply the placement rules in `README.md` to
   get `zone2`, `zone3`, or `none`. L3/L4 consumers headed for Zone 2 get
   `blocked_on_migration: true` until migration work is scheduled.

7. **Fill the record.** Write the `roster.template.json` fields directly
   from steps 1-6: `project`, `repo`, `zone`, `coupling_depth`,
   `imported_surface`, `storage_mode`, `current_version`, `migration_needed`,
   `blocked_on_migration`, `owner`, `notes`.

## Candidate roster seed (unconfirmed)

During this run, a filesystem scan for paths containing `tessryx` (path
names only - no file contents were opened, per this run's restriction to
its own worktree) surfaced these candidate locations. They are leads, not a
roster: paths, not contents, and not confirmed against this checklist.

- `ping/tools/tessryx` (seen under two separate mount points - likely one
  project visible twice, not two consumers)
- `Projects/Consensus` - `src/tessryx` and `dist/tessryx` both exist, which
  is consistent with either a normal installed dependency reflected in a
  build output, or a vendored copy; steps 1-2 above would resolve which.
- `Projects/TESSRYX` itself (`src/tessryx`) - almost certainly the engine's
  own working checkout, i.e. Zone 1, out of scope per `README.md`, not a
  consumer.
- `Projects/Tranche/engine/tessryx` - the `engine/` path segment suggests a
  core-integration consumer, i.e. an `L3` candidate, but this is a guess
  from the path alone and needs the checklist run against it to confirm.

This list is almost certainly incomplete relative to the ~11-12 consumers
the intention describes, and every entry on it is unverified. It exists so
David can correct or confirm it cheaply instead of producing the full list
from nothing.
