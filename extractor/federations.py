"""Extraction: federation types (with their level perks) and federation laws."""

from pathlib import Path
import json
import re
import sys
from .modifiers import _block_modifier_values, _write_modifier_label
from .traditions import UNLOCK_LEAVES, _Ctx, _load, dumps, unlock_keys
from .diplomacy import ai_weight_model
from .triggers import _scripted_trigger_index, ai_trigger, dlc_trigger_map
from .values import _as_blocks, _resolve_var, _to_list
from .writer import Writer


# What decides who may form a federation type: traditions/perks, ethics and civics.
FEDERATION_LEAVES = UNLOCK_LEAVES + ('has_ethic', 'has_civic', 'has_valid_civic')

# Perk modifier blocks → the scope the planner shows them under; *_triggered_* blocks
# carry their own potential.
PERK_MODIFIER_SCOPES = {
    'members_modifier': 'members',
    'member_triggered_modifier': 'members',
    'federation_modifier': 'federation',
    'leader_modifier': 'leader',
    'leader_triggered_modifier': 'leader',
    'envoy_modifier': 'envoy',
}

# Event-only federation types: their laws are skipped along with them.
EVENT_TYPES = ('imperial_loyalists_federation',)


# ── Pure helpers ───────────────────────────────────────────────────────────────

def never_available(tree: dict | None) -> bool:
    """A normalised potential that can never hold (`always = no`)."""
    return tree == {'leaf': 'always', 'value': 'no'}


def level_perks(levels, variables: dict[str, float]) -> list[tuple[int, float | None, list[str]]]:
    """A type's `levels` block → [(level, XP to the next level or None, perk keys)], in order.
    Level keys are `level_<n>`."""
    out = []
    for k, v in (levels or {}).items():
        if not (k.startswith('level_') and k[6:].isdigit() and isinstance(v, dict)):
            continue
        xp = _resolve_var(v.get('experience'), variables) if v.get('experience') is not None else None
        perks = [p for p in _to_list(v.get('perks')) if isinstance(p, str)]
        out.append((int(k[6:]), xp, perks))
    return sorted(out, key=lambda x: x[0])


def law_types(potential, idx: dict[str, dict]) -> list[str]:
    """The federation types a law's potential limits it to (positive has_federation_type)."""
    return unlock_keys(potential, idx, leaves=('has_federation_type',))


def perk_effect_keys(data: dict) -> list[str]:
    """Loc keys of a perk's effect text: top-level custom_tooltip strings, then the
    `description` of each modifier block."""
    keys = [x for x in _to_list(data.get('custom_tooltip')) if isinstance(x, str)]
    for k in PERK_MODIFIER_SCOPES:
        for b in _as_blocks(data.get(k)):
            if isinstance(b.get('description'), str):
                keys.append(b['description'])
    return list(dict.fromkeys(keys))


def enact_cohesion(data: dict, variables: dict[str, float]) -> float | None:
    """The cohesion a law costs once when enacted: its `on_enact`'s top-level `add_cohesion`."""
    for b in _as_blocks(data.get('on_enact')):
        if b.get('add_cohesion') is not None:
            return _resolve_var(b['add_cohesion'], variables)
    return None


def flag(v) -> int | None:
    """A diplomatic action's `yes`/`no` setting → 1/0, absent → None."""
    return None if v is None else (1 if str(v) == 'yes' else 0)


def _action_prefixes(key: str) -> list[str]:
    """`action_offer_federation_association_status`'s texts drop the `_STATUS`."""
    k = key.upper()
    return list(dict.fromkeys([k, k.removesuffix('_STATUS')]))


def action_title_keys(key: str) -> list[str]:
    """A diplomatic action's name, first found: `action_insult` → `ACTION_INSULT_TITLE` ("Insult")."""
    return [f'{p}_TITLE' for p in _action_prefixes(key)] + [key]


def action_desc_keys(key: str) -> list[str]:
    """Its description, first found: `ACTION_<KEY>_TYPE_DESC`, else `ACTION_<KEY>_DESC`."""
    return [f'{p}_{s}' for p in _action_prefixes(key) for s in ('TYPE_DESC', 'DESC')]


_LOC_REF = re.compile(r'\$([A-Za-z0-9_.]+)\$')
_SCOPE_COMMAND = re.compile(r'\[[A-Za-z_]+\.')


def scoped_text(raw: str, loc: dict[str, str]) -> bool:
    """Whether a text, its $KEY$ refs expanded, names a scope (`[Actor.GetName]`): readable only
    in game, where the scope fills it in."""
    for _ in range(6):
        if _SCOPE_COMMAND.search(raw):
            return True
        nxt = _LOC_REF.sub(lambda m: loc.get(m.group(1), ''), raw)
        if nxt == raw:
            return False
        raw = nxt
    return bool(_SCOPE_COMMAND.search(raw))


def economy_rows(scope: str, entries: dict,
                 variables: dict[str, float]) -> list[tuple[str, dict, str | None, str, str, float]]:
    """A `common/diplomacy_economy` scope (`once`, `per_relation`) → (key, trigger, category,
    kind, resource, amount) per resource, kind `upkeep` or `produces`; `cost` the game ignores."""
    out = []
    for key, e in ((k, b) for k, v in (entries or {}).items() for b in _as_blocks(v)):
        trigger = e.get('trigger') if isinstance(e.get('trigger'), dict) else {}
        for res in _as_blocks(e.get('resources')):
            category = res.get('category') if isinstance(res.get('category'), str) else None
            for kind in ('upkeep', 'produces'):
                for b in _as_blocks(res.get(kind)):
                    for r, v in b.items():
                        amount = _resolve_var(v, variables)
                        if isinstance(amount, (int, float)):
                            out.append((key, trigger, category, kind, r, float(amount)))
    return out


# Scope glue in a free case: what it checks is the perk, law or flag beside it.
_FREE_GLUE = ('has_federation', 'is_same_value', 'exists')
_SCOPES = ('federation', 'owner', 'from', 'FROM', 'any_member', 'ruler', 'capital_scope')


def free_cases(trigger: dict, scripted: dict[str, dict] | None = None) -> list[list[list]]:
    """An upkeep trigger's free cases, its `NOR`'s alternatives, each as the [key, value]
    conditions it names (value None for a block), scopes flattened, scripted triggers (`scripted`:
    name → body) expanded and an `OR` split into cases: `AND = { has_federation = yes federation =
    { has_federation_perk = diplomacy_upkeep_1 } … }` → [["has_federation_perk",
    "diplomacy_upkeep_1"]]."""
    scripted = scripted or {}

    def all_of(b, depth=0) -> list[list[list]]:
        out: list[list[list]] = [[]]
        for blk in b if isinstance(b, list) else [b]:
            if not isinstance(blk, dict):
                continue
            for k, x in blk.items():
                for sub in x if isinstance(x, list) else [x]:
                    alts = one(k, sub, depth)
                    if alts is not None:
                        out = [r + a for r in out for a in alts]
        return out

    def any_of(b, depth) -> list[list[list]]:
        return [c for k, x in (b.items() if isinstance(b, dict) else [])
                for sub in (x if isinstance(x, list) else [x])
                for c in (one(k, sub, depth) or [])]

    def one(k: str, v, depth) -> list[list[list]] | None:
        base = k.rstrip('?')
        if base in _FREE_GLUE:
            return None
        if base == 'OR':
            return any_of(v, depth)
        if base == 'AND' or base in _SCOPES:
            return all_of(v, depth)
        if base in scripted and depth < 4:
            return all_of(scripted[base], depth + 1)
        return [[[base, str(v) if isinstance(v, (str, int, float)) else None]]]

    return [c for nor in _as_blocks((trigger or {}).get('NOR'))
            for c in any_of(nor, 0) if c]


def block_keys(block) -> list[str]:
    """Every key used anywhere in a block, sorted: which triggers a game rule refers to."""
    seen: set[str] = set()

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                seen.add(k)
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(block)
    return sorted(k for k in seen if not k.startswith('@'))


# ── Extraction ────────────────────────────────────────────────────────────────

def extract_federations(install_dir: Path, loc: dict[str, str], scripted_vars: dict[str, float],
                        w: Writer, progress=sys.stderr) -> None:
    common = install_dir / 'common'
    idx = _scripted_trigger_index(install_dir)
    ctx = _Ctx(loc, dlc_trigger_map(idx), w)

    def keys_json(keys: list[str]) -> str | None:
        return json.dumps(keys) if keys else None

    def ai_trig(block, variables):
        return ai_trigger(block, ctx.dlc, variables)

    def weights(data, variables, key='ai_weight'):
        return dumps(ai_weight_model(data, variables, ai_trig, ctx.text, key))

    # --- types + their level perks ---
    types = _load(common / 'federation_types', scripted_vars)
    used_perks: list[str] = []
    n_types = 0
    for order, (key, (data, tvars, _)) in enumerate(types.items()):
        potential = ctx.trig(data.get('potential'), tvars)
        if never_available(potential):
            continue
        n_types += 1
        allow = data.get('allow')
        try:
            intel = int(float(str(data.get('base_intel')))) if data.get('base_intel') is not None else None
        except ValueError:
            intel = None
        w.execute(
            """INSERT INTO federation_type (key, name, description, base_intel, potential_json,
               allow_json, unlocked_by_json, excluded_by_json, ai_weight_json, sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (key, ctx.text(key), ctx.text(f'{key}_desc', True, tvars), intel, dumps(potential),
             dumps(ctx.trig(allow, tvars)),
             keys_json(unlock_keys(allow, idx, FEDERATION_LEAVES)),
             keys_json(unlock_keys(allow, idx, FEDERATION_LEAVES, negated=True)),
             weights(data, tvars), order))
        n = 0
        for level, xp, perks in level_perks(data.get('levels'), tvars):
            for perk in perks:
                w.execute(
                    """INSERT INTO federation_type_perk (type_key, level, experience, perk_key, sort_order)
                       VALUES (?, ?, ?, ?, ?)""", (key, level, xp, perk, n))
                n += 1
                if perk not in used_perks:
                    used_perks.append(perk)

    # --- perks (only those a type grants) ---
    perks = _load(common / 'federation_perks', scripted_vars)
    for order, key in enumerate(used_perks):
        if key not in perks:
            print(f"  WARNING: federation perk {key} not defined", file=sys.stderr)
            continue
        data, pvars, _ = perks[key]
        effect = '\n'.join(t for t in (ctx.text(k, True, pvars) for k in perk_effect_keys(data)) if t)
        w.execute(
            """INSERT INTO federation_perk (key, name, description, effect, sort_order)
               VALUES (?, ?, ?, ?, ?)""",
            (key, ctx.text(key), ctx.text(f'{key}_desc', True, pvars), effect or None, order))
        n = 0
        for block_key, scope in PERK_MODIFIER_SCOPES.items():
            for b in _as_blocks(data.get(block_key)):
                pot = dumps(ctx.trig(b.get('potential'), pvars))
                for mk, mv in _block_modifier_values(b, pvars):
                    w.execute(
                        """INSERT INTO federation_perk_modifier
                           (perk_key, scope, modifier_key, modifier_value, potential_json, sort_order)
                           VALUES (?, ?, ?, ?, ?, ?)""", (key, scope, mk, mv, pot, n))
                    _write_modifier_label(w, loc, mk)
                    n += 1

    # --- law categories + laws, in each category's `laws` order ---
    cats = _load(common / 'federation_law_categories', scripted_vars)
    laws = _load(common / 'federation_laws', scripted_vars)
    n_laws = 0
    for order, (ckey, (cdata, cvars, _)) in enumerate(cats.items()):
        w.execute(
            """INSERT INTO federation_law_category (key, name, description, potential_json, sort_order)
               VALUES (?, ?, ?, ?, ?)""",
            (ckey, ctx.text(ckey), ctx.text(f'{ckey}_desc', True, cvars),
             dumps(ctx.trig(cdata.get('potential'), cvars)), order))
        for lkey in (x for x in _to_list(cdata.get('laws')) if isinstance(x, str)):
            if lkey not in laws:
                print(f"  WARNING: federation law {lkey} not defined", file=sys.stderr)
                continue
            data, lvars, _ = laws[lkey]
            only = law_types(data.get('potential'), idx)
            if any(t in EVENT_TYPES for t in only):
                continue
            centr = None
            for b in _as_blocks(data.get('required_centralization')):
                centr = _resolve_var(b.get('base'), lvars)
            cohesion = (_resolve_var(data.get('cohesion_growth'), lvars)
                        if data.get('cohesion_growth') is not None else None)
            unlocks = (_resolve_var(data.get('unlocks_centralization'), lvars)
                       if data.get('unlocks_centralization') is not None else None)
            w.execute(
                """INSERT INTO federation_law (key, category_key, name, description, potential_json,
                   allow_json, types_json, required_centralization, unlocks_centralization,
                   cohesion_growth, enact_cohesion, ai_weight_json, sort_order)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (lkey, ckey, ctx.text(lkey), ctx.text(f'{lkey}_desc', True, lvars),
                 dumps(ctx.trig(data.get('potential'), lvars)),
                 dumps(ctx.trig(data.get('allow'), lvars)), keys_json(only),
                 int(centr) if centr is not None else None,
                 int(unlocks) if unlocks is not None else None, cohesion,
                 enact_cohesion(data, lvars), weights(data, lvars), n_laws))
            n_laws += 1

    # --- diplomatic actions: how an AI weighs them (base, scripted acceptance, vote rules) ---
    actions = _load(common / 'diplomatic_actions', scripted_vars)
    for order, (akey, (data, avars, _)) in enumerate(actions.items()):
        base = data.get('AI_acceptance_base_value')
        w.execute(
            """INSERT INTO diplomatic_action (key, name, description, ai_acceptance_base,
               requires_alliance_vote, requires_unanimous_vote, requires_actor_federation_leader,
               possible_json, ai_acceptance_json, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (akey, next(filter(None, map(ctx.text, action_title_keys(akey))), None),
             next(filter(None, (ctx.text(k, True, avars) for k in action_desc_keys(akey)
                                if k in loc and not scoped_text(loc[k], loc))), None),
             _resolve_var(base, avars) if base is not None else None,
             flag(data.get('requires_alliance_vote')), flag(data.get('requires_unanimous_vote')),
             flag(data.get('requires_actor_federation_leader')),
             dumps(ai_trig(data.get('possible'), avars)),
             weights(data, avars, 'ai_acceptance'), order))

    # --- what pacts and rivalries cost or give a month (`common/diplomacy_economy`) ---
    n_upkeep = 0
    for scope, (data, evars, _) in _load(common / 'diplomacy_economy', scripted_vars).items():
        for key, trigger, category, kind, res, amount in economy_rows(scope, data, evars):
            free = free_cases(trigger, idx)
            w.execute("INSERT INTO diplomacy_upkeep (key, scope, category, kind, resource, amount, trigger_json, free_json, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                      (key, scope, category, kind, res, amount, dumps(ctx.trig(trigger, evars)), json.dumps(free) if free else None, n_upkeep))
            n_upkeep += 1

    # --- game rules: which triggers each refers to (the planner cites them) ---
    rules = _load(common / 'game_rules', scripted_vars)
    for rkey, (data, _, _) in rules.items():
        w.execute("INSERT INTO game_rule (key, uses_json) VALUES (?, ?)",
                  (rkey, json.dumps(block_keys(data))))

    print(f"  {n_types} federation types, {len(used_perks)} perks, {len(cats)} law categories, "
          f"{n_laws} laws, {len(actions)} diplomatic actions, {n_upkeep} diplomacy upkeeps, "
          f"{len(rules)} game rules", file=progress)
    w.commit()
