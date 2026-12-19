# Graphiti 1.0 vs TESSRYX v1.0.0 — public-API comparison

Research note for `wo-20261218-7db35089` (prototype for a pitch). Short version:
Graphiti 1.0.1 is worth copying at the **surface**; TESSRYX v1.0.0 is already
ahead at the **guarantees**. Graphiti's versioning policy does suit Zone 2
pinning, with one caveat about what semver actually promises.

## What was actually inspected

This worktree is docs only and the run has no network, so **neither package was
installed or imported**. The Graphiti side is taken from the work-order brief
(one search method; node and edge operations in their own namespaces; a semver
policy) plus Graphiti's well-known temporal-edge model (`valid_at` /
`invalid_at`). The TESSRYX side is taken from this repo's own
`docs/zone-tiers/README.md` and `docs/next-steps/*.md`. The counts below are
computed by `graphiti_vs_tessryx.py` from those documented facts, so they are
reproducible but not yet verified against the live packages.

A follow-up probe now exists for that last gap:
`graphiti_surface_probe.py` imports `graphiti` / `graphiti_core` when present and
reports the real version, top-level groups, and whether the 3-group and semver
claims hold. In this environment it reports `installed: false` (neither name is
importable, and `pip install` / network are unavailable), so the numbers above
are still brief-derived, not package-verified.

`graphiti_vs_tessryx_live.py` runs the comparison against the real importable
TESSRYX package instead of the documented table. The live run finds the v1 facade
advertises 1 flat group over 8 methods, `TESSRYX_FACADE_V2` advertises exactly
the 3 Graphiti groups (`search`, `nodes`, `edges`) and preserves all 8 v1
methods, and the v2 shape covers **3/3** of Graphiti's documented groups (v1
covers 0/3). The Graphiti half is still the brief because the package is absent.

## Side by side

| | Graphiti 1.0.1 | TESSRYX v1.0.0 |
|---|---|---|
| Public shape | 3 groups: `search`, `nodes`, `edges` | 1 flat `tessryx` facade (methods not enumerated in this repo) |
| Search | one entry point across the graph | not documented; storage goes through the public API |
| Temporal model | temporal edges (`valid_at` / `invalid_at`) + ingest time | bitemporal store: valid time **and** transaction time, as-of queries |
| Provenance | not a documented feature | provenance chain back to source |
| Blast radius | none (it is a store/search layer) | dependency graph answers what downstream must be re-checked |
| Versioning | SemVer, major = breaking | Zone 2 exact `==1.0.0` production pin, dev/CI float `<1.1`; Zone 3 SHA-pinned fork + YUMA gate |
| Stability promise | published public-API set | byte-for-byte facade compatibility (Zone 3) |

Overlap on the documented facts is exactly one capability: **temporal graph**.
That is the honest headline — this is not "temporal vs not-temporal", it is
"which temporal guarantees and which API shape".

## 5 concrete steals / gaps

1. **Steal: one unified `search()`.** Graphiti 1.0 collapsed searching into a
   single entry point that spans the whole graph. TESSRYX's facade does not
   document one. A single `search()` that fans out to entity and relationship
   stores and returns one ranked, mixed result is the cheapest surface win and
   the easiest thing to demo.
2. **Steal: separate node and edge namespaces.** Keeping node operations and
   edge operations in their own namespaces keeps the top level tiny and makes
   discoverability a namespace question instead of a docs problem. TESSRYX is a
   flat facade today.
3. **Steal: publish the stability boundary with the version.** Graphiti's semver
   policy only means something because *which* API is public is written down.
   TESSRYX has the pin policy but not an enumerated public set; naming it would
   make the existing `zone_audit.py` private-import check ("a consumer may not
   import private modules") mechanically exact.
4. **Steal: ship a migration guide + agent prompt at the major.** Graphiti did
   this at 1.0. TESSRYX already has it as a backlog item
   (`wo-20261210-aca3b1e5`, "Write TESSRYX a migration guide and agent prompt,
   as Graphiti just did") — copy the *shape*, not just the fact.
5. **Gap where TESSRYX is ahead: don't trade depth for a prettier surface.**
   Graphiti is a temporal graph store; it has no provenance chain or blast
   radius, and semver says nothing about storage schema or downstream behaviour.
   TESSRYX's provenance + blast radius and its Zone 2 exact pin / Zone 3
   SHA-pinned fork with the YUMA gate are the parts a regulated buyer cares
   about. Keep them; adopt only the surface ideas above.

(The scorecard also counts `public_facade`, `provenance`, `blast_radius`,
`zone_pinning` and `sha_fork_gate` as TESSRYX-ahead — 5 capability tags — and
the 4 surface steals above. Items 1-4 are the actionable steals; item 5 is the
gap to defend.)

## Does Graphiti's versioning policy suit Zone 2 pinning?

**Yes, at the API layer.** Zone 2 wants an exact production pin plus a bounded
dev/CI float. SemVer with a major-only breaking boundary is exactly that
guarantee: nothing in `1.x` breaks the public API, so `tessryx==1.0.0` in
production is safe and a dev float bounded by the next major is safe. Graphiti's
policy would actually allow a wider dev float (`<2.0`) than TESSRYX's `<1.1`;
TESSRYX's narrower float is simply more conservative.

**Caveat.** SemVer is a promise about the *public API*, not about storage
schema, migration, or behaviour. So copying Graphiti's policy does not replace
TESSRYX's existing byte-for-byte facade check or the bitemporal round-trip /
migration gates — those cover the part semver does not.

## Recommendation for the pitch

Adopt Graphiti's **surface**: one unified search, node/edge namespaces, and a
written-down public set tied to the version. Keep TESSRYX's **depth**: bitemporal
as-of storage, provenance, blast radius, and zone pinning. That is a clean
"steal the API, keep the guarantees" story.

## Reproduce the numbers

```bash
python3 docs/prototypes/graphiti_vs_tessryx.py --compare
python3 docs/prototypes/graphiti_vs_tessryx.py --json
python3 docs/prototypes/graphiti_vs_tessryx_live.py --json
python3 docs/prototypes/graphiti_surface_probe.py --json
python3 -m unittest tests.test_graphiti_vs_tessryx tests.test_graphiti_vs_tessryx_live tests.test_graphiti_surface_probe -v
```
