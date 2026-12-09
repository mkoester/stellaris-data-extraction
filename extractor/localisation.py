"""Localisation loading and text cleanup ($KEY$ refs, £icons£, [commands], §codes§)."""

from pathlib import Path
import re


_LOC_INLINE_REF = re.compile(r'\$([\w.]+)\$')
_LOC_FMT_CODE   = re.compile(r'§.')          # §X / §! colour codes
_LOC_ICON       = re.compile(r'£(\w+?)(?:\|\w+)?£')  # £icon£ (or £icon|frame£)
_LOC_JOB_ICON   = re.compile(r'£job_(\w+?)(?:\|\w+)?£')  # a job's icon: the job is named next to it
_LOC_JOB_REF    = re.compile(r'\$job_(\w+?)(_plural)?(?:_with_icon)?\$')  # a job's name
# A building's, technology's or trait's name: `£building£ §Y$building_private_shipyards$§!`
_LOC_NAME_REF   = re.compile(r'\$((building|tech|trait)_\w+?)\$')
_NAME_KIND      = {'building': 'building', 'tech': 'technology', 'trait': 'trait'}
_NOT_A_NAME     = ('_desc', '_tooltip', '_effect', '_effects')  # loc keys that are texts, not names
# Job icons in front of a highlighted phrase name the jobs it means:
# `[foundry.GetIcon] [artisan.GetIcon] §YIndustrial Jobs§!` (Catalytic Processing)
_LOC_JOB_GROUP  = re.compile(r'((?:\[\w+\.GetIcon\]\s*)+)§Y([^§]+)§!')
_LOC_GET_ICON   = re.compile(r'\[(\w+)\.GetIcon\]')
# Scripted-loc concept tag: ['concept_key'], ['type:key'] (e.g. ['technology:tech_x'],
# ['building:building_x']), each optionally with ', inline display text'.
_LOC_CONCEPT    = re.compile(r"\['([\w:]+)'(?:,\s*([^\]]*))?\]")

def _concept_sub(m: re.Match, loc: dict[str, str] | None = None,
                 refs: list[tuple[str, str]] | None = None) -> str:
    """['concept_x'] / ['type:key'] → the inline text if given, else a $key$ ref the
    expansion loop resolves (['technology:tech_psionic_aura'] → $tech_psionic_aura$).
    An icon in the inline text only decorates the name, so it goes (['concept_powered_exoskeletons',
    £engineering_research£ $tech_…$] read "Engineering Research Powered Exoskeletons").
    With `refs`, the name shown and the tag's token are recorded: what the text names."""
    token, inline = m.group(1), m.group(2)
    key = token.rsplit(':', 1)[1] if ':' in token else token   # policy:<policy>:<option> → option
    text = _LOC_ICON.sub('', inline).strip() if inline else f'${key}$'
    if refs is not None and loc is not None:
        refs.append((_clean_loc(text, loc), token))
    return text
# A job-scope name command, e.g. [foundry.GetNamePlural] — resolvable to the job's loc
# name ("Metallurgists"). Used in swap tooltips ("X are replaced with Y").
_LOC_SCOPE_NAME = re.compile(r'\[(\w+)\.GetName(Plural)?(?:WithIcon)?\]')
# A bare scripted-loc command, e.g. [GetResearcherPluralWithIcon] (common/scripted_loc).
_LOC_SCRIPTED   = re.compile(r'\[(\w+)\]')
# Scripted-loc command → the loc key it shows for a regular empire, for the commands that
# name a job (set once per run by set_scripted_loc; empty = none resolved).
_SCRIPTED_LOC: dict[str, str] = {}


def scripted_loc_jobs(defined_texts: list[dict]) -> dict[str, str]:
    """Job-naming scripted-loc commands → loc key. The choice is per empire type at runtime;
    take `default`, else the first variant (the regular empire's). Pure."""
    out: dict[str, str] = {}
    for d in defined_texts:
        name = d.get('name')
        if not isinstance(name, str):
            continue
        key = d.get('default')
        if not isinstance(key, str):
            texts = [t for t in (d.get('text') if isinstance(d.get('text'), list)
                                 else [d.get('text')]) if isinstance(t, dict)]
            key = next((t['localization_key'] for t in texts
                        if isinstance(t.get('localization_key'), str)), None)
        if isinstance(key, str) and key.startswith('job_'):
            out[name] = key
    return out


def empty_default_texts(defined_texts: list[dict]) -> set[str]:
    """Scripted-loc commands that show nothing unless one of their cases matches
    (`default = EMPTY_STRING`, every `text` with a `trigger`): 4.6.2's
    GetNomadResearchAgreementExcavationText, empty for every empire but a nomad. Pure."""
    out: set[str] = set()
    for d in defined_texts:
        name = d.get('name')
        raw = d.get('text')
        texts = [t for t in (raw if isinstance(raw, list) else [raw]) if isinstance(t, dict)]
        if (isinstance(name, str) and texts and d.get('default') == 'EMPTY_STRING'
                and all('trigger' in t for t in texts)):
            out.add(name)
    return out


def drop_empty_calls(loc: dict[str, str], names: set[str]) -> int:
    """Removes every call of those commands (`[Actor.GetX]`, `[GetX]`) from the texts, in place:
    the text an empire none of their cases match reads. Returns how many texts changed."""
    if not names:
        return 0
    call = re.compile(r'\[(?:\w+\.)?(?:' + '|'.join(map(re.escape, sorted(names))) + r')\]')
    n = 0
    for k, v in loc.items():
        nv = call.sub('', v)
        if nv != v:
            loc[k] = nv
            n += 1
    return n


def set_scripted_loc(mapping: dict[str, str]) -> None:
    _SCRIPTED_LOC.clear()
    _SCRIPTED_LOC.update(mapping)


def _scope_name(loc: dict[str, str]):
    """Substitution for _LOC_SCOPE_NAME: a job's name, else a pop category's, else ''."""
    def sub(m: re.Match) -> str:
        scope, plural = m.group(1), '_plural' if m.group(2) else ''
        job = loc.get(f'job_{scope}{plural}')
        if job is not None:
            return job
        return loc.get(f'{scope}{plural}', '') if scope.startswith('pop_cat_') else ''
    return sub


# Any remaining bracket command, e.g. [This.GetName] — not statically resolvable.
_LOC_COMMAND    = re.compile(r'\[[^\]]*\]')

# Icons that are pure decoration / category markers — their name is never useful
# text (it only ever sits next to the thing it depicts), so drop them outright.
_ICON_DROP      = re.compile(r'^(job|mod|trigger|leader|relic|tradition|edict|ascension|pop_cat)_|^building$|_node$')

def _render_icon(m: re.Match) -> str:
    """£icon£ → its name as words, unless it's a decoration icon (dropped). Resource
    icons survive so a label like "£unity£ Produced per 100" keeps the resource. A
    `mod_planet_<stat>_<add|mult>` icon wraps a stat (e.g. mod_planet_stability_add)
    — render the stat so those labels keep it, rather than dropping the whole icon."""
    name = m.group(1)
    mp = re.match(r'^mod_planet_(.+?)_(?:add|mult)$', name)
    if mp:
        return _icon_words(mp.group(1))
    if _ICON_DROP.search(name):
        return ' '
    name = re.sub(r'^sr_', '', name)   # strategic-resource icon prefix (sr_living_metal
                                       # → "Living Metal", matching its $sr_…$ text twin)
    return _icon_words(name)

# Rendered icon words are wrapped in these private-use markers until _drop_icon_echo
# has seen them, so it can tell an icon's word from the same word written in the text.
_ICON_OPEN, _ICON_CLOSE = '\ue000', '\ue001'
_ICON_SPAN = re.compile(f'{_ICON_OPEN}([^{_ICON_CLOSE}]*){_ICON_CLOSE}')

def _icon_words(name: str) -> str:
    return f' {_ICON_OPEN}{name.replace("_", " ").title()}{_ICON_CLOSE} '

def _drop_icon_echo(s: str, reach: int = 3) -> str:
    """Drop an icon's word when the clause repeats it within `reach` words after it —
    "£pop£ §HOrganic Pops§!" → "Organic Pops", not "Pop Organic Pops" — and unwrap
    every other icon word. Stops at clause punctuation, so "£pop£ is enslaved" and
    "£pop£ gained: 3 pops" keep their icon word."""
    def sub(m: re.Match) -> str:
        name = [_wnorm(w) for w in m.group(1).split()]
        after = []
        for tok in _ICON_SPAN.sub(r'\1', s[m.end():]).split()[:reach + len(name)]:
            after.append(_wnorm(tok))
            if re.search(r'[.,;:!?)]$', tok):
                break
        k = len(name)
        echoed = any(after[i:i + k] == name for i in range(min(reach, len(after) - k) + 1))
        return '' if echoed else m.group(1)
    return _ICON_SPAN.sub(sub, s)

def _wnorm(w: str) -> str:
    """Word key for de-duplication: lowercased, punctuation-free, plural-folded."""
    w = re.sub(r'\W', '', w.lower())
    return w[:-1] if len(w) > 3 and w.endswith('s') else w

def _dedup_adjacent(s: str) -> str:
    """Collapse an icon name that just repeats the phrase beside it — single word
    ("Official Official Capacity" → "Official Capacity") or multi-word ("Consumer
    Goods Consumer Goods" → "Consumer Goods"). Keeps the *later* copy (the
    proper-cased / plural loc name). Icon names are ≤3 words, so that bounds the
    repeat length we look for. An icon's name carries no punctuation, so a first copy
    ending a clause is no echo, and neither is a word that differs by an apostrophe:
    "Very well. We'll see" stays whole (C.A.R.E., ancrel.2062.a)."""
    toks = s.split()                       # any-whitespace split (drops icon padding)
    norm = [_wnorm(t) if "'" not in t else t.lower() for t in toks]
    out: list[str] = []
    i, n = 0, len(toks)
    while i < n:
        dropped = False
        for k in range(min(3, (n - i) // 2), 0, -1):
            a, b = norm[i:i + k], norm[i + k:i + 2 * k]
            if all(a) and a == b and not re.search(r'[.,;!?]$', toks[i + k - 1]):
                i += k
                dropped = True
                break
        if not dropped:
            out.append(toks[i])
            i += 1
    return ' '.join(out)

_TIER = re.compile(r'^(\w+?)_([23])$')


def leveled_loc(key: str, loc: dict[str, str], suffix: str = '') -> str | None:
    """The raw loc text of `key + suffix`; for a leveled leader trait without its own
    (`leader_trait_expertise_computing_2`: the game shows the base trait's name with its tier),
    the base trait's, its name with the tier as a numeral ("Expertise: Computing II")."""
    if key + suffix in loc:
        return loc[key + suffix]
    m = _TIER.match(key)
    base = loc.get(m.group(1) + suffix) if m else None
    if base is None:
        return None
    return base if suffix else f"{base} {'I' * int(m.group(2))}"


def join_texts(texts) -> str | None:
    """Join several cleaned tooltip texts into one, one line each, dropping a line seen
    already — a second tooltip often restates the first and adds to it
    (`…_tt_2: "$…_tt$\\n…"`). None when nothing is left."""
    out: list[str] = []
    for t in texts:
        for line in (t or '').split('\n'):
            if line.strip() and line not in out:
                out.append(line)
    return '\n'.join(out) or None

# A $@scripted_variable$ ref, optionally with a Paradox number-format spec after '|'
# (e.g. $@cost|%0$). These only resolve when the caller passes the `variables` map.
_SCRIPTED_VAR_REF = re.compile(r'\$(@\w+)(?:\|([^$]*))?\$')

def _fmt_scripted(value: float, fmt: str | None) -> str:
    """Format a scripted-variable value per its loc format spec (the part after '|'):
    `%` = percentage (×100, trailing %); a digit sets decimal places; `+` forces a sign.
    E.g. -0.25 with `%0` → "-25%", 1.5 with `1` → "1.5"."""
    fmt = fmt or ''
    pct = '%' in fmt
    dm = re.search(r'\d', fmt)
    decimals = int(dm.group()) if dm else (0 if pct else 2)
    v = value * 100 if pct else value
    out = f'{v:.{decimals}f}'
    if '+' in fmt and value > 0:
        out = '+' + out
    return out + ('%' if pct else '')

def _clean_loc(s: str, loc: dict[str, str], keep_newlines: bool = False,
               variables: dict[str, float] | None = None,
               refs: list[tuple[str, str]] | None = None) -> str:
    """Expand $KEY$ refs and ['concept', …] scripted-loc tags (up to 6 rounds),
    strip §X colour codes and [command] tags, and resolve £icon£ refs.

    Icons are pictures. Decoration/category icons (job/mod/trigger/building/…) are
    dropped; resource icons are rendered as their name so a label keeps its resource
    even when the loc doesn't repeat it ("£unity£ Produced per 100" → "Unity Produced
    per 100"). An icon name that simply repeats the word next to it is then collapsed
    ("£official£ Official Capacity" → "Official Capacity"). With keep_newlines=True
    the loc's \\n line breaks are preserved (tooltip rules stay on separate lines);
    otherwise everything collapses to one space-joined line (names, labels). When
    `variables` is given, $@scripted_var|fmt$ refs are resolved to formatted numbers.
    With `refs`, every (name, token) the text names is appended: concept tags
    (`concept_x`, `trait:trait_x`) and jobs (`job:<job>`, from a £job_x£ icon or a
    [x.GetName] command); `ref_tooltip` gives each one's tooltip. A name the cleaned text does
    not contain can be among them: the caller keeps those it finds."""
    # Concept tags and $KEY$ refs are interleaved each round: a $KEY$ can expand to text
    # that itself contains ['concept'] tags (and vice-versa), so resolve both until the
    # string stops changing — otherwise nested concepts survive only to be stripped as
    # [commands] below, leaving gaps (e.g. "Homeworld has a .").
    for _ in range(6):
        before = s
        s = _LOC_CONCEPT.sub(lambda m: _concept_sub(m, loc, refs), s)  # ['concept'] / ['type:key']
        if refs is not None:   # $job_foundry_plural$, $job_foundry_plural_with_icon$ name a job
            for m in _LOC_JOB_REF.finditer(s):
                if m.group(1).endswith(_NOT_A_NAME):   # $job_artificer_effect_desc$
                    continue
                if name := loc.get(f'job_{m.group(1)}{m.group(2) or ""}'):
                    refs.append((_clean_loc(name, loc), f'job:{m.group(1)}'))
            for m in _LOC_NAME_REF.finditer(s):
                name = loc.get(m.group(1))
                if name and not m.group(1).endswith(_NOT_A_NAME + ('_plural',)):
                    refs.append((_clean_loc(name, loc), f'{_NAME_KIND[m.group(2)]}:{m.group(1)}'))
        s = _LOC_INLINE_REF.sub(lambda m: loc.get(m.group(1), m.group(0)), s)  # $KEY$
        s = _LOC_SCRIPTED.sub(  # [GetResearcherPluralWithIcon] → $job_researcher_plural…$
            lambda m: f'${_SCRIPTED_LOC[m.group(1)]}$' if m.group(1) in _SCRIPTED_LOC
            else m.group(0), s)
        if s == before:
            break
    if variables is not None:
        s = _SCRIPTED_VAR_REF.sub(
            lambda m: _fmt_scripted(variables[m.group(1)], m.group(2))
            if m.group(1) in variables else m.group(0), s)
    # [foundry.GetNamePlural] → the job's loc name ("Metallurgists"), and a stratum's
    # [pop_cat_worker.GetNamePlural] → "Workers" (4.6's WORKERS_NO_ICON), before the generic
    # [command] strip would drop them. Other scopes fall through and are stripped.
    if refs is not None:
        for m in _LOC_JOB_GROUP.finditer(s):
            jobs = [j for j in _LOC_GET_ICON.findall(m.group(1)) if f'job_{j}' in loc]
            if jobs:
                refs.append((_clean_loc(m.group(2), loc),
                             f'job:{jobs[0]}' if len(jobs) == 1 else f'jobs:{",".join(jobs)}'))
        for m in _LOC_SCOPE_NAME.finditer(s):   # [foundry.GetNamePlural] names a job
            name = loc.get(f'job_{m.group(1)}{"_plural" if m.group(2) else ""}')
            if name:
                refs.append((_clean_loc(name, loc), f'job:{m.group(1)}'))
        for m in _LOC_JOB_ICON.finditer(s):     # £job_executive£ §Y$job_executive_plural$§!
            for suffix in ('', '_plural'):
                if name := loc.get(f'job_{m.group(1)}{suffix}'):
                    refs.append((_clean_loc(name, loc), f'job:{m.group(1)}'))
    s = _LOC_SCOPE_NAME.sub(_scope_name(loc), s)
    s = _LOC_COMMAND.sub('', s)        # drop leftover [Command.Chain] tags
    s = _LOC_FMT_CODE.sub('', s)       # strip §X colour codes
    s = _LOC_ICON.sub(_render_icon, s) # £icon£ → word (or dropped, if decoration)
    # Real newlines BEFORE de-dup so a \n actually separates tokens (otherwise
    # "Housing§!.\n§YGenerator" glues into one token and the repeated "Housing"
    # survives). Per line: remember its indentation ($t$ indents sub-items), then
    # de-dup its content.
    s = re.sub(r'\\n', '\n', s)        # literal \n → real line break (rule separator)
    s = re.sub(r'\\[tr]', ' ', s)      # \t \r → space
    rows: list[tuple[int, str]] = []
    for raw in s.split('\n'):
        content = _dedup_adjacent(_drop_icon_echo(raw))
        if content:
            # $t$ is four spaces: indent in those steps, so the space an icon leaves at the
            # start of a line ("\n£pop_cat_worker£ Workers") is no sub-item
            rows.append(((len(raw) - len(raw.lstrip())) // 4, content))
    if not keep_newlines:
        return re.sub(r'\s+', ' ', ' '.join(c for _, c in rows)).strip()
    # Tooltip: one rule per line, "- " bullet stripped. A more-indented line under a
    # header is one of its items — a tech under "Additional Starting Technologies:", a
    # modifier under "Mechanical Pops" — fold it up instead of leaving it dangling. A
    # header ends in ':', or has no ':' at all and ends no sentence. Under any other line
    # an indented one stays a line of its own: Mechanist's "Robot Pops: 800" is followed by
    # an indented "Mechanical Trait: Adaptive Frames", which is no item of it, and "Gain
    # access to the Cybernetics tradition tree." by "Requires an available Tradition slot".
    out: list[str] = []
    out_indents: list[int] = []
    headers: list[bool] = []   # the line, as written, is a header
    for indent, content in rows:
        body = re.sub(r'^[-•]\s*', '', content).strip()
        # Compare to the indent of the line it would attach to (not the previous row's)
        # so several siblings at the same sub-indent all join: "Terms:" + a + b + c.
        # The first joins with a space, the rest as a comma list.
        if out and indent > out_indents[-1] and headers[-1]:
            out[-1] += (' ' if out[-1].rstrip().endswith(':') else ', ') + body
        else:
            out.append(body)
            out_indents.append(indent)
            b = body.rstrip()
            headers.append(b.endswith(':') or (':' not in b and not b.endswith(('.', '!', '?'))))
    return '\n'.join(out)


def concept_overrides(concepts: dict) -> dict[str, str]:
    """common/game_concepts (parsed, merged) → {concept: its `tooltip_override`}, for the
    concepts whose tooltip is a game object's (`trait:trait_auto_mod_robotic`). Pure."""
    return {key: str(d['tooltip_override']).strip('"') for key, d in sorted(concepts.items())
            if isinstance(d, dict) and isinstance(d.get('tooltip_override'), str)}


_ICON_KIND = {'buildings': 'building', 'technologies': 'technology', 'traits': 'trait',
              'jobs': 'job'}


def concept_objects(concepts: dict) -> dict[str, str]:
    """common/game_concepts (parsed, merged) → {concept: the game object it stands for}: its
    `tooltip_override` (`trait:trait_auto_mod_robotic`), else the object its icon pictures
    (`gfx/interface/icons/buildings/building_robot_assembly_plant.dds` → building, `…/jobs/
    job_roboticist.dds` → job:roboticist). Concepts picturing anything else are left out. Pure."""
    out: dict[str, str] = {}
    for key, d in sorted(concepts.items()):
        if not isinstance(d, dict):
            continue
        override = d.get('tooltip_override')
        icon = re.match(r'gfx/interface/icons/(\w+)/(\w+)\.dds$', str(d.get('icon', '')).strip('"'))
        if isinstance(override, str):
            out[key] = override.strip('"')
        elif icon and icon.group(1) in _ICON_KIND:
            kind, name = _ICON_KIND[icon.group(1)], icon.group(2)
            out[key] = f'job:{name.removeprefix("job_")}' if kind == 'job' else f'{kind}:{name}'
    return out


def ref_object(token: str, objects: dict[str, str]) -> str | None:
    """The game object a `refs` token stands for, as "<kind>:<key>" (job, jobs, building,
    technology, trait): the token itself, or the concept's from `concept_objects`. None for
    anything else (an edict, an authority, a concept that pictures no object). Pure."""
    token = objects.get(token, token)
    kind = token.partition(':')[0]
    return token if kind in ('job', 'jobs', 'building', 'technology', 'trait') else None


def shown_alone(label: str, labels: list[str], text: str | None) -> bool:
    """Whether `text` shows `label` other than as part of a longer one of `labels`
    ("Executive" only inside "Executives": no). Pure."""
    rest = text or ''
    for longer in sorted({l for l in labels if label in l and l != label}, key=len, reverse=True):
        rest = rest.replace(longer, '\0')
    return label in rest


def ref_tooltip(token: str, loc: dict[str, str], overrides: dict[str, str],
                variables: dict[str, float] | None = None) -> str | None:
    """The game's tooltip for what a text names (a `refs` token of _clean_loc), cleaned:
    a job's effect text (`job_<job>_effect_desc`); a concept's `<concept>_desc`, unless
    common/game_concepts gives it a `tooltip_override` (`trait:trait_auto_mod_robotic`), whose
    object's `<key>_desc` the game shows instead — as for a typed tag (`technology:tech_x`).
    None when there is no such text. Pure."""
    if token.startswith('jobs:'):   # a group: its jobs' names
        names = [loc.get(f'job_{j}_plural') or loc.get(f'job_{j}') for j in token[5:].split(',')]
        return ', '.join(_clean_loc(n, loc) for n in names if n) or None
    if token.startswith('job:'):
        job = token[4:]
        raw = loc.get(f'job_{job}_effect_desc') or loc.get(f'job_{job}_desc')
    elif token in overrides:
        return ref_tooltip(overrides[token], loc, {}, variables)
    else:
        raw = loc.get(f'{token.rsplit(":", 1)[-1]}_desc')
    if not raw:
        return None
    return _clean_loc(raw, loc, keep_newlines=True, variables=variables) or None


# ---------------------------------------------------------------------------
# Localisation parsing (for species class display names)
# ---------------------------------------------------------------------------

# Leading whitespace is optional: most files indent entries, but some DLC files
# (e.g. the Infernals Species Pack) put them at column 0. The `l_english:` header
# never matches (it has no "value"); `#` comments aren't word-initial. The value runs to the
# line's last quote before an optional `# comment`: quotes inside it are text
# (`miracle_cream: ""Ageless" Miracle Cream"`; 1519 values in 4.5.4 were cut at the first one).
_LOC_ENTRY = re.compile(r'^[ \t]*(\w[\w.]*):(\d*)[ \t]+"(.*?)"[ \t]*(?:#.*)?$', re.MULTILINE)


_LOC_REF = re.compile(r'^\$([\w.]+)\$$')


def load_localisation(loc_dir: Path) -> dict[str, str]:
    """
    Parse all .yml localisation files, returning {key: label}.
    When the same key appears multiple times, the entry with the highest
    version number wins (`:2` beats `:0`: the game's way to win the load-order fight,
    `stellaris-modding-insights` doc 06; 4.6.1 vanilla never repeats a key at another
    version, so it decides only between a mod and the game — Sort Those Buildings'
    `building_mineral_purification_hub:0 "… Placeholder"` against the game's `:2`), on a tie
    the first file read (a mod's own files sort after the game's, `mods.after_game`), and a
    key in a `replace/` folder (a mod's override) wins over all. Single-token $KEY$ references
    are resolved through chains of them (4.5.2 `tr_psionics_shroud_psi_corps` →
    `$tr_psionics_psi_corps$` → `$building_psi_corps$` → "Psi Corps"); unresolvable ones — a
    missing key, a cycle — are dropped (NULL).
    """
    best: dict[str, tuple[int, str]] = {}  # key → (version, label)
    replaced: set[str] = set()  # keys a `replace/` file set: they win over every other file
    for f in sorted(loc_dir.rglob('*.yml')):
        try:
            text = f.read_text(encoding='utf-8-sig', errors='replace')
        except Exception:
            continue
        replace = 'replace' in f.relative_to(loc_dir).parts[:-1]
        for m in _LOC_ENTRY.finditer(text):
            key, ver_str, label = m.group(1), m.group(2), m.group(3)
            ver = int(ver_str) if ver_str else 0
            if replace and key not in replaced:
                best[key] = (ver, label)
                replaced.add(key)
            elif key not in replaced and (key not in best or ver > best[key][0]):
                best[key] = (ver, label)
    raw = {k: lbl for k, (_, lbl) in best.items()}

    def resolve(key: str) -> str | None:
        seen: set[str] = set()
        while (lbl := raw.get(key)) is not None and (ref := _LOC_REF.match(lbl)):
            if key in seen:
                return None  # a cycle
            seen.add(key)
            key = ref.group(1)
        return lbl if lbl or not seen else None  # an empty label stays, a reference to one not

    # from the raw labels, so the result does not depend on the order keys are visited
    return {k: v for k in raw if (v := resolve(k)) is not None}


def inline_refs(text: str, loc: dict[str, str]) -> str:
    """`$key$` references inside a text replaced by their loc, one level deep (focus requirements
    "£trigger_yes£ $conquest.100.req$", leader traits "$trait_ruler_eye_for_talent$ II")."""
    return re.sub(r'\$([\w.]+)\$', lambda m: loc.get(m.group(1), m.group(0)), text)
