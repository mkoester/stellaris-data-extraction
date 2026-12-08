"""How a planet class is reached: terraforming (common/terraform → terraform_link), and the
decisions and megastructures whose effects create a planet of it or turn one into it
(→ planet_class_source). Origins that start on a class are `origin.starting_colony`."""

from pathlib import Path

from .clausewitz import IfBlock, parse_file
from .localisation import _clean_loc
from .traditions import dumps
from .triggers import normalize_trigger
from .values import _as_blocks, _resolve_modifier_float, _to_list
from .writer import Writer


def _pc(v) -> str | None:
    s = v.strip('"') if isinstance(v, str) else None
    return s if s and s.startswith('pc_') else None


def planet_classes_made(node, effects: dict[str, set[str]]) -> set[str]:
    """The planet classes an effect block creates (`create_planet` / `spawn_planet = { class = … }`)
    or turns a planet into (`change_pc = …`), directly or through a scripted effect it calls (`effects`:
    scripted effect → its classes; `spawn_habitat_effect` makes the habitat). Pure."""
    out: set[str] = set()
    if isinstance(node, list):
        for x in node:
            out |= planet_classes_made(x, effects)
        return out
    if not isinstance(node, dict):
        return out
    for k, v in node.items():
        if k == 'change_pc':
            out |= {c for c in map(_pc, _to_list(v)) if c}
        elif k in ('create_planet', 'spawn_planet'):
            out |= {c for b in _as_blocks(v) if (c := _pc(b.get('class')))}
        elif k in effects:
            out |= effects[k]
        if isinstance(v, (dict, list)):
            out |= planet_classes_made(v, effects)
        if isinstance(v, IfBlock):
            for _, b in v.chain:
                out |= planet_classes_made(b, effects)
    return out


def scripted_effect_classes(defs: dict) -> dict[str, set[str]]:
    """Scripted effect → the planet classes it makes, through effects it calls too (a few
    rounds: they nest a level or two). Pure."""
    out: dict[str, set[str]] = {}
    for _ in range(3):
        nxt = {k: planet_classes_made(d, out) for k, d in defs.items() if isinstance(d, dict)}
        nxt = {k: v for k, v in nxt.items() if v}
        if nxt == out:
            break
        out = nxt
    return out


def _merged(folder: Path) -> dict:
    merged: dict = {}
    for f in sorted(folder.glob('*.txt')) if folder.is_dir() else []:
        try:
            merged.update(parse_file(f))
        except Exception:
            continue
    return merged


def _file_vars(data: dict, scripted_vars: dict[str, float]) -> dict[str, float]:
    out = dict(scripted_vars)
    for k, v in data.items():
        if k.startswith('@') and (fv := _resolve_modifier_float(v)) is not None:
            out[k] = fv
    return out


def _value(v, variables: dict[str, float]) -> float | None:
    s = str(v).strip() if v is not None else ''
    return variables.get(s) if s.startswith('@') else _resolve_modifier_float(v)


def terraform_energy(link: dict, variables: dict[str, float]) -> float | None:
    """A terraform link's energy cost: `resources` passes it to terraform/triggered_costs as
    ENERGY_COST (4.6), or names it directly. Pure."""
    res = link.get('resources')
    if not isinstance(res, dict):
        return None
    for isc in _as_blocks(res.get('inline_script')):
        if 'ENERGY_COST' in isc:
            return _value(isc['ENERGY_COST'], variables)
    cost = res.get('cost')
    return _value(cost.get('energy'), variables) if isinstance(cost, dict) else None


def extract_planet_routes(install_dir: Path, loc: dict[str, str], scripted_vars: dict[str, float],
                          dlc_triggers: dict[str, str], w: Writer) -> None:
    common = install_dir / 'common'
    order = 0
    for f in sorted((common / 'terraform').glob('*.txt')):
        try:
            data = parse_file(f)
        except Exception:
            continue
        variables = _file_vars(data, scripted_vars)
        for link in _as_blocks(data.get('terraform_link')):
            if not (_pc(link.get('from')) and _pc(link.get('to'))):
                continue
            cond = normalize_trigger(link.get('condition'), dlc_triggers, variables)
            pot = normalize_trigger(link.get('potential'), dlc_triggers, variables)
            dur = _value(link.get('duration'), variables)
            w.execute("INSERT OR IGNORE INTO terraform_link (from_class, to_class, condition_json, potential_json, duration, energy_cost, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (_pc(link['from']), _pc(link['to']), dumps(cond), dumps(pot),
                       int(dur) if dur is not None else None, terraform_energy(link, variables),
                       order))
            order += 1

    effects = scripted_effect_classes(_merged(common / 'scripted_effects'))
    order = 0
    for kind, folder in (('decision', 'decisions'), ('megastructure', 'megastructures')):
        for key, d in _merged(common / folder).items():
            if not isinstance(d, dict):
                continue
            name = _clean_loc(loc[key], loc) if key in loc else None
            for pc in sorted(planet_classes_made(d, effects)):
                w.execute("INSERT OR IGNORE INTO planet_class_source (planet_class, kind, source_key, name, sort_order) VALUES (?, ?, ?, ?, ?)",
                          (pc, kind, key, name, order))
                order += 1
    w.commit()
