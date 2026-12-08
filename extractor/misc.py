"""Extraction: DLC metadata, named colors, planet classes."""

import json
import re
from .dlc_dates import DLC_RELEASE_DATES
from .localisation import _clean_loc
from .modifiers import _block_modifier_values, _write_modifier_label
from .values import _to_list
from .writer import Writer


# ---------------------------------------------------------------------------
# Extraction: DLC metadata
# ---------------------------------------------------------------------------

def host_checks(texts, names) -> dict[str, int]:
    """How often each DLC name is checked with `host_has_dlc` in the script texts."""
    pattern = re.compile(r'host_has_dlc\s*=\s*"([^"]+)"')
    counts = dict.fromkeys(names, 0)
    for text in texts:
        for m in pattern.finditer(text):
            if m.group(1) in counts:
                counts[m.group(1)] += 1
    return counts


def _dlc_rows(info: dict, descriptors: list[dict], checks: dict[str, int] | None = None) -> list[tuple]:
    """Rows for `dlc`: every entry of dlc_info.txt, its category from the matching
    dlc/*/*.dlc descriptor (by name; only installed DLCs have one), its Steam release date and how
    often the game's scripts check for it."""
    dlcs = info.get('dlcs', {})
    if not isinstance(dlcs, dict):
        return []
    category = {d.get('name'): d.get('category') for d in descriptors if isinstance(d, dict)}
    rows = []
    for key, dlc_data in dlcs.items():
        if not isinstance(dlc_data, dict) or not dlc_data.get('name'):
            continue
        name     = dlc_data['name']
        steam_id = dlc_data.get('steam_id') or None
        rows.append((
            name, key, steam_id,
            1 if dlc_data.get('affects_gameplay', 'no') == 'yes' else 0,
            category.get(name),
            DLC_RELEASE_DATES.get(steam_id),
            (checks or {}).get(name, 0),
        ))
    return rows


def extract_dlc(info: dict, descriptors: list[dict], checks: dict[str, int], w: Writer,
                verbose: bool):
    for row in _dlc_rows(info, descriptors, checks):
        w.execute("""
            INSERT OR IGNORE INTO dlc (name, dlc_key, steam_id, affects_gameplay, category, release_date,
                                       host_checks)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, row)
        if verbose:
            print(f"  DLC: {row[0]} | {row[1]} | steam_id: {row[2]} | category: {row[4]} | released: {row[5]}")
    w.commit()


# ---------------------------------------------------------------------------
# Extraction: named_colors
# ---------------------------------------------------------------------------

def extract_named_colors(data: dict, source_file: str, w: Writer, verbose: bool):
    for color_key, color_data in data.items():
        if not isinstance(color_data, dict):
            continue
        color_vals = _to_list(color_data.get('color'))
        if len(color_vals) < 3:
            continue
        try:
            r, g, b = int(color_vals[0]), int(color_vals[1]), int(color_vals[2])
            a = int(color_vals[3]) if len(color_vals) > 3 else 255
        except (ValueError, TypeError):
            continue
        w.execute("""
            INSERT OR REPLACE INTO named_color (key, r, g, b, a, source_file)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (color_key, r, g, b, a, source_file))
        if verbose:
            print(f"  Color: {color_key} | rgba({r},{g},{b},{a})")
    w.commit()


def graphical_cultures(data: dict) -> list[tuple[str, str]]:
    """Each shipset (`common/graphical_culture`) with the ship kinds it builds (`ship_kinds`, a
    JSON list in file order; `[]` where it lists none). `uses_ship_category = bio_ship` asks the
    country's shipset for `bio_ship` — the Biogenesis shipsets, whose techs are the bio hulls
    (Stingers, not Battleships). Pure."""
    return sorted(
        (key, json.dumps([str(k).strip('"') for k in _to_list(v.get('ship_kinds'))]))
        for key, v in data.items() if isinstance(v, dict))


def extract_graphical_cultures(data: dict, w: Writer, verbose: bool) -> None:
    for key, kinds in graphical_cultures(data):
        w.execute('INSERT OR REPLACE INTO graphical_culture (key, ship_kinds_json) VALUES (?, ?)',
                  (key, kinds))
        if verbose:
            print(f"  Shipset: {key} {kinds}")
    w.commit()


# ---------------------------------------------------------------------------
# Extraction: planet classes
# ---------------------------------------------------------------------------

# Standard uninhabitable system bodies kept (beyond the colonizable worlds) so the
# reference covers home-system contents too; excludes stars and one-off event worlds.
_STANDARD_UNINHABITABLE = frozenset({
    'pc_barren', 'pc_barren_cold', 'pc_molten', 'pc_toxic', 'pc_frozen',
    'pc_gas_giant', 'pc_asteroid',
})


def extract_planet_classes(data: dict, loc: dict[str, str], w: Writer, verbose: bool):
    """Colonizable planet classes (+ the standard uninhabitable bodies) → planet_class."""
    order = 0
    for key, pdef in data.items():
        if not key.startswith('pc_') or not isinstance(pdef, dict):
            continue
        colonizable = 1 if str(pdef.get('colonizable')).strip() == 'yes' else 0
        if not colonizable and key not in _STANDARD_UNINHABITABLE:
            continue
        climate = pdef.get('climate')
        climate = climate.strip('"') if isinstance(climate, str) else None
        is_standard = 1 if str(pdef.get('initial')).strip() == 'yes' else 0
        ideal = 1 if str(pdef.get('ideal')).strip() == 'yes' else 0
        artificial = 1 if str(pdef.get('is_artificial_planet')).strip() == 'yes' else 0
        raw_name = loc.get(key)
        name = _clean_loc(raw_name, loc) if raw_name else None
        raw_desc = loc.get(f'{key}_desc')
        desc = _clean_loc(raw_desc, loc, keep_newlines=True) if raw_desc else None
        w.execute(
            """INSERT OR REPLACE INTO planet_class
                   (key, name, climate, colonizable, is_standard, ideal, artificial, description,
                    sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (key, name, climate, colonizable, is_standard, ideal, artificial, desc, order),
        )
        # what a colony on it gets: Gaia's +10% job output, an Ecumenopolis' …
        modifier = pdef.get('modifier')
        for m_order, (mk, mv) in enumerate(
                _block_modifier_values(modifier, {}) if isinstance(modifier, dict) else []):
            w.execute("INSERT OR IGNORE INTO planet_class_modifier (planet_class, modifier_key, modifier_value, sort_order) VALUES (?, ?, ?, ?)",
                      (key, mk, mv, m_order))
            _write_modifier_label(w, loc, mk)
        if verbose:
            print(f"  planet_class {key} | {name} | climate={climate} colonizable={colonizable}")
        order += 1
    w.commit()


# ---------------------------------------------------------------------------
# Extraction: prescripted names
# ---------------------------------------------------------------------------

_SHIP_NAME = re.compile(r'^[A-Za-z0-9]+_(SHIP|FLEET|ARMY|PLANET)_(.+)$')


def _ship_name(key: str, text: str) -> bool:
    """A name list's ship, fleet, army or planet name whose text is more than its key's tail
    (`HUM1_SHIP_PeshnabtheFaithful` = "Peshnab the Faithful", `NECROID1_FLEET_MaelstromFleet` =
    "Maelstrom Fleet", `HUMAN1_PLANET_StPomeroy` = "St. Pomeroy"): a save names them, a nomad's
    arkship colony and a colony named from the list among them, by key."""
    m = _SHIP_NAME.match(key)
    if not m or m.group(2) == text:
        return False
    # a planet name's tail is mixed case; an all-caps one is a text key
    # (`ADD_PLANET_DEVASTATION_EFFECT`) — ship names may be all caps (`CUTHOLOID_SHIP_COMMON_1`)
    return m.group(1) != 'PLANET' or m.group(2) != m.group(2).upper()


# A scope command in a name (`[fotd_country.GetSpeciesName] Commune`): a save names its value
# under that same key, so it is kept as a `$…$` placeholder the reader fills in.
_NAME_SCOPE_CMD = re.compile(r'\[(\w+(?:\.\w+)+)\]')


def _name_text(text: str, loc: dict[str, str]) -> str:
    return _clean_loc(_NAME_SCOPE_CMD.sub(r'$\1$', text), loc)


def prescripted_names(loc: dict[str, str], name_keys: set[str] = frozenset()) -> list[tuple[str, str]]:
    """The loc of every PRESCRIPTED_* / EMPIRE_DESIGN_* key, of the `name_keys` (random-name
    entries that are localisation keys) and of ship, fleet, army and planet names that differ from their
    key, sorted (determinism). A scope command in the text stays as a `$scope.Command$` placeholder
    (`NAME_fotd_seperatists` = "$fotd_country.GetSpeciesName$ Commune"): the save fills it."""
    return sorted((k, _name_text(v, loc)) for k, v in loc.items()
                  if (k.startswith(('PRESCRIPTED_', 'EMPIRE_DESIGN_')) or k in name_keys
                      or _ship_name(k, v))
                  and v and _name_text(v, loc))


def random_name_keys(text: str) -> set[str]:
    """The quoted entries of a common/random_names file. Some are localisation keys the game
    resolves (`voidworm_star_names`: "VOIDWORM_SYSTEM_12" = "Papqaqtet"; "Abaddons_Demesne" =
    "Abaddon's Demesne"), and a save names its systems by them."""
    return set(re.findall(r'"([A-Za-z][A-Za-z0-9_]*)"', text))


_SPECIES_NAME = re.compile(r'\b(?:name|plural|home_planet|home_system)\s*=\s*"?([A-Za-z][A-Za-z0-9_-]*)"?')


def species_name_keys(text: str) -> set[str]:
    """The keys of a common/species_names file: a species' name, plural, home planet and home
    system. A save names an empire by them (`AofB` with `SPEC_Backatta_system` = "Authority of
    Ba Grax"), and the home system's text is no shortening of its key."""
    return set(_SPECIES_NAME.findall(text))


_SET_NAME = re.compile(r'\bset_name\s*=\s*"?([A-Za-z][A-Za-z0-9_.]*)"?')


def set_name_keys(text: str) -> set[str]:
    """The keys of plain `set_name = <key>` in events and common script: a save names what an
    event renamed by its key (`grand_archive.2800.name` = "False Asteroid", the Cutholoids' first
    contact). The block form (`set_name = { key = … variable_string = … }`) fills in a variable
    at run time, so its text alone would be wrong: not taken."""
    return set(_SET_NAME.findall(text))


_TOP_BLOCK = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\{', re.MULTILINE)
_SET_NAME_PARAM = re.compile(r'\bset_name\s*=\s*\$(\w+)\$')


def set_name_params(text: str) -> dict[str, set[str]]:
    """Scripted effects that rename by a parameter, `set_name = $KEY$`, with those parameters
    (our Ancient Highway mod: `ahw_rename_system = { set_name = $KEY$ … }`). Top-level blocks only,
    bounded by their braces."""
    out: dict[str, set[str]] = {}
    for m in _TOP_BLOCK.finditer(text):
        depth, i = 0, m.end() - 1
        while i < len(text):
            depth += {'{': 1, '}': -1}.get(text[i], 0)
            if depth == 0:
                break
            i += 1
        if params := set(_SET_NAME_PARAM.findall(text[m.end():i])):
            out[m.group(1)] = params
    return out


def param_name_keys(text: str, effects: dict[str, set[str]], loc_keys) -> set[str]:
    """The loc keys handed to those effects (`set_name_params`): each call's parameter value, a
    `$X$` in it (a parameter of the caller) matching any word — `KEY = ahw_portal_$R$_1` gives
    `ahw_portal_3_1` ("Dovhar 31") and the other reaches'. A save names what they renamed by the key."""
    out: set[str] = set()
    for effect, params in effects.items():
        for call in re.finditer(rf'\b{re.escape(effect)}\s*=\s*\{{([^{{}}]*)\}}', text):
            for p in params:
                for v in re.findall(rf'\b{re.escape(p)}\s*=\s*"?([A-Za-z0-9_.$]+)"?', call.group(1)):
                    if '$' not in v:
                        out.add(v)
                        continue
                    pat = re.compile(re.sub(r'\\\$\w+\\\$', '[A-Za-z0-9_]+', re.escape(v)))
                    out |= {k for k in loc_keys if pat.fullmatch(k)}
    return out


def extract_prescripted_names(loc: dict[str, str], name_keys: set[str], w: Writer) -> None:
    for key, text in prescripted_names(loc, name_keys):
        w.execute("INSERT INTO prescripted_name (key, text) VALUES (?, ?)", (key, text))
    w.commit()
