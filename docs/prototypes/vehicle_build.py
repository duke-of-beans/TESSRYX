"""'vehicle-build' domain pack: part nodes + constraint edges for a scooter-to-e-moped BOM.

Run: python3 docs/prototypes/vehicle_build.py   (demo: one good BOM, one bad BOM)
Stdlib only. Generic part values, not real SKUs.
"""

# Pack = node types (required attrs) + constraint edges (a, b, kind, check(a, b) -> problem or None).
NODES = {
    "battery": ["nominal_v", "full_v", "max_discharge_a"],
    "controller": ["min_v", "max_v", "max_a", "throttle_v"],
    "motor": ["nominal_v", "max_a", "max_w"],
    "throttle": ["signal_v"],
    "charger": ["full_v"],
}


def _v_in_range(bat, ctl):
    if not ctl["min_v"] <= bat["nominal_v"] <= ctl["max_v"]:
        return f"battery {bat['nominal_v']}V outside controller range {ctl['min_v']}-{ctl['max_v']}V"


def _eq(a, ka, b, kb, what):
    if a[ka] != b[kb]:
        return f"{what}: {a[ka]}V vs {b[kb]}V"


def _le(a, ka, b, kb, what, unit):
    if a[ka] > b[kb]:
        return f"{what}: {a[ka]}{unit} exceeds {b[kb]}{unit}"


EDGES = [
    ("battery", "controller", "voltage match", _v_in_range),
    ("battery", "motor", "voltage match", lambda b, m: _eq(b, "nominal_v", m, "nominal_v", "battery vs motor")),
    ("battery", "charger", "voltage match", lambda b, c: _eq(b, "full_v", c, "full_v", "pack full-charge vs charger")),
    ("controller", "throttle", "voltage match", lambda c, t: _eq(c, "throttle_v", t, "signal_v", "controller throttle supply vs throttle signal")),
    ("controller", "battery", "current limit", lambda c, b: _le(c, "max_a", b, "max_discharge_a", "controller draw vs battery max discharge", "A")),
    ("controller", "motor", "current limit", lambda c, m: _le(c, "max_a", m, "max_a", "controller output vs motor max current", "A")),
    # power = battery V x controller amps; shortcut: ignores efficiency and duty cycle, upgrade with a motor curve.
    ("controller", "motor", "power rating", lambda c, m: None),  # replaced by check() below (needs battery V)
]


def check(bom):
    """bom: {part_type: {attr: value}}. Returns list of (kind, a, b, problem)."""
    problems = []
    for t, attrs in NODES.items():
        if t not in bom:
            problems.append(("missing part", t, t, f"no {t} in BOM"))
            continue
        for k in attrs:
            if k not in bom[t]:
                problems.append(("missing attr", t, t, f"{t}.{k} not set"))
    if problems:
        return problems
    for a, b, kind, fn in EDGES:
        if kind == "power rating":
            watts = bom["battery"]["nominal_v"] * bom["controller"]["max_a"]
            msg = f"peak {watts}W exceeds motor max {bom['motor']['max_w']}W" if watts > bom["motor"]["max_w"] else None
        else:
            msg = fn(bom[a], bom[b])
        if msg:
            problems.append((kind, a, b, msg))
    return problems


GOOD = {
    "battery": {"nominal_v": 48, "full_v": 54.6, "max_discharge_a": 40},
    "controller": {"min_v": 36, "max_v": 60, "max_a": 30, "throttle_v": 5},
    "motor": {"nominal_v": 48, "max_a": 35, "max_w": 1500},
    "throttle": {"signal_v": 5},
    "charger": {"full_v": 54.6},
}

# Common scooter-conversion mistakes: 60V pack on a 48V motor, charger for a 36V pack, 12V throttle.
BAD = {
    "battery": {"nominal_v": 60, "full_v": 67.2, "max_discharge_a": 25},
    "controller": {"min_v": 36, "max_v": 60, "max_a": 40, "throttle_v": 5},
    "motor": {"nominal_v": 48, "max_a": 35, "max_w": 1500},
    "throttle": {"signal_v": 12},
    "charger": {"full_v": 42},
}


def main():
    for name, bom in (("GOOD", GOOD), ("BAD", BAD)):
        found = check(bom)
        print(f"{name} BOM: {len(found)} mismatch(es)")
        for kind, a, b, msg in found:
            print(f"  [{kind}] {a} -> {b}: {msg}")


if __name__ == "__main__":
    main()
