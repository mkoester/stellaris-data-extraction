"""Extraction: zones (district specialisations, 4.x) and the zone slots districts offer.

A zone's definition is mostly inline scripts (`zones/shared_*`, `jobs/zone_*_add`), so each is
expanded first; then its effects, cost and building rules are read off the merged body. Jobs and
housing come per district level from `triggered_district_planet_modifier` blocks, one per planet
kind (planet, habitat, ecumenopolis-like, ring world) and empire kind, which are kept apart:
the planner picks the rows for its planet and empire."""

from pathlib import Path
import json
import re
from .buildings import _building_resources, _write_build_time, _write_variants, resource_variants, script_loader
from .clausewitz import IfBlock, parse_file
from .localisation import _clean_loc
from .modifiers import _write_modifier_label
from .politics import expand_inline
from .traditions import dumps
from .triggers import _scripted_trigger_index, empire_trigger
from .values import _as_blocks, _resolve_var
from .writer import Writer

# Planet-kind checks of a modifier block's `potential` → the kind it is for. All three `= no`
# is a plain planet; none of them, any kind.
_PLANET_LEAVES = {
    'planet_is_habitat_equivalent': 'habitat',
    'planet_is_ecu_equivalent': 'ecumenopolis',
    'planet_is_ring_world_equivalent': 'ring_world',
}

# (field, scope, per district level)
_MOD_FIELDS = (
    ('planet_modifier', 'planet', 0),
    ('district_planet_modifier', 'planet', 1),
    ('triggered_planet_modifier', 'planet', 0),
    ('triggered_district_planet_modifier', 'planet', 1),
    ('country_modifier', 'country', 0),
    ('district_country_modifier', 'country', 1),
    ('triggered_country_modifier', 'country', 0),
    ('triggered_district_country_modifier', 'country', 1),
)
_MOD_SKIP = frozenset({'potential', 'mult', 'modifier', 'custom_tooltip'})


def _merge(a: dict, b: dict) -> dict:
    """Two parsed bodies as one, a key in both promoted to a list (the parser's own rule)."""
    out = dict(a)
    for k, v in b.items():
        if k in out:
            out[k] = [*_as_blocks_any(out[k]), *_as_blocks_any(v)]
        else:
            out[k] = v
    return out


def _as_blocks_any(v) -> list:
    return v if isinstance(v, list) else [v]


def expand_zone(zdef: dict, load, depth: int = 0) -> dict:
    """A zone's body with its top-level inline scripts merged in, recursively, `$PARAM$`s filled
    (`zones/shared_industrial_zone` → `jobs/zone_foundry_add`). `resources.inline_script` is left
    for `_building_resources`."""
    body = {k: v for k, v in zdef.items() if k != 'inline_script'}
    if depth > 8:
        return body
    for ref in _as_blocks(zdef.get('inline_script')):
        name = ref.get('script')
        text = load(name.strip('"')) if isinstance(name, str) else None
        if not text:
            continue
        sub = expand_inline(text, {k: str(v).strip('"') for k, v in ref.items() if k != 'script'})
        body = _merge(body, expand_zone(sub, load, depth + 1))
    return body


def planet_kind(potential) -> tuple[str | None, dict | None]:
    """A modifier block's `potential` → (planet kind, the rest of it). Kind: 'planet' (all three
    planet-kind checks `= no`), 'habitat' / 'ecumenopolis' / 'ring_world' (its check `= yes`), or
    None (no such check). `exists = owner` goes too: true wherever a zone is built."""
    if not isinstance(potential, dict):
        return None, None
    rest = {k: v for k, v in potential.items()
            if k not in _PLANET_LEAVES and not (k == 'exists' and v == 'owner')}
    yes = [kind for leaf, kind in _PLANET_LEAVES.items() if potential.get(leaf) == 'yes']
    if yes:
        return yes[0], rest or None
    if all(potential.get(leaf) == 'no' for leaf in _PLANET_LEAVES):
        return 'planet', rest or None
    return None, rest or None


def _script_value_cases(ref: str, values: dict[str, dict], dlc, variables
                        ) -> tuple[float, list[tuple[float, dict]]] | None:
    """`owner.value:<name>` or `owner.value:<name>|P|v|` → (its default, [(value, condition)]):
    the shapes the 4.6 zones use — `base`, `add = value:<other>`, a top-level `mult` (a number or
    a `$P$`), and `modifier = { add = n <condition> }` blocks. A case holds when its condition does
    (the first that does wins). None for anything else."""
    m = re.fullmatch(r'(?:owner\.)?value:(\w+)((?:\|\w+\|[^|]*)*)\|?', ref)
    if not m or m.group(1) not in values:
        return None
    parts = m.group(2).strip('|').split('|') if m.group(2) else []
    params = dict(zip(parts[0::2], parts[1::2]))
    sv = values[m.group(1)]

    def num(v) -> float | None:
        s = str(v).strip()
        for k, p in params.items():
            s = s.replace(f'${k}$', p)
        return _resolve_var(s, variables)

    base = num(sv.get('base', 0))
    if base is None:
        return None
    cases: list[tuple[float, dict]] = []
    for add in _as_blocks_any(sv.get('add')) if 'add' in sv else []:
        sub = _script_value_cases(str(add), values, dlc, variables)
        n = None if sub else num(add)
        if sub:
            cases = [(base + v, c) for v, c in sub[1]] + cases
            base += sub[0]
        elif n is not None:
            base += n
            cases = [(v + n, c) for v, c in cases]
        else:
            return None
    for mod in _as_blocks(sv.get('modifier')):
        n = num(mod.get('add'))
        cond = empire_trigger({k: v for k, v in mod.items() if k != 'add'}, dlc, variables)
        if n is None or cond is None or set(mod) & {'mult', 'factor'}:
            return None
        cases.append((base + n, cond))
    mult = num(sv['mult']) if 'mult' in sv else 1.0
    if mult is None:
        return None
    return base * mult, [(v * mult, c) for v, c in cases]


def zone_modifiers(body: dict, variables: dict[str, float], values: dict[str, dict], dlc
                   ) -> list[tuple]:
    """A zone's effects → [(scope, per_district, key, value, planet, condition_json, cases_json,
    mult_text)] in file order. `value` is the amount times the block's numeric `mult`s and a
    script-value `mult`'s default; `cases_json` the values it takes instead when a condition holds
    (Void Dwellers' ×1.5 on habitats); `mult_text` a `mult` that could not be read."""
    rows: list[tuple] = []
    for field, scope, per_district in _MOD_FIELDS:
        for block in _as_blocks(body.get(field)):
            planet, rest = planet_kind(block.get('potential'))
            cond = dumps(empire_trigger(rest, dlc, variables)) if rest else None
            factor, cases, mult_text = 1.0, None, None
            for raw in _as_blocks_any(block['mult']) if 'mult' in block else []:
                n = _resolve_var(raw, variables)
                sv = None if n is not None else _script_value_cases(str(raw), values, dlc, variables)
                if n is not None:
                    factor *= n
                elif sv is not None and cases is None:
                    factor *= sv[0]
                    cases = [(v / sv[0] if sv[0] else 0, c) for v, c in sv[1]]  # relative to the default
                else:
                    mult_text = str(raw)
            inner = block.get('modifier') if isinstance(block.get('modifier'), dict) else {}
            for key, raw in [*block.items(), *inner.items()]:
                if key in _MOD_SKIP:
                    continue
                amt = _resolve_var(raw, variables)
                if amt is None:
                    continue
                value = round(amt * factor, 6)
                cj = json.dumps([{'if': c, 'value': round(value * r, 6)} for r, c in cases],
                                separators=(',', ':')) if cases else None
                rows.append((scope, per_district, key, value, planet, cond, cj, mult_text))
    return rows


def _names(v) -> list[str]:
    """A block of bare names (`zone_sets = { urban habitat_urban }`) → the names."""
    if isinstance(v, list):
        return [str(x).strip('"') for x in v if isinstance(x, str)]
    if isinstance(v, str):
        return [v.strip('"')]
    if isinstance(v, dict):
        return list(v)
    return []


def building_sets(body: dict, dlc, variables) -> dict | None:
    """The buildings a zone takes: {"include", "exclude", "buildings", "excluded_buildings",
    "triggered": [{"if", …the same lists}]}, empty lists dropped; None when it names none."""
    def lists(b: dict) -> dict:
        out = {'include': _names(b.get('included_building_sets')),
               'exclude': _names(b.get('excluded_building_sets')),
               'buildings': _names(b.get('included_buildings')),
               'excluded_buildings': _names(b.get('excluded_buildings'))}
        return {k: sorted(dict.fromkeys(v)) for k, v in out.items() if v}
    out = lists(body)
    triggered = []
    for t in _as_blocks(body.get('triggered_buildings')):
        entry = lists(t)
        if entry:
            triggered.append({'if': empire_trigger(t.get('trigger'), dlc, variables), **entry})
    if triggered:
        out['triggered'] = triggered
    return out or None


def inline_param_triggers(node, idx: dict[str, dict]):
    """A trigger with its parameterised scripted triggers written out: `has_tech_or_functional_civic
    = { TECH = tech_x }` → `AND = { OR = { has_technology = tech_x has_functional_civic = yes } }`.
    A plain scripted trigger (`= yes`) stays a leaf, as everywhere else; so does one the index
    lacks. Pure."""
    def subst(v, params: dict[str, str]):
        if isinstance(v, IfBlock):
            out = IfBlock({subst(k, params): subst(x, params) for k, x in v.items()})
            out.chain = [(k, subst(b, params)) for k, b in v.chain]
            return out
        if isinstance(v, dict):
            return {subst(k, params): subst(x, params) for k, x in v.items()}
        if isinstance(v, list):
            return [subst(x, params) for x in v]
        if isinstance(v, str):
            for k, p in params.items():
                v = v.replace(f'${k}$', p)
        return v

    if isinstance(node, list):
        return [inline_param_triggers(x, idx) for x in node]
    if not isinstance(node, dict):
        return node
    out: dict = IfBlock() if isinstance(node, IfBlock) else {}
    if isinstance(node, IfBlock):  # keep its else_if / else
        out.chain = [(k, inline_param_triggers(b, idx)) for k, b in node.chain]
    for k, v in node.items():
        if (isinstance(v, dict) and v and k in idx
                and all(re.fullmatch(r'[A-Z_]+', p) and isinstance(x, str) for p, x in v.items())):
            k, v = 'AND', subst(idx[k], {p: x.strip('"') for p, x in v.items()})
        v = inline_param_triggers(v, idx)
        out[k] = [*_as_blocks_any(out[k]), v] if k in out else v
    return out


def _script_values(install_dir: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in sorted((install_dir / 'common' / 'script_values').glob('*.txt')):
        try:
            data = parse_file(f)
        except Exception:
            continue
        out.update({k: v for k, v in data.items() if isinstance(v, dict) and not k.startswith('@')})
    return out


def extract_zones(install_dir: Path, zones: dict, zone_slots: dict, districts: dict,
                  loc: dict[str, str], scripted_vars: dict[str, float], inline_scripts_dir: Path,
                  dlc: dict[str, str], w: Writer, verbose: bool) -> None:
    """Zones → zone (name for the empire dashboard, details for the planner), zone_modifier,
    zone_resource (+ resource_variant, build_time); zone slots → zone_slot, district_zone_slot."""
    load = script_loader(inline_scripts_dir)
    values = _script_values(install_dir)
    idx = _scripted_trigger_index(install_dir)
    variables = dict(scripted_vars)
    order = 0
    labelled: set[str] = set()
    for key, zdef in zones.items():  # file order: the game's own grouping
        if key.startswith('@') or not isinstance(zdef, dict):
            continue
        body = expand_zone(zdef, load)
        raw_desc = loc.get(f'{key}_desc')
        desc = _clean_loc(raw_desc, loc, keep_newlines=True) if raw_desc else None
        tech = body.get('show_in_tech')
        tech = tech.strip('"') if isinstance(tech, str) else None
        max_b = _resolve_var(body.get('max_buildings'), variables) if 'max_buildings' in body else None
        sets = building_sets(body, dlc, variables)
        name = _clean_loc(loc[key], loc) if key in loc else None
        w.execute("INSERT OR REPLACE INTO zone (key, name, description, potential_json, unlock_json, tech, zone_sets_json, building_sets_json, max_buildings, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (key, name, desc,
                   dumps(empire_trigger(inline_param_triggers(body.get('potential'), idx), dlc, variables)),
                   dumps(empire_trigger(inline_param_triggers(_and_blocks(body.get('unlock')), idx), dlc, variables)),
                   tech,
                   json.dumps(_names(body.get('zone_sets'))),
                   json.dumps(sets, separators=(',', ':'), sort_keys=True) if sets else None,
                   int(max_b) if max_b is not None else None,
                   order))
        order += 1
        for m_order, (scope, per_district, mk, value, planet, cond, cases, mult_text) in enumerate(
                zone_modifiers(body, variables, values, dlc)):
            w.execute("INSERT INTO zone_modifier (zone_key, sort_order, scope, per_district, modifier_key, value, planet, condition_json, cases_json, mult_text) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (key, m_order, scope, per_district, mk, value, planet, cond, cases, mult_text))
            if not re.fullmatch(r'job_\w+_add', mk) and mk not in labelled:
                labelled.add(mk)
                _write_modifier_label(w, loc, mk)
        for kind, resource, amt in _building_resources(body, variables, load):
            w.execute("INSERT OR REPLACE INTO zone_resource (key, kind, resource, amount) VALUES (?, ?, ?, ?)",
                      (key, kind, resource, amt))
        _write_variants(w, 'zone_resource', key, resource_variants(body, variables, load, dlc))
        _write_build_time(w, key, body, variables)
    for s_order, (key, sdef) in enumerate((k, v) for k, v in zone_slots.items()
                                          if isinstance(v, dict) and not k.startswith('@')):
        start = sdef.get('start')
        w.execute("INSERT OR REPLACE INTO zone_slot (key, zone_sets_json, include_json, exclude_json, start_zone, potential_json, unlock_json, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                  (key, json.dumps(_names(sdef.get('included_zone_sets'))),
                   json.dumps(_names(sdef.get('include'))), json.dumps(_names(sdef.get('exclude'))),
                   start.strip('"') if isinstance(start, str) else None,
                   dumps(empire_trigger(inline_param_triggers(sdef.get('potential'), idx), dlc, variables)),
                   dumps(empire_trigger(inline_param_triggers(_and_blocks(sdef.get('unlock')), idx), dlc, variables)),
                   s_order))
    for dkey, ddef in districts.items():
        if dkey.startswith('@') or not isinstance(ddef, dict):
            continue
        for i, slot in enumerate(_names(ddef.get('zone_slots'))):
            w.execute("INSERT OR REPLACE INTO district_zone_slot (district_key, slot_key, sort_order) VALUES (?, ?, ?)",
                      (dkey, slot, i))
    w.commit()
    if verbose:
        print(f"  zones: {order}")


def _and_blocks(v) -> dict | None:
    """Several `unlock` blocks AND together (99_HOW_TO_ZONE.txt)."""
    blocks = _as_blocks(v)
    if not blocks:
        return None
    return blocks[0] if len(blocks) == 1 else {'AND': blocks}
