"""Extraction: what anomalies, special projects and dig-site chapters actually do, for the empire
dashboard's situations tab; and what each option of every choice event does (`kind = 'event'`,
keyed by event id), for the event a save has open (`player_event`).

Each one's events are followed through their options, `random_list`s, `if` chains, scripted
effects and follow-up events, down to the effects a player gets: resources, months of income, tech
progress, deposits, modifiers, traits, specimens, relics, further special projects. The result is a
tree per anomaly category, special project and dig site (table `outcome`), from which the dashboard
derives what kind of outcome it is — fixed, random, a choice, depending on the empire.

Effect nodes (`t` is the kind; names resolved from localisation where the game has one):
  res {r, n}            add_resource
  months {r, n, min, max}  add_monthly_resource_mult: n months of income, clamped
  tech {k, name, p}     add_tech_progress (p = share), give_technology (p absent)
  option {k, name}      add_research_option
  deposit {k, name}, clear_deposits, modifier {k, name, days}, trait {k, name}, xp {n},
  specimen {k, name}, relic {k, name}, pc {k, name}, megastructure {k, name},
  species {add?: [{k, name}], remove?: [{k, name}]}  modify_species, the traits it names
  trait_tag {tag, not?, traits: [{k, name, cost?}]}  add_random_trait_by_tag: a random species
                        trait carrying `tag`, not `not`; `traits` every such trait (the game
                        leaves out what the species cannot take: opposites, ones it has)
  opinion {k, name}     add_opinion_modifier, whoever's opinion of whom
  fleet {mine}, kill_leader, destroy, project {k, name}, note {text}, leader
  building, district, zone, tradition, ethic (shift_ethic), civic {k, name, remove?}
                        what the effect adds by name; civic: force_add_civic / force_remove_civic
  modifier, deposit, trait {k, name, remove: true}  remove_modifier, remove_deposit, remove_trait
                        (not `remove_deposit = yes`, the scope's own deposit)
  government {authority?: {k, name}}  change_government; no authority: a random one
  owner {to: us|other|?, what?: planet|ship, target?}  set_owner outside country scope: a planet
                        or ship (`what`, by its scope's name) changes hands; target as written
  pops {n?, random?, species?: ours|other}  create_pop_group: n its size, else the game's default
                        (POP_BULK_UNIT_SIZE); none where a variable sets it
  army {mine, n}        create_army, n from an enclosing `while = { count = n }`
  country, hostile {war?}, contact, kill_pops  create_country; set_faction_hostility (set_hostile:
                        a faction-type country attacks you), declare_war (war: true); establish_communications; kill_pop_group / kill_all_pop
  planet_size {n}, trust {n}
  random {b: [{w, cond, w_if?, c?, d?, e}]}  a random_list (locked too), a weighted anomaly
                        outcome, `random = { chance }`; w_if: a conditional branch's weight when
                        its modifiers' `add`s hold; d: their conditions as written, any scope
  if {b: [e…], else, c?: [trigger|null…], d?: [trigger|null…]}  an if/else_if/else chain
                        (branches whose effects are all equal collapse); c: each branch's `limit`
                        as far as it asks something of our empire; d: each `limit` as written,
                        whatever its scope (the planet's, the ship's), for display only
  event {id, title, delay?, c?, e, o: [{name, cond, c?, d?, n?, e}]}  a visible event:
                        immediate/after in e; c: the event's own `trigger`, an option's its
                        conditions; d: an option's conditions as written, any scope; n: the
                        file indices of the option blocks it stands for, where alike ones merged

`c` is a condition as `triggers.normalize_trigger` writes it, present only where it asks something
of our empire: in a country-scope event as written, in a ship or fleet event only what is inside
`owner = { … }`; every other test (the ship, its leader, the planet) is opaque (`complex`). Where
the scope is unknown there is no `c`.
  later {days, e}       a hidden event fired at least a year later
  ref {id, title}       an event already shown higher up, or past the depth limit
"""

from pathlib import Path
import json
import re
import sys
from .clausewitz import Cmp, IfBlock
from .game_start import parse_ordered
from .localisation import _clean_loc, leveled_loc
from .mods import top_level_spans
from .triggers import COMPLEX, _and, _scripted_trigger_index, dlc_trigger_map, normalize_trigger

_EVENT_ID = re.compile(r'^[A-Za-z_][\w]*\.\d+$')
_EVENT_KEYS = frozenset({
    'event', 'ship_event', 'fleet_event', 'country_event', 'planet_event', 'pop_event',
    'leader_event', 'observer_event', 'system_event', 'colony_event', 'starbase_event',
    'carrier_event', 'astral_rift_event', 'situation_event', 'first_contact_event',
    'pop_group_event', 'espionage_operation_event', 'bypass_event', 'agreement_event',
    'anomaly_event'})
# blocks that test rather than do
_TRIGGERS = frozenset({
    'limit', 'trigger', 'allow', 'potential', 'ai_chance', 'ai_weight', 'weight', 'modifier',
    'desc', 'title', 'picture', 'mean_time_to_happen', 'abort_trigger', 'exclusive_trigger',
    'response_text', 'is_triggered_only', 'location', 'show_sound', 'trackable',
    'tooltip'})   # `tooltip = { … }` shows effects without running them
_OPTION_CONDITIONS = ('trigger', 'allow', 'exclusive_trigger', 'potential')
# the scope an event's body runs in, as far as conditions on our empire go
_EVENT_SCOPES = {'country_event': 'country', 'ship_event': 'ship', 'fleet_event': 'ship'}
_SKIPPED = re.compile(r'^tutorial\.')   # the tutorial's popups: a side event, unless the root
_LATER_DAYS = 360
MAX_DEPTH = 10
MAX_EVENTS = 60   # events followed per root; the rest become refs
# A choice event's own row stops at the next choice: that one is a ref, it has a row of its own.
# Everything else after it is followed — hidden events, where options often do their work, and
# visible windows with one option, which often hold the reward (C.A.R.E.'s ancrel.2062 → .2063:
# the special project; until 2026-11-29 every visible follow-up was a ref, 1078 options showed
# nothing but one).
# A visible event fired from this many places is a shared side event (story.5, the first-contact
# catalogue, 175 references in 4.5) rather than this outcome's own: a ref, marked `shared`.
# Hidden ones stay expanded — ancrel.15055 (57) adds a dig site's artifact deposits.
SHARED_REFS = 10
_ID_REF = re.compile(r'\bid\s*=\s*"?([A-Za-z_]\w*\.\d+)')
# keys the game draws one for (`add_trait = { trait = random_common }`, `add_deposit = random_blocker`)
_RANDOM_KEYS = {'random_common': 'a random common trait', 'random_blocker': 'a random blocker',
                'random': 'a random one'}
# what an effect adds, by name: `add_building = building_x` or `add_district = { district_type = x }`
_BUILT = {'add_building': ('building', 'building'), 'add_district': ('district', 'district_type'),
          'add_zone': ('zone', 'zone'), 'add_tradition': ('tradition', 'tradition'),
          'shift_ethic': ('ethic', 'ethic')}
# scripted effects that furnish a pre-FTL world: their buildings and districts are the primitives',
# hundreds per tree (EXTRACT_MISSING_SCIENTIST: 1120), not the player's
_SETUP = re.compile(r'pre_ftl|primitive')
# what an effect takes away, by name, as the node kind it removes
_REMOVED = {'remove_modifier': 'modifier', 'remove_deposit': 'deposit', 'remove_trait': 'trait'}
# an event call: `country_event = { id = x.1 days = 30 scopes = { from = y } }`
_EVENT_CALL = re.compile(r'\b[a-z_]*event\s*=\s*\{')


# ── Pure helpers ───────────────────────────────────────────────────────────────

def _num(v) -> float | None:
    try:
        return float(str(v))
    except (TypeError, ValueError):
        return None


def _int_or_float(x: float) -> int | float:
    return int(x) if x == int(x) else round(x, 4)


def _get(entries: list[tuple], key: str):
    """The first value of `key` in an ordered block, or None."""
    return next((v for k, _, v in entries if k == key), None)


def _is_block(v) -> bool:
    """An ordered block ([(key, op, value)]) — not a `limit` parsed as a dict or a token list."""
    return isinstance(v, list) and all(isinstance(x, tuple) and len(x) == 3 for x in v)


def as_trigger_dict(entries) -> dict:
    """An ordered block as the dict parser gives it, for `normalize_trigger`: duplicate keys
    promoted to a list, comparisons as `Cmp`, an `if` as an `IfBlock` with its `else_if`/`else`
    chain. A `limit` inside is a dict already."""
    if isinstance(entries, dict):
        return entries
    if not _is_block(entries):
        return {}
    out: dict = {}
    multi: set[str] = set()
    i = 0
    while i < len(entries):
        k, op, v = entries[i]
        i += 1
        if op is None or k in ('else_if', 'else'):
            continue
        if _is_block(v):
            v = as_trigger_dict(v)
        elif isinstance(v, str) and op != '=':
            v = Cmp(op, v)
        if k == 'if' and isinstance(v, dict):
            b = IfBlock(v)
            while i < len(entries) and entries[i][0] in ('else_if', 'else'):
                ck, _, cv = entries[i]
                i += 1
                b.chain.append((ck, as_trigger_dict(cv)))
            v = b
        if k in multi:
            out[k].append(v)
        elif k in out:
            out[k] = [out[k], v]
            multi.add(k)
        else:
            out[k] = v
    return out


def _ours(node: dict | None, ship: bool) -> dict | None:
    """A normalised condition with `owner = { … }` lifted (ship scope) and every other test of a
    ship-scope condition opaque."""
    if node is None:
        return None
    if 'lifted' in node:
        return node['lifted'] or {'leaf': 'always', 'value': 'yes'}
    if 'op' in node:
        return {'op': node['op'], 'args': [_ours(a, ship) for a in node['args']]}
    if ship and node['leaf'] != 'always':
        return COMPLEX
    return node


def _asks(node: dict | None) -> bool:
    """Whether a condition tests anything the dashboard might answer (not only opaque parts)."""
    if node is None:
        return False
    if 'op' in node:
        return any(_asks(a) for a in node['args'])
    return node != COMPLEX and node.get('value') != 'scope'


def expand_inline(entries: list[tuple], load, depth: int = 0) -> list[tuple]:
    """`inline_script` entries replaced by the script's own (parameters filled in), recursively;
    values that are not ordered blocks are left alone."""
    out = []
    for key, op, value in entries:
        if key == 'inline_script' and depth < 20:
            name, params = value, {}
            if _is_block(value):
                params = {k: v for k, _, v in value if k != 'script' and isinstance(v, str)}
                name = _get(value, 'script')
            text = load(name) if isinstance(name, str) else None
            if text is not None:
                out += expand_inline(parse_ordered(_strip_params(text, params)), load, depth + 1)
        elif _is_block(value):
            out.append((key, op, expand_inline(value, load, depth + 1)))
        else:
            out.append((key, op, value))
    return out


def _strip_params(text: str, params: dict[str, str]) -> str:
    """A scripted effect's body with `$PARAM$` / `$PARAM|default$` filled in."""
    def sub(m):
        return params.get(m.group(1), m.group(2)[1:] if m.group(2) else '')
    return re.sub(r'\$(\w+)(\|[^$]*)?\$', sub, text)


def event_index(text: str) -> dict[str, str]:
    """An events file's text → {event id: that event's own text}; also `@name` → value."""
    out: dict[str, str] = {}
    for key, start, end in top_level_spans(text):
        span = text[start:end]
        if key.startswith('@'):
            m = re.match(r'@\w+\s*=\s*(\S+)', span)
            if m:
                out[key] = m.group(1)
            continue
        m = re.search(r'\bid\s*=\s*"?([\w.]+)', span)
        if m:
            out[m.group(1)] = span
    return out


def definition_index(text: str) -> dict[str, str]:
    """A scripted-effects file's text → {name: body text inside its outer braces}."""
    out: dict[str, str] = {}
    for key, start, end in top_level_spans(text):
        span = text[start:end]
        a, b = span.find('{'), span.rfind('}')
        if 0 <= a < b:
            out[key] = span[a + 1:b]
    return out


class Outcomes:
    """Follows effect blocks into effect trees. Inputs are text indexes, so it is testable
    without the game: `events` id → event text, `effects` scripted effect → body text,
    `variables` @name → number."""

    def __init__(self, events: dict[str, str], effects: dict[str, str], loc: dict[str, str],
                 variables: dict[str, float] | None = None, load_inline=None,
                 shared: frozenset[str] = frozenset(), dlc_triggers: dict[str, str] | None = None,
                 trait_tags: dict[str, tuple[frozenset[str], float | None]] | None = None):
        self.events = events
        # species trait → its tags and cost, for `add_random_trait_by_tag`'s candidates
        self.trait_tags = dict(trait_tags or {})
        # the events fired with a delay anywhere (`load_outcomes`): a save can hold them scheduled
        self.delayed: frozenset[str] = frozenset()
        self.dlc_triggers = dict(dlc_triggers or {})
        self.scope: str | None = None   # 'country', 'ship' or unknown, where the walk is
        self.setup = False   # inside a pre-FTL world's setup (`_SETUP`)
        self.place: str | None = None   # the scope block the walk is in, as written (`_what`)
        self.pop_unit: float | None = None   # POP_BULK_UNIT_SIZE: a pop group's default size
        self._kinds: dict[str, str] = {}
        self.shared = shared
        self.effects = effects
        self.loc = loc
        self.variables = dict(variables or {})
        self.load_inline = load_inline or (lambda name: None)
        self._parsed: dict[str, list] = {}
        # the country flags our empire gets on the way (`set_country_flag` in country scope), for
        # telling a finished anomaly, project or dig site from a lost one; `collect()` sets both
        self.flags: list[dict] | None = None
        self.chapter: int | None = None

    def collect(self, fn, chapter: int | None = None) -> tuple:
        """`fn()` and the country flags it sets, `{k, ch?}` each once (`ch`: a dig site's chapter)."""
        prev, self.flags, self.chapter = (self.flags, self.chapter), [], chapter
        try:
            return fn(), self.flags
        finally:
            self.flags, self.chapter = prev

    def _flag(self, value) -> None:
        f = _get(value, 'flag') if _is_block(value) else value
        if self.flags is None or self.scope != 'country' or not isinstance(f, str) or '$' in f or '@' in f:
            return
        mark = {'k': f.strip('"')}
        if self.chapter is not None:
            mark['ch'] = self.chapter
        if mark not in self.flags:
            self.flags.append(mark)

    # names ---------------------------------------------------------------------------------

    def text(self, key: str | None) -> str | None:
        raw = self.loc.get(key) if key else None
        return _clean_loc(raw, self.loc) if raw else None

    def _named(self, t: str, key: str) -> dict:
        key = key.strip('"')
        if key in _RANDOM_KEYS:
            return {'t': t, 'k': key, 'name': _RANDOM_KEYS[key]}
        raw = leveled_loc(key, self.loc) if t == 'trait' else self.loc.get(key)
        return {'t': t, 'k': key, 'name': _clean_loc(raw, self.loc) if raw else None}

    def title(self, eid: str) -> str | None:
        """An event's title as the player sees it: its `title` key's text (a block's first
        `text`), else `<id>.name`."""
        entries = self.event(eid)
        t = _get(entries, 'title') if entries else None
        if isinstance(t, list):
            t = next((v for k, _, v in t if k == 'text'), None)
        return (self.text(t) if isinstance(t, str) else None) or self.text(f'{eid}.name')

    def value(self, v) -> float | None:
        if isinstance(v, str) and v.startswith('@'):
            v = self.variables.get(v, v)
        return _num(v)

    # parsing -------------------------------------------------------------------------------

    def event(self, eid: str) -> list | None:
        if eid not in self._parsed:
            text = self.events.get(eid)
            entries = None
            if text:
                parsed = expand_inline(parse_ordered(text), self.load_inline)
                found = next(((k, v) for k, _, v in parsed if _is_block(v)), None)
                if found:
                    self._kinds[eid], entries = found
            self._parsed[eid] = entries
        return self._parsed[eid]

    def scripted(self, name: str, params: dict[str, str]) -> list | None:
        body = self.effects.get(name)
        if body is None:
            return None
        try:
            return expand_inline(parse_ordered(_strip_params(body, params)), self.load_inline)
        except (ValueError, IndexError):
            return None

    # conditions ----------------------------------------------------------------------------

    def cond(self, block) -> dict | None:
        """A condition block in the current scope as `c`, or None when it asks nothing of us."""
        if self.scope is None or block is None:
            return None
        ship = self.scope == 'ship'

        def lift(k, v):
            if ship and k == 'owner' and isinstance(v, dict):
                return {'lifted': normalize_trigger(v, self.dlc_triggers, self.variables)}
            return None

        try:
            t = normalize_trigger(as_trigger_dict(block), self.dlc_triggers, self.variables, lift)
        except (TypeError, AttributeError, ValueError):
            return None
        t = _ours(t, ship)
        return t if _asks(t) else None

    def shown_cond(self, block) -> dict | None:
        """A condition block as written, normalised, in any scope: for display only. A scope
        block is opened, its tests named after it (`owner = { is_xenophobe = no }` →
        `owner.is_xenophobe`); in a ship's event the owner (and controller) is our empire, its tests unprefixed."""
        if block is None:
            return None
        ship = self.scope == 'ship'

        def rename(t, prefix):
            if t is None or 'leaf' not in t:
                return t and {**t, 'args': [rename(a, prefix) for a in t['args']]}
            return {**t, 'leaf': f'{prefix}.{t["leaf"]}'}

        def opened(depth):
            def go(k, v):
                if not isinstance(v, (dict, list)) or depth > 3:
                    return None
                inner = normalize_trigger(v, self.dlc_triggers, self.variables, opened(depth + 1))
                if inner is None:
                    return {'leaf': k, 'value': 'scope'}
                return inner if ship and depth == 0 and k in ('owner', 'controller') else rename(inner, k)
            return go

        try:
            t = normalize_trigger(as_trigger_dict(block), self.dlc_triggers, self.variables, opened(0))
        except (TypeError, AttributeError, ValueError):
            return None
        return t if t and t != COMPLEX else None

    def _in(self, scope: str | None, fn):
        prev, self.scope = self.scope, scope
        try:
            return fn()
        finally:
            self.scope = prev

    # walking -------------------------------------------------------------------------------

    def root(self, block, kind: str = 'effect', scope: str | None = None) -> list[dict]:
        """An `on_success`: an anomaly's weighted list of events (`1 = anomaly.35`,
        `0 = { modifier = {…} anomaly_event = … }`), a bare event id, or a project's effects.
        `scope`: what the block runs in — an anomaly's always a ship, a project's its
        `event_scope`."""
        return self._in('ship' if kind == 'anomaly' else scope, lambda: self._root(block, kind))

    def _root(self, block, kind: str) -> list[dict]:
        ctx = _Ctx()
        if isinstance(block, str):
            return self.follow(block, 0, ctx, 0)
        if not isinstance(block, list):
            return []
        weighted = [(k, v) for k, _, v in block if _num(k) is not None]
        if kind == 'anomaly' and weighted:
            return self._random([(_num(k), v) for k, v in weighted], 0, ctx)
        return self.walk(block, 0, ctx)

    def walk(self, entries: list[tuple], depth: int, ctx: '_Ctx', sdepth: int = 0) -> list[dict]:
        out: list[dict] = []
        if not _is_block(entries):
            return out
        i = 0
        while i < len(entries):
            key, _op, value = entries[i]
            i += 1
            if key == 'if':
                chain = [value]
                has_else = False
                while i < len(entries) and entries[i][0] in ('else_if', 'else'):
                    # an `else_if` without a `limit` always runs: the game's `else`
                    has_else = has_else or entries[i][0] == 'else' or (
                        _is_block(entries[i][2]) and _get(entries[i][2], 'limit') is None)
                    chain.append(entries[i][2])
                    i += 1
                out += self._if(chain, has_else, depth, ctx, sdepth)
            elif key in ('else_if', 'else'):
                continue
            else:
                out += self.effect(key, value, depth, ctx, sdepth)
        return _dedupe(out)

    def _if(self, chain, has_else, depth, ctx, sdepth) -> list[dict]:
        branches = [self.walk(b, depth, ctx, sdepth) if _is_block(b) else [] for b in chain]
        if not any(branches):
            return []
        if has_else and all(b == branches[0] for b in branches):
            return branches[0]
        node = {'t': 'if', 'b': branches, 'else': has_else}
        limits = [self.cond(_get(b, 'limit')) if _is_block(b) and not (has_else and i == len(chain) - 1)
                  else None for i, b in enumerate(chain)]
        if any(limits):
            node['c'] = limits
        # every branch's limit as written, whatever its scope: for display only (the planet's,
        # the ship's), where `c` keeps what asks something of our empire
        shown = [self.shown_cond(_get(b, 'limit')) if _is_block(b) and not (has_else and i == len(chain) - 1)
                 else None for i, b in enumerate(chain)]
        if any(shown):
            node['d'] = shown
        return [node]

    def _random(self, weighted: list[tuple[float, object]], depth, ctx, sdepth=0) -> list[dict]:
        branches = []
        for w, v in weighted:
            if isinstance(v, str):
                e = self.follow(v, depth, ctx, sdepth) if _EVENT_ID.match(v) else []
                cond = False
            elif _is_block(v):
                e = self.walk(v, depth, ctx, sdepth)
                cond = _get(v, 'modifier') is not None
            else:
                continue
            b = {'w': _int_or_float(w), 'cond': cond, 'e': e}
            if cond:
                b['w_if'] = _int_or_float(w + self._weight_adds(v))
                mods = [m for k, _, m in v if k == 'modifier' and _is_block(m)]
                c = self.cond([x for x in mods[0] if x[0] not in ('add', 'factor')]) \
                    if len(mods) == 1 else None
                if c:
                    b['c'] = c
                # the modifiers' conditions as written, whatever their scope: for display only
                d = _and([self.shown_cond([x for x in m if x[0] not in ('add', 'factor')])
                          for m in mods])
                if d:
                    b['d'] = d
            branches.append(b)
        if len(branches) == 1 and not branches[0]['cond']:
            return branches[0]['e']
        if not any(b['e'] for b in branches):
            return []
        return [{'t': 'random', 'b': branches}]

    def _weight_adds(self, entries: list[tuple]) -> float:
        """What a weighted entry's `modifier = { add = N … }` blocks add when they hold — the
        Mineral Cluster's outcomes are `0` plus 1 for a scientist without a given trait."""
        total = 0.0
        for k, _, v in entries:
            if k == 'modifier' and _is_block(v):
                total += self.value(_get(v, 'add')) or 0
        return total

    def effect(self, key: str, value, depth: int, ctx: '_Ctx', sdepth: int) -> list[dict]:
        if key in _TRIGGERS:
            return []
        if key == 'set_country_flag':
            self._flag(value)
            return []
        if key in _EVENT_KEYS:
            if isinstance(value, str):
                return self.follow(value, depth, ctx, sdepth)
            if _is_block(value):
                eid = _get(value, 'id')
                days = (self.value(_get(value, 'days')) or 0) + (self.value(_get(value, 'random')) or 0) / 2
                return self.follow(eid, depth, ctx, sdepth, int(days)) if isinstance(eid, str) else []
            return []
        if key in ('random_list', 'locked_random_list') and _is_block(value):
            return self._random([(_num(k), v) for k, _, v in value if _num(k) is not None],
                                depth, ctx, sdepth)
        if key == 'random' and _is_block(value):
            chance = self.value(_get(value, 'chance'))
            e = self.walk([x for x in value if x[0] != 'chance'], depth, ctx, sdepth)
            if not e:
                return []
            if chance is None or chance >= 100:
                return e
            return [{'t': 'random', 'b': [{'w': _int_or_float(chance), 'cond': False, 'e': e},
                                          {'w': _int_or_float(100 - chance), 'cond': False, 'e': []}]}]
        if key == 'custom_tooltip' and isinstance(value, str):
            raw = self.loc.get(value)
            text = self.text(value) if raw and '[' not in raw and '$' not in raw else None
            return [{'t': 'note', 'text': text}] if text else []
        if key == 'add_resource' and _is_block(value):
            mult = _get(value, 'mult')
            out = []
            for r, _, n in value:
                if r == 'mult':
                    continue
                v = self.value(n)
                if v is not None:
                    e = {'t': 'res', 'r': r, 'n': _int_or_float(v)}
                    if mult is not None:
                        e['scaled'] = True
                    out.append(e)
            return out
        if key == 'add_monthly_resource_mult' and _is_block(value):
            e = {'t': 'months', 'r': _get(value, 'resource')}
            for k in ('value', 'min', 'max'):
                v = self.value(_get(value, k))
                if v is not None:
                    e['n' if k == 'value' else k] = _int_or_float(v)
            return [e] if isinstance(e['r'], str) else []
        if key in ('add_tech_progress', 'give_technology'):
            tech = _get(value, 'tech') if _is_block(value) else value
            if not isinstance(tech, str):
                return []
            e = self._named('tech', tech)
            p = self.value(_get(value, 'progress')) if _is_block(value) else None
            if key == 'add_tech_progress' and p is not None:
                e['p'] = _int_or_float(p)
            return [e]
        if key == 'add_research_option' and isinstance(value, str):
            return [self._named('option', value)]
        if key == 'add_deposit' and isinstance(value, str):
            return [self._named('deposit', value)]
        if key == 'clear_deposits' and value == 'yes':
            return [{'t': 'clear_deposits'}]
        if key == 'add_modifier' and _is_block(value):
            m = _get(value, 'modifier')
            if not isinstance(m, str):
                return []
            e = self._named('modifier', m)
            for unit, f in (('days', 1), ('months', 30), ('years', 360)):
                v = self.value(_get(value, unit))
                if v is not None:
                    e['days'] = -1 if v < 0 else int(v * f)
            return [e]
        if key in ('add_trait', 'add_trait_no_notify'):
            t = _get(value, 'trait') if _is_block(value) else value
            return [self._named('trait', t)] if isinstance(t, str) and '$' not in t else []
        if key == 'add_experience':
            v = self.value(value)
            return [{'t': 'xp', 'n': _int_or_float(v)}] if v else []
        if key == 'give_specimen' and _is_block(value):
            k = _get(value, 'key')
            return [self._named('specimen', k)] if isinstance(k, str) else []
        if key == 'add_relic' and isinstance(value, str):
            return [self._named('relic', value)]
        if key == 'change_pc' and isinstance(value, str):
            return [self._named('pc', value)]
        if key == 'spawn_megastructure' and _is_block(value):
            k = _get(value, 'type')
            return [self._named('megastructure', k)] if isinstance(k, str) else []
        if key == 'enable_special_project' and _is_block(value):
            k = _get(value, 'name')
            return [self._named('project', k)] if isinstance(k, str) else []
        if key in _BUILT:
            kind, field = _BUILT[key]
            if self.setup and kind in ('building', 'district', 'zone'):
                return []
            k = _get(value, field) if _is_block(value) else value
            return [self._named(kind, k)] if _plain_key(k) else []
        if key in _REMOVED:
            # `remove_deposit = yes` is the scope's own deposit (the dig site, the debris), and
            # `remove_trait = all_negative` no trait: neither names anything
            if _plain_key(value) and value not in ('yes', 'all_negative', 'random_negative'):
                return [{**self._named(_REMOVED[key], value), 'remove': True}]
            return []
        if key in ('force_add_civic', 'force_remove_civic') and _plain_key(value):
            e = self._named('civic', value)
            return [{**e, 'remove': True} if key == 'force_remove_civic' else e]
        if key == 'change_government':
            auth = _get(value, 'authority') if _is_block(value) else value
            e: dict = {'t': 'government'}
            if _plain_key(auth) and auth != 'random':
                e['authority'] = {'k': auth, 'name': self.text(auth)}
            return [e]
        if key == 'set_owner' and isinstance(value, str) and self.scope != 'country':
            e = {'t': 'owner', 'to': _new_owner(value)}
            what = _what(self.place) or ('ship' if self.scope == 'ship' else None)
            if what:
                e['what'] = what
            if e['to'] != 'us':
                e['target'] = value   # as written: `event_target:mechanocalibrator_country`
            return [e]
        if key == 'create_army' and _is_block(value):
            return [{'t': 'army', 'mine': _owner_is_us(value), 'n': 1}]
        if key == 'while' and _is_block(value):
            n = self.value(_get(value, 'count'))
            body = self.walk([x for x in value if x[0] != 'count'], depth, ctx, sdepth)
            # armies are counted; anything else repeated is shown once
            return [{**x, 'n': x['n'] * int(n)} if x['t'] == 'army' and n else x for x in body]
        if key == 'create_country':
            return [{'t': 'country'}]
        if key == 'declare_war':
            return [{'t': 'hostile', 'war': True}]
        if key == 'set_faction_hostility' and _is_block(value) and _get(value, 'set_hostile') == 'yes':
            return [{'t': 'hostile'}]
        if key == 'change_planet_size':
            v = self.value(value)
            return [{'t': 'planet_size', 'n': _int_or_float(v)}] if v else []
        if key == 'add_trust' and _is_block(value):
            v = self.value(_get(value, 'amount'))
            return [{'t': 'trust', 'n': _int_or_float(v)}] if v else []
        if key in ('kill_pop_group', 'kill_all_pop', 'kill_pop'):
            return [{'t': 'kill_pops'}]
        if key in ('establish_communications', 'establish_communications_no_message'):
            return [{'t': 'contact'}]
        if key == 'create_leader':
            return [{'t': 'leader'}]
        if key in ('create_pop_group', 'create_pop'):
            return [self._pops(value)]
        if key == 'modify_species':
            return [self._species(value)]
        if key == 'add_random_trait_by_tag' and _is_block(value):
            tag = _get(value, 'TAG')
            if not isinstance(tag, str):
                return []
            e = {'t': 'trait_tag', 'tag': tag.strip('"')}
            no = _get(value, 'NOTTAG')
            if isinstance(no, str):
                e['not'] = no.strip('"')
            # the traits it draws from; the game then leaves out what the species cannot take
            e['traits'] = [{'k': k, 'name': self.text(k),
                            **({'cost': _int_or_float(c)} if c is not None else {})}
                           for k, (tags, c) in sorted(self.trait_tags.items())
                           if e['tag'] in tags and e.get('not') not in tags]
            return [e]
        if key == 'add_opinion_modifier' and _is_block(value):
            m = _get(value, 'modifier')
            return [self._named('opinion', m)] if isinstance(m, str) else []
        if key == 'kill_leader':
            return [{'t': 'kill_leader'}]
        if key in ('destroy_ship', 'destroy_fleet'):
            return [{'t': 'destroy'}]
        if key == 'create_fleet' and _is_block(value):
            return [{'t': 'fleet', 'mine': _owner_is_us(value)}]
        if key == 'hidden_effect' and _is_block(value):
            return self.walk(value, depth, ctx, sdepth)
        if key in self.effects and sdepth < 8:
            params = {k: v for k, _, v in value if isinstance(v, str)} if _is_block(value) else {}
            if _is_block(value) or value == 'yes':
                body = self.scripted(key, params)
                if not body:
                    return []
                prev, self.setup = self.setup, self.setup or bool(_SETUP.search(key))
                try:
                    return self.walk(body, depth, ctx, sdepth + 1)
                finally:
                    self.setup = prev
            return []
        if _is_block(value):   # a scope: owner = {…}, from = {…}, random_owned_planet = {…}
            # our empire: a ship's owner, or a country's own (owner of a country is itself)
            inner = 'country' if key == 'owner' and self.scope in ('ship', 'country') else None
            prev, self.place = self.place, key
            try:
                return self._in(inner, lambda: self.walk(value, depth, ctx, sdepth))
            finally:
                self.place = prev
        return []

    def _pops(self, value) -> dict:
        """`create_pop_group`: how many (`size`, else the game's POP_BULK_UNIT_SIZE; none where
        it is a variable set at run time), ± `random`, and whose species where it says."""
        e: dict = {'t': 'pops'}
        if not _is_block(value):
            return e
        size = _get(value, 'size')
        n = self.value(size) if size is not None else self.pop_unit
        if n is not None:
            e['n'] = _int_or_float(n)
        r = self.value(_get(value, 'random'))
        if r:
            e['random'] = _int_or_float(r)
        sp = _get(value, 'species')
        if isinstance(sp, str):
            low = sp.lower()
            if re.fullmatch(r'(root\.|owner\.|root\.owner\.)?(owner_)?species|root\.owner_species|owner_main_species', low):
                e['species'] = 'ours'
            elif low.startswith('event_target:'):
                e['species'] = 'other'
        return e

    def _species(self, value) -> dict:
        """`modify_species`: the traits it adds and removes, where written as plain keys."""
        e: dict = {'t': 'species'}
        if not _is_block(value):
            return e
        for k, field in (('add_trait', 'add'), ('remove_trait', 'remove')):
            traits = [self._named('trait', v) for key, _, v in value
                      if key == k and isinstance(v, str) and '$' not in v]
            if traits:
                e[field] = [{'k': t['k'], 'name': t['name']} for t in traits]
        return e

    def follow(self, eid: str, depth: int, ctx: '_Ctx', sdepth: int = 0, delay: int = 0) -> list[dict]:
        eid = eid.strip('"')
        entries = self.event(eid)
        if entries is None or (depth > 0 and _SKIPPED.match(eid)):
            return []
        hidden = _get(entries, 'hide_window') == 'yes'
        if not hidden and eid in self.shared and depth > 0:
            return [{'t': 'ref', 'id': eid, 'title': self.title(eid), 'shared': True}]
        if ctx.choice_rows and depth > 0 and choice_event(entries):
            return [{'t': 'ref', 'id': eid, 'title': self.title(eid)}]
        counted = not (hidden and ctx.choice_rows)
        if eid in ctx.path or depth >= MAX_DEPTH or (counted and ctx.count >= ctx.limit):
            return [] if hidden else [{'t': 'ref', 'id': eid, 'title': self.title(eid)}]
        ctx.path.append(eid)
        ctx.count += counted
        prev_scope, self.scope = self.scope, _EVENT_SCOPES.get(self._kinds.get(eid, ''))
        try:
            when = self.cond(_get(entries, 'trigger'))
            pre = self.walk(_get(entries, 'immediate') or [], depth + 1, ctx, sdepth)
            post = self.walk(_get(entries, 'after') or [], depth + 1, ctx, sdepth)
            specimen = _get(entries, 'specimen')
            if isinstance(specimen, str):
                pre.append(self._named('specimen', specimen))
            options = []
            for k, _, v in entries:
                if k != 'option' or not _is_block(v):
                    continue
                name = _get(v, 'name')
                if _is_block(name):   # `name = { text = x trigger = {…} }`: the first variant's
                    name = _get(name, 'text')
                o = {'name': self.text(name) if isinstance(name, str) else None,
                     'cond': any(_get(v, k) is not None for k in _OPTION_CONDITIONS)}
                c = _and([self.cond(_get(v, k)) for k in _OPTION_CONDITIONS])
                if c:
                    o['c'] = c
                d = _and([self.shown_cond(_get(v, k)) for k in _OPTION_CONDITIONS])
                if d:
                    o['d'] = d
                o['e'] = self.walk(v, depth + 1, ctx, sdepth)
                options.append(o)
        finally:
            ctx.path.pop()
            self.scope = prev_scope
        options = _distinct_options(options)
        if hidden:
            e = pre + [x for o in options[:1] for x in o['e']] + post
            if not e:
                return []
            return [{'t': 'later', 'days': delay, 'e': e}] if delay >= _LATER_DAYS else e
        node = {'t': 'event', 'id': eid, 'title': self.title(eid), 'e': pre + post, 'o': options}
        if when:
            node['c'] = when
        if delay >= _LATER_DAYS:
            node['delay'] = delay
        return [node]


class _Ctx:
    def __init__(self, limit: int = MAX_EVENTS, choice_rows: bool = False):
        self.path: list[str] = []
        self.count = 0
        self.limit = limit
        # an event row: a later choice event is a ref (its own row), hidden events do not count
        # towards the limit
        self.choice_rows = choice_rows


def choice_event(entries: list | None) -> bool:
    """A visible event with at least two options: a choice the player makes."""
    if not entries or _get(entries, 'hide_window') == 'yes':
        return False
    return sum(1 for k, _, v in entries if k == 'option' and _is_block(v)) >= 2


def delayed_ids(text: str) -> set[str]:
    """The events a script text fires with a delay (`days` or `random`): the ones a save can hold
    in a `delayed_event` block before they happen."""
    out = set()
    for m in _EVENT_CALL.finditer(text):
        depth, i, top = 1, m.end(), []
        while depth and i < len(text):   # the call's own level only: nested blocks left out
            c = text[i]
            depth += (c == '{') - (c == '}')
            if depth == 1 and c != '}':
                top.append(c)
            i += 1
        body = ''.join(top)
        if i - m.end() < 2000 and re.search(r'\b(days|random)\s*=\s*[\d@]', body):
            ref = _ID_REF.search(body)
            if ref:
                out.add(ref.group(1))
    return out


def _plain_key(v) -> bool:
    """A definition's key written out, not a block, a parameter or a scope."""
    return isinstance(v, str) and not any(c in v for c in '$@:.') and v not in ('random', 'this')


def _what(place: str | None) -> str | None:
    """What a scope block is, by its name as written: `event_target:mechanocalibrator_planet`, `from`
    in a planet's event are guessed only where the name says so."""
    if not place:
        return None
    if re.search(r'planet|capital|colony', place, re.I):
        return 'planet'
    if re.search(r'fleet|ship', place, re.I):
        return 'ship'
    return None


def _new_owner(target: str) -> str:
    """Who `set_owner = <target>` gives a planet or ship to: `us` (root, its owner), `other` (a
    country an event made or names: `event_target:graygoo_country`), else `?` (prev, from: it
    depends on the chain of scopes)."""
    t = target.lower()
    if t in ('root', 'root.owner', 'owner'):
        return 'us'
    if t.startswith('event_target:') or 'country' in t:
        return 'other'
    return '?'


def _owner_is_us(entries: list[tuple]) -> bool:
    """Whether a `create_fleet` block gives the fleet to the scope's own empire (root, owner,
    prev…) rather than to a country an event made or names by target."""
    def owners(block):
        for k, _, v in block:
            if k in ('set_owner', 'owner') and isinstance(v, str):
                yield v
            elif _is_block(v):
                yield from owners(v)
    found = list(owners(entries))
    return bool(found) and all(re.search(r'root|owner|^prev|^this|^from', o) and 'event_target' not in o
                               for o in found)


def _distinct_options(options: list[dict]) -> list[dict]:
    """Options alike in name, condition and effect once: variants the game tells apart only by
    `exclusive_trigger` (distar.3057's ten "Excellent." — one per species trait modified). Where
    any merged, each option gets `n`: the indices of the `option` blocks it stands for, in file
    order, which a save's choice history names (`open_player_event_selection_history`); elsewhere
    an option's place is its index."""
    out, at = [], {}
    for i, o in enumerate(options):
        s = json.dumps(o, sort_keys=True)
        if s in at:
            at[s].append(i)
        else:
            at[s] = [i]
            out.append(o)
    if len(out) == len(options):
        return out
    return [{**o, 'n': at[json.dumps(o, sort_keys=True)]} for o in out]


def _dedupe(effects: list[dict]) -> list[dict]:
    """Repeated identical effects once (a scripted effect's branches adding the same trait)."""
    out, seen = [], set()
    for e in effects:
        s = json.dumps(e, sort_keys=True)
        if e['t'] in ('event', 'random', 'if', 'res', 'months', 'xp') or s not in seen:
            out.append(e)
            seen.add(s)
    return out


def tree_json(tree: list[dict]) -> str | None:
    return json.dumps(tree, ensure_ascii=False, separators=(',', ':')) if tree else None


# ── Extraction ────────────────────────────────────────────────────────────────

def _read(f: Path) -> str:
    return f.read_text(encoding='utf-8-sig', errors='replace')


def _ordered_definitions(d: Path) -> dict[str, list]:
    """Every top-level definition of a `common/` folder, parsed in file order (later files win)."""
    out: dict[str, list] = {}
    if not d.is_dir():
        print(f"  WARNING: {d} not found", file=sys.stderr)
        return out
    for f in sorted(d.glob('*.txt')):
        if f.name.startswith('99_README'):
            continue
        for k, _, v in parse_ordered(_read(f)):
            if _is_block(v):
                out[k] = v
    return out


def load_outcomes(install_dir: Path, loc: dict[str, str], scripted_vars: dict[str, float],
                  load_inline) -> Outcomes:
    events: dict[str, str] = {}
    variables = dict(scripted_vars)
    refs: dict[str, int] = {}
    delayed: set[str] = set()
    files = sorted((install_dir / 'events').glob('*.txt')) + sorted((install_dir / 'common').glob('*/*.txt'))
    for f in files:
        text = _read(f)
        for m in _ID_REF.finditer(text):
            refs[m.group(1)] = refs.get(m.group(1), 0) + 1
        delayed |= delayed_ids(text)
    for f in sorted((install_dir / 'events').glob('*.txt')):
        for k, v in event_index(_read(f)).items():
            if k.startswith('@'):
                n = _num(v)
                if n is not None:
                    variables.setdefault(k, n)
            else:
                events[k] = v
    effects: dict[str, str] = {}
    for f in sorted((install_dir / 'common' / 'scripted_effects').glob('*.txt')):
        effects.update(definition_index(_read(f)))
    shared = frozenset(k for k, n in refs.items() if n >= SHARED_REFS)
    dlc = dlc_trigger_map(_scripted_trigger_index(install_dir))
    oc = Outcomes(events, effects, loc, variables, load_inline, shared, dlc,
                  species_trait_tags(_ordered_definitions(install_dir / 'common' / 'traits'), variables))
    oc.delayed = frozenset(delayed)
    oc.pop_unit = pop_unit_size(install_dir)
    return oc


def pop_unit_size(install_dir: Path) -> float | None:
    """NGameplay's POP_BULK_UNIT_SIZE: the pops a `create_pop_group` without `size` makes (100, 4.6)."""
    for f in sorted((install_dir / 'common' / 'defines').glob('*.txt'), reverse=True):
        m = re.search(r'\bPOP_BULK_UNIT_SIZE\s*=\s*([\d.]+)', _read(f))
        if m:
            return float(m.group(1))
    return None


def species_trait_tags(traits: dict[str, list], variables: dict[str, float]
                       ) -> dict[str, tuple[frozenset[str], float | None]]:
    """Every species trait (not a leader's) with tags → its tags and cost (`cost = { base = … }`
    read as its base)."""
    out = {}
    for key, entries in traits.items():
        tags = _get(entries, 'tags')
        if key.startswith('@') or _get(entries, 'leader_trait') is not None or not _is_block(tags):
            continue
        cost = _get(entries, 'cost')
        if _is_block(cost):
            cost = _get(cost, 'base')
        if isinstance(cost, str) and cost.startswith('@'):
            cost = variables.get(cost, cost)
        out[key] = (frozenset(k for k, _, _ in tags), _num(cost))
    return out


def extract_outcomes(install_dir: Path, oc: Outcomes, w, progress=sys.stderr) -> None:
    """`outcome` rows for every anomaly category, special project and dig site; `dig_site` rows
    with each site type's name and chapters."""
    common = install_dir / 'common'
    counts = {'anomaly': 0, 'project': 0, 'dig_site': 0, 'event': 0}

    def put(kind, key, tree, flags):
        j = tree_json(tree)
        if j:
            w.execute("INSERT OR REPLACE INTO outcome (kind, key, tree_json, flags_json) VALUES (?, ?, ?, ?)",
                      (kind, key, j, tree_json(flags)))
            counts[kind] += 1

    for key, cat in sorted(_ordered_definitions(common / 'anomalies').items()):
        if not key.startswith('@'):
            put('anomaly', key, *oc.collect(lambda: oc.root(_get(cat, 'on_success'), 'anomaly')))

    projects: dict[str, list] = {}
    d = common / 'special_projects'
    for f in sorted(d.glob('*.txt')):
        for k, _, v in parse_ordered(_read(f)):
            if k == 'special_project' and _is_block(v):
                pk = _get(v, 'key')
                if isinstance(pk, str):
                    projects[pk.strip('"')] = v
    for key, p in sorted(projects.items()):
        scope = _EVENT_SCOPES.get(str(_get(p, 'event_scope') or ''))
        put('project', key, *oc.collect(lambda: oc.root(_get(p, 'on_success') or [], scope=scope)))

    for key, site in sorted(_ordered_definitions(common / 'archaeological_site_types').items()):
        if key.startswith('@'):
            continue
        chapters, flags = [], []
        for k, _, v in site:
            if k == 'stage' and _is_block(v):
                ev = _get(v, 'event')
                diff = oc.value(_get(v, 'difficulty'))
                n = len(chapters) + 1
                e, f = oc.collect(lambda: oc.follow(ev, 0, _Ctx()) if isinstance(ev, str) else [], n)
                flags += f
                chapters.append({'t': 'chapter', 'n': n,
                                 'difficulty': _int_or_float(diff) if diff is not None else None,
                                 'e': e})
        desc = _get(site, 'desc')
        w.execute("INSERT OR REPLACE INTO dig_site (key, name, description, stages) VALUES (?, ?, ?, ?)",
                  (key, oc.text(key), _clean_loc(oc.loc[desc.strip('"')], oc.loc, keep_newlines=True)
                   if isinstance(desc, str) and desc.strip('"') in oc.loc else None, len(chapters)))
        put('dig_site', key, chapters, flags)

    # every choice a player can be shown, and every event fired with a delay: the dashboard looks up
    # a save's open event (`player_event`) and its scheduled ones (`delayed_event`)
    for eid in sorted(oc.events):
        if choice_event(oc.event(eid)) or eid in oc.delayed:
            put('event', eid, *oc.collect(lambda: oc.follow(eid, 0, _Ctx(choice_rows=True))))

    print(f"  outcomes: {counts['anomaly']} anomaly categories, {counts['project']} special projects, "
          f"{counts['dig_site']} dig sites, {counts['event']} choice and delayed events", file=progress)
    w.commit()
