"""Extraction: astral actions (common/astral_actions) and astral rift types (common/astral_rifts),
for the empire dashboard's astral tab: what each action costs, how many completed rifts unlock it,
and which rift types exist."""

from pathlib import Path
import json
import re
import sys
from .clausewitz import parse_file
from .localisation import _clean_loc
from .traditions import dumps
from .triggers import _scripted_trigger_index, dlc_trigger_map, normalize_trigger
from .values import _as_blocks
from .writer import Writer


# ── Pure helpers ───────────────────────────────────────────────────────────────

# `multiplier = value:scaled_astral_action_cost|BASE|500|INCREASE|50|INCREASE_VARIABLE|x|MAX|1000|`
# (common/script_values/02_script_values_astral_planes.txt: min(MAX, BASE + INCREASE × x)).
# lateral_artifacting_cost wraps the same parameters and scales them by the triumph cooldown left.
_SCALED = re.compile(r'^value:(?P<value>[a-z_]+)\|(?P<args>.*)$')


def scaled_cost(multiplier) -> dict | None:
    """A cost's `multiplier` → {value, base, increase, variable, max[, base_days]} (the script
    value's parameters; `value` its name), or None when it is no such script value. Pure."""
    m = _SCALED.match(str(multiplier).strip('"')) if multiplier is not None else None
    if not m:
        return None
    parts = m.group('args').split('|')
    args = dict(zip(parts[0::2], parts[1::2]))

    def num(k):
        try:
            return float(args[k])
        except (KeyError, ValueError):
            return None
    if num('BASE') is None:
        return None
    out = {'value': m.group('value'), 'base': num('BASE'), 'increase': num('INCREASE') or 0.0,
           'variable': args.get('INCREASE_VARIABLE'), 'max': num('MAX')}
    if num('BASE_DAYS') is not None:  # lateral_artifacting_cost: × triumph days left / BASE_DAYS
        out['base_days'] = num('BASE_DAYS')
    return out


def _number(v, local: dict, variables: dict[str, float]) -> float | None:
    if isinstance(v, str) and v.startswith('@'):
        v = local.get(v, variables.get(v))
    try:
        return float(str(v))
    except (TypeError, ValueError):
        return None


def _variable_check(trigger) -> dict | None:
    """A cost's `trigger` that is only `check_variable = { which = x value <op> n }` →
    {variable, op, value} (Astral Siphon's three prices), else None. Pure."""
    from .clausewitz import Cmp
    if not isinstance(trigger, dict) or list(trigger) != ['check_variable']:
        return None
    c = trigger['check_variable']
    if not isinstance(c, dict) or not isinstance(c.get('which'), str):
        return None
    v = c.get('value')
    op, n = (v.op, v.value) if isinstance(v, Cmp) else ('=', v)
    try:
        return {'variable': c['which'], 'op': op, 'value': float(n)}
    except (TypeError, ValueError):
        return None


def action_costs(action: dict, local: dict, variables: dict[str, float],
                 dlc: dict[str, str] | None = None) -> list[dict]:
    """An astral action's `activation_cost`: one entry per `cost` block, {resources: {r: amount},
    scaled: scaled_cost() | null, when: {variable, op, value} for a variable check, else the
    normalised trigger, null without one}. Pure."""
    out = []
    for block in _as_blocks(action.get('activation_cost')):
        for cost in _as_blocks(block.get('cost')):
            resources = {}
            for k, v in cost.items():
                if k in ('multiplier', 'trigger'):
                    continue
                n = _number(v, local, variables)
                if n is not None:
                    resources[k] = n
            out.append({'resources': resources, 'scaled': scaled_cost(cost.get('multiplier')),
                        'when': _variable_check(cost.get('trigger'))
                        or normalize_trigger(cost.get('trigger'), dlc, variables)})
    return out


def _settled_only(weight) -> bool:
    """An event_weight with `factor = 0` under `is_nomadic = yes`: nomads never roll it. Pure."""
    for block in _as_blocks(weight):
        for mod in _as_blocks(block.get('modifier') if isinstance(block, dict) else None):
            if str(mod.get('factor')) in ('0', '0.0') and str(mod.get('is_nomadic')) == 'yes':
                return True
    return False


def rift_row(key: str, rift: dict) -> dict:
    """An astral rift type → its row fields. Pure."""
    flags = rift.get('flags')
    words = [str(f) for f in (flags if isinstance(flags, list) else [flags] if flags else [])]
    relic = next((words[i + 1] for i, f in enumerate(words[:-1]) if f == 'can_reward_relic'), None)
    return {'key': key, 'name_key': str(rift.get('name') or f'astral_rift_{key}'),
            'randomized': str(rift.get('randomized', 'yes')) != 'no',
            'settled_only': _settled_only(rift.get('event_weight')),
            'relic': relic, 'first_event': str(rift['event']) if rift.get('event') else None}


# ── Extraction ────────────────────────────────────────────────────────────────

def _text(loc: dict[str, str], key: str | None) -> str | None:
    raw = loc.get(key) if key else None
    return _clean_loc(raw, loc) if raw else None


def _files(d: Path) -> list[Path]:
    if not d.is_dir():
        print(f"  WARNING: {d} not found", file=sys.stderr)
        return []
    return sorted(d.glob('*.txt'))


def extract_astral(install_dir: Path, loc: dict[str, str], scripted_vars: dict[str, float],
                   w: Writer, progress=sys.stderr) -> None:
    common = install_dir / 'common'
    dlc = dlc_trigger_map(_scripted_trigger_index(install_dir))
    n = 0
    for f in _files(common / 'astral_actions'):
        data = parse_file(f)
        local = {k: v for k, v in data.items() if k.startswith('@')}
        for key, a in data.items():
            if key.startswith('@') or not isinstance(a, dict):
                continue
            cooldown = _number(a.get('cooldown'), local, scripted_vars)
            w.execute(
                "INSERT OR REPLACE INTO astral_action (key, name, description, unlock_threshold, "
                "cooldown_days, usages, upgrade, costs_json, potential_json, allow_json, sort_order) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (key, _text(loc, key), _text(loc, f'{key}_desc'),
                 int(_number(a.get('unlock_threshold'), local, scripted_vars) or 0),
                 int(cooldown) if cooldown is not None else None,
                 int(a['usages']) if str(a.get('usages', '')).lstrip('-').isdigit() else None,
                 str(a['upgrade']) if a.get('upgrade') else None,
                 json.dumps(action_costs(a, local, scripted_vars, dlc), separators=(',', ':')),
                 dumps(normalize_trigger(a.get('potential'), dlc, scripted_vars)),
                 dumps(normalize_trigger(a.get('allow'), dlc, scripted_vars)), n))
            n += 1
    m = 0
    for f in _files(common / 'astral_rifts'):
        for key, rift in parse_file(f).items():
            if key.startswith('@') or not isinstance(rift, dict):
                continue
            r = rift_row(key, rift)
            w.execute(
                "INSERT OR REPLACE INTO astral_rift (key, name, randomized, settled_only, relic, "
                "first_event, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (key, _text(loc, r['name_key']), int(r['randomized']), int(r['settled_only']),
                 r['relic'], r['first_event'], m))
            m += 1
    print(f"  {n} astral actions, {m} astral rift types", file=progress)
