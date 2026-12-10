# stellaris-data-extraction

Extracts Stellaris game data into SQL/SQLite for `stellaris-empire-planner`. Python 3.10+, stdlib
only.

Cross-project conventions come from the OKF vault; workspace rules from `../AGENTS.md`. **The DB
schema, the full pipeline step list, the project layout and the key-constant tables are in
`docs/design-notes.md`** — read it when you need the field-level detail.

## Commands

```bash
python3 stellaris-extract.py <STELLARIS_DIR>                  # SQL → stdout, progress → stderr
python3 stellaris-extract.py <STELLARIS_DIR> --out a.sql --sqlite a.db
scripts/test                                                  # unit tests, stdlib only
```

Game install: `~/.local/share/Steam/steamapps/common/Stellaris`. After any extraction change,
regenerate **both** outputs in one run:

```sh
python3 stellaris-extract.py <STELLARIS_DIR> --out sql/stellaris.sql --sqlite sqlite/stellaris.sqlite
```

The Mac's install gives a byte-identical dump to the Linux one (4.5.2, checked 2026-10-25), so
either machine may regenerate it. A fresh clone has no `sqlite/` (gitignored): `mkdir sqlite`
first, or the run stops at "directory does not exist".

**⚠ The committed dump `sql/stellaris.sql` is what the deployment builds from** (`build-sqlite.sh`
on the server). Regenerating only the gitignored SQLite works locally and then 500s in production
on missing columns. Check: `git status` lists `sql/stellaris.sql` as modified.

**The dump must be the public game's, made by this code.** The extractor refuses to write
`sql/stellaris.sql` or `sqlite/stellaris.sqlite` while Steam has a beta installed (or cannot tell:
no `steamapps/appmanifest_281990.acf`), and records `meta.steam_branch`; write a beta's data
elsewhere (`--out $TMPDIR/beta.sql`). `scripts/release-check` fails on a dump whose tables differ
from `extractor/schema.py` or whose branch is not `public`. `python3 -m extractor.steam <game dir>`
prints the installed branch.

**`scripts/release-check` sees only the tables' shape** (`dump_check.py`: each `CREATE TABLE`, comments
dropped, and the Steam branch). A change to which rows or what JSON the code writes passes it with
the old dump: the outcome trees of 2026-11-29 (choice and delayed events, ~4000 rows) were committed
on `develop` during the 4.6.1 beta without a regenerated dump. Before a release, regenerate on the
public game whatever `git log` shows changed since the last dump commit.

**v0.1.5 shipped a stale dump** (4.5.2's, from older code — the Linux machine had the 4.5.3 beta);
v0.1.6 fixed it. **Compare a regenerated dump table by table with the last one** (rows only in one,
columns turning NULL — the "After a game update" section's method): v0.1.6's was the first run of
v0.1.5's code on 4.5.2 files, and that comparison is what showed nothing was lost.

**All code is English** — names, comments and output — even when the session is in German.

## Mods (`--mod DIR`, 2026-11-08)

`--mod <folder>` (repeat, in load order; the folder a descriptor's `path` names, or the zip an older
mod's `archive` names — `unpack()` refuses entries outside the mod, 2026-11-09) extracts the game
with those mods: `extractor/mods.py` builds a merged copy of the install folder in a temp dir
(links, filtered copies where a definition is overridden) and the readers run on it unchanged. The
game's rules: a file replaces the file at the same path; in a `common/` folder a key defined in two
files takes the later file's (`zzz_` prefixes), in `scripted_variables` the first (`!!`);
`on_actions`, `defines` (every file now merged, later value wins) and `inline_scripts` are left to
merge; English localisation outside `english/` is moved in, `replace/` keys win; otherwise the
game's text beats a mod's (a mod's own files sort last, `after_game`), and of one key the highest
version wins (Sort Those Buildings' "… Placeholder" names, 2026-11-27). `meta.mods` lists
name, version, folder and how many definitions each overrode. **Refused for `sql/stellaris.sql` and
`sqlite/stellaris.sqlite`** — the release outputs are the unmodded game's. Without `--mod` the dump
is byte-identical to before (checked 2026-11-08). The empire dashboard passes its playset's mods.

**`--cache DIR`** (2026-11-09) pickles each `parse_file` result under the hash of the file's bytes
plus the parser's own code (`clausewitz.py`), so files `overlay` cut get their own entry, vanilla
files hit for any mod set, and a parser change misses everything. Entries unused for 60 days are
pruned at the end of a run. Measured with 45 mods (Linux, 4.5.3): 34 s before → 14 s cold, 10 s
warm; the game alone 9 s → 6 s warm; every dump byte-identical to the uncached one. What is left of
a warm run is the overlay's span scan (`top_level_spans` over every `common/` folder a mod
touches) and localisation cleaning, not parsing.

## ⚠ Determinism

Output must be **byte-identical between runs**. Set iteration order varies with Python's hash seed,
so any "pick or iterate from a set" extraction code must go through `sorted(...)`.

**Prove it with explicit hash seeds, not repeated runs.** Two plain runs only *probably* draw
different seeds, so a pass proves almost nothing:

```sh
PYTHONHASHSEED=1 … > a.sql ; PYTHONHASHSEED=2 … > b.sql ; cmp a.sql b.sql
```

That is a check that can actually fail — the pre-refactor monolith diverges between the two seeds
and the `extractor/` package does not.

## ⚠ The Clausewitz parser

The game's script format has quirks that produce silently wrong trees rather than errors:

- **Duplicate keys are promoted to a list** — `option = {…} option = {…}` becomes
  `{'option': [d1, d2]}`. Code reading such a key must handle both shapes.
  **That also loses the order between different keys**, which effect scripts depend on (a zone
  added before the building put into it). Read effects with `parse_ordered()` in `game_start.py`,
  which keeps file order and parses only `limit` blocks as dicts.
- **A block mixing bare entries with `key = value` loses the bare ones**, and a repeated key
  whose values are lists merges them into one list: `{ OR = { a b } c OR = { d e } }` parses as
  `{'OR': ['a', 'b', ['d', 'e']]}` — `c` is gone, and so is the grouping. Mega-Engineering and six
  other techs read as needing no tech until 2026-10-31 (`prerequisite_blocks` in tech.py now uses
  `parse_ordered()`). Suspect this wherever a list can hold an `OR`/`AND`/`NOT` group.
- **A comparison parses only inside a block**: at the top level `support >= 0.1` becomes
  `{'>': '0.1'}`. Game files never have one there, but a test parsing a fragment must wrap it
  (`potential = { … }`, `TestDemandCondition` in `tests/test_politics.py`, 2026-11-27).
- **`key { }` without `=` is valid** and parses the same as `key = { }`.
- **A quoted key keeps its quotes** — `section_slots = { "mid" = { … } }` gives the key `'"mid"'`,
  while quoted values are stripped. Strip keys you read as data (`size_row` in ships.py,
  2026-11-09).
- **Anonymous sub-blocks** (`{ key = X }` inside a list) consume the `{` as a key and recurse. This
  was a bug fix: previously the stray `}` terminated the **wrong outer block**, making later keys
  unreachable — which reads as the game not defining them. **Their content is discarded**: a block
  of nothing but anonymous blocks parses as `{}`. Where the data lives there (a specialist type's
  `levels = { { … } { … } }`), key them at the token level before parsing, as `keyed_levels()` in
  `diplomacy.py` does — not by changing the parser, which every table reads through (2026-11-12).
- **`@variable` references resolve per file**, from that file's top-level `@key = value` entries.
- **Comparisons** (`num_ascension_perks > 2`) parse as `Cmp(op, value)`. This was a bug fix: a
  comparison used to turn its block into a token list, silently dropping the block's other keys.
- **Typed colours lose their values** — `map = rgb { 151 14 18 }` parses as `{'map': 'rgb'}`, the
  block dropped without an error (the keys after it survive). `flags/colors.txt` is read by regex
  for that reason (`flag_colors()` in `empires.py`).
- **`_to_list` turns a single block into its keys**, not `[block]`: `inline_script = { script = …
  ENERGY_COST = … }` read with it gives `['script', 'ENERGY_COST']`. Read a block that may repeat
  with `_as_blocks`; `_to_list` is for values (2026-12-08, `planet_routes.py` found nothing until
  it switched).
- **`if` values are `IfBlock`s** whose `.chain` keeps their own `else_if`/`else` — duplicate-key
  promotion loses that pairing once a block has several `if`s. **A pass that rebuilds a parsed tree must rebuild an `IfBlock` as one, `.chain` included**: a plain `{…}` copy drops the `else` silently (`zones.inline_param_triggers`: City slot 2's "upgraded capital" vanished, 2026-11-29).
- **A trigger keeps a scope block opaque** (`triggers.py` `normalize_trigger`, `owner = { … }`
  aside): `solar_system = { … }` becomes `{"leaf": "solar_system", "value": "scope"}`, its content
  gone. One part may hold several such blocks that ask different things (the waystation Research
  Observatory's: a pre-FTL planet, or a trade pact with it); a consumer answers them per part and
  modifier (the dashboard's `#lib/waylines.ts` `SOLAR_SYSTEM`). To keep one readable, pass a
  `structured` hook: `traditions.owner_scope` follows `owner`, `situations.progress_blocks` also
  turns a colony scope holding only building checks into `owns_building` (2026-11-27). An AI's
  weighing (`ai_weight`, `ai_acceptance`) goes through `triggers.ai_trigger`, which opens the
  `federation`/`from`/`ruler` scopes into dotted leaves (2026-11-29).
- **Run a new extraction path with the user's mods too**, not only on vanilla: the dashboard
  extracts every campaign with its save's mods, and a mod's file can hold what vanilla never does —
  `subtract = value:<script value>` (Workshop 3822416286) crashed every modded run on 2026-11-29
  while the vanilla run and the tests passed. Their paths: `enabled_mods` in the user dir's
  `dlc_load.json` → each descriptor's `path`, then one `--mod` each into a `$TMPDIR` output.

## ⚠ After a game update: diff the data, not only the run

The extraction can run cleanly on a new game version and still lose data — 4.5.3 (beta 7793)
rewrote ethic attraction (`add` for `factor`), moved Fallen Empire automation into an inline
script, and nothing failed. Extract to a temp file and compare it table by table with the
committed `sql/stellaris.sql` (load both into SQLite; per table, rows only in one); a table that
shrinks, or a column that turns NULL, is a format change to read, not a game change.
**Read the beta's diff first**: `../docs/stellaris-<version>-open-beta-impact.md` records what the
beta's extraction changed and which of it is the game, not the code. 4.6.1's bio
`technology_unlock` rows, already judged there a game change, were taken for an extractor bug and
"fixed" with a patch that changed nothing (2026-12-01).
**To tell the game from the code, run the same code on both versions**: `../stellaris-upstream/snapshot.py
export <previous game tag> $TMPDIR/old` gives the old game as an install; extract it and the new
one, then compare. Against the committed dump, every code change since that dump shows up too
(2026-12-04, 4.6.2 beta: this way `authority_requirement`'s 9 lost rows were plainly a reader gap).
**Load both dumps into fresh databases** — never compare against `sqlite/stellaris.sqlite`: a run
drops and recreates only the tables `schema.py` names, so the local file keeps tables since removed
(2026-11-01: a `tech_tier` no dump has had, which read as a new table). **The SQL string an
`INSERT` is written with goes into the dump as is**: a triple-quoted multi-line statement makes
every row of that table multi-line in `sql/stellaris.sql` — keep a new statement on one line
unless its table already uses the multi-line form.

**Read a `common/` folder whole (`_merge_dir`), never one named file.** The relics step read only
`common/relics/relics.txt`, and `grand_archive_relics.txt` beside it held 21 relics (the Entangled
Relay) that no table had until 0.2.3 (2026-12-10). A DLC adds its own file to a folder.

**Inline scripts nest, and have a short form.** 4.6 moved each ethic faction's demands into
`pop_faction_types/demands/<faction>`, which itself calls `demands/global`, `outraged` and `pleased`;
`inline_script = <path>` (no block) calls one too, and a file's top-level `inline_script` can define
whole entries (the secret-society factions). A reader expanding one level, block form only, lost 125
demands and 21 faction types without a warning (2026-12-01, `_inline_refs`/`_demands` in
`politics.py`). Count a table's rows against the script files after such a change.

**A new table needs its `DROP TABLE IF EXISTS` in `schema.py`'s list** (children before parents): the
first run passes, the next stops on "table … already exists" (2026-11-05, `situation_stage_modifier`).
**`policy_option` is keyed by the option name alone**: `research_policy_no_focus` (General Studies) is
an option of all three research policies, and only the physics one is kept, its modifier with it —
the one shared name in 4.5.3; the dashboard reads it with the policy's area (`policyModifiers()`).

Two ways values went missing unnoticed (both fixed 2026-10-31): a value written as an `@variable`
from `common/scripted_variables` is dropped unless the step passes `scripted_vars` (static
modifiers lost 174, among them every leader class's governor effect); and a table keyed so that
two rows collide with `INSERT OR IGNORE` keeps the first silently (leader traits' triggered
variants of one modifier).

## Conventions

**Civics and origins have a second extractor** — `../stellaris-mod-FirstContact-MeaningfulLabels/tools/gen_empire_intel.py`,
standalone by design. Changing which civic/origin files are read or how an origin is recognised here
means changing it there too, and vice versa (see the workspace file).

Keep pure helpers (parser, localisation cleanup, value helpers, SQL escaping) free of I/O — they
are what `scripts/test` covers, and the coverage only holds while that boundary does.

**`prescripted_name` is how the dashboard names what a save stores by loc key** (`misc.py`
`prescripted_names()`): `PRESCRIPTED_*` / `EMPIRE_DESIGN_*`, quoted `common/random_names` entries, the
`common/species_names` keys (name, plural, home planet and system: `SPEC_Backatta_system` is
"Ba Grax", an empire's "Authority of Ba Grax"; since 2026-11-24),
and name-list names `<list>_(SHIP|FLEET|ARMY|PLANET)_<tail>` whose text differs from the tail —
the dashboard strips the prefix for the rest. Planets since 0.1.17 ("St. Pomeroy" is not derivable
from `StPomeroy`; 1556 rows on 4.5.4). **An all-caps tail is a text key** for planets only
(`ADD_PLANET_DEVASTATION_EFFECT`); ship names can be all caps (`CUTHOLOID_SHIP_COMMON_1`, 240 real
name-list entries), so the filter must not reach them (2026-11-14). Keys a script renames by: plain
`set_name = <key>` (`set_name_keys()`), and since 2026-11-20 a scripted effect's `set_name = $P$`
with each call's `P = …` value, `$X$` in it matching any word (`set_name_params()` /
`param_name_keys()`; the Ancient Highway's `ahw_portal_<reach>_<n>`). The block form
(`set_name = { key = … variable_string = … }`) stays out: its text is filled in at run time.
**A row's text can itself be a template**: `AofB` = "$1$ of $2$" (taken since 2026-11-20), the
species adjectives "Human $1$". The dashboard fills each `$k$` from the save's name variables
(`displayName()`); before it did, a contract issuer read "$1$ of $2$" — a reader of this table must do
the same. **A scope command stays as a placeholder** (2026-11-21): `[fotd_country.GetSpeciesName]
Commune` is stored as "$fotd_country.GetSpeciesName$ Commune" — the save names the value under that
same key ("Fellnoll Commune"); `_clean_loc` alone dropped it, leaving "Commune".

**Unresolved loc leaves a gap, not an error** (2026-12-07): a `[scope.GetName…]` command the
cleaner cannot resolve is stripped, so "Job Efficiency for $WORKERS_NO_ICON$" read "Job Efficiency
for" in ~400 rows until pop categories (`pop_cat_*`) were resolved like jobs. Find what is left with
`SELECT modifier_key, label FROM modifier_label WHERE label LIKE '% for' OR label LIKE '%  %'`.
Still open: `ship_cultural_envoy_consumer_goods_upkeep_mult` ("Consumer Goods Upkeep for"), whose
ship name is a per-ethic scripted loc (`[GetCulturalEnvoyNamePlural]`; default
`cultural_envoy_default_plural`, "Cultural Envoys"), which `scripted_loc_jobs` takes for jobs only.
