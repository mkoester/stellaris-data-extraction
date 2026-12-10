"""The SQLite schema (single executescript string)."""


# ---------------------------------------------------------------------------
# Schema & Writer
# ---------------------------------------------------------------------------

SCHEMA = """\
-- Every table is dropped before it is (re)created, so a regen always rebuilds a clean
-- schema in-place — no stale rows, and column changes take effect without deleting the
-- .sqlite file first. DROPs list children before parents.
DROP TABLE IF EXISTS meta;
DROP TABLE IF EXISTS dlc;
DROP TABLE IF EXISTS species_class_attribute;
DROP TABLE IF EXISTS portrait_set;
DROP TABLE IF EXISTS species_class;

-- Key/value metadata about the extracted game (e.g. game_version, game_version_raw).
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE dlc (
    name             TEXT PRIMARY KEY,   -- matches host_has_dlc values, e.g. "Toxoids Species Pack"
    dlc_key          TEXT,               -- dlc_info.txt block key, e.g. "dlc029" (follows release order)
    steam_id         TEXT,
    affects_gameplay INTEGER DEFAULT 0,  -- 0/1
    category         TEXT,               -- dlc/*/*.dlc: expansion | story_pack | species_pack | content_pack
    release_date     TEXT,               -- ISO date from the Steam store (dlc_dates.py), NULL if unlisted
    host_checks      INTEGER NOT NULL DEFAULT 0  -- `host_has_dlc = "<name>"` in common/ + events/: 0 for a
                                         -- gameplay DLC means merged into the base game (Utopia in 4.5.2)
);

CREATE TABLE species_class (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    key                  TEXT UNIQUE NOT NULL,   -- e.g. "MAM"
    label                TEXT,                   -- display name from localisation, e.g. "Mammalian"
    archetype            TEXT,                   -- e.g. "BIOLOGICAL"
    base_trait           TEXT,                   -- the class's auto-included base trait, e.g. trait_organic / trait_infernal (Thermophile / INF)
    playable             INTEGER DEFAULT 1,      -- 0 when `playable = { always = no }` (NPC-only: Swarm, AI, Paragon, all PRE_*)
    graphical_culture    TEXT,                   -- e.g. "mammalian_01"
    move_pop_sound_effect TEXT,
    portrait_modding      INTEGER DEFAULT 1,     -- boolean (0/1), default yes per game docs
    possible_block       TEXT,                   -- raw text of the possible condition
    source_file          TEXT
);

CREATE TABLE portrait_set (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    set_key           TEXT NOT NULL,             -- e.g. "mammalians"
    species_class_key TEXT,                      -- e.g. "MAM" (from species_class = MAM)
    portrait_id       TEXT NOT NULL,             -- e.g. "mam1", "rep3"
    required_dlc      TEXT,                      -- NULL = base game; FK to dlc.name
    selectable        INTEGER NOT NULL DEFAULT 1,-- 0 when the block's `playable = { always = no }` (randomizable/NPC-only)
    source_file       TEXT,
    UNIQUE(set_key, portrait_id),
    FOREIGN KEY(species_class_key) REFERENCES species_class(key),
    FOREIGN KEY(required_dlc)      REFERENCES dlc(name)
);

CREATE TABLE species_class_attribute (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    species_class_key TEXT NOT NULL,
    attribute_key     TEXT NOT NULL,
    attribute_value   TEXT NOT NULL,
    FOREIGN KEY(species_class_key) REFERENCES species_class(key)
);

-- Drop the trait family up-front (children before parent): these older tables use
-- CREATE IF NOT EXISTS, so without an explicit DROP they accumulate stale rows across
-- runs (renamed/removed modifier keys would otherwise linger).
DROP TABLE IF EXISTS trait_requirement;
DROP TABLE IF EXISTS trait_scaling_modifier;
DROP TABLE IF EXISTS trait_portrait_override;
DROP TABLE IF EXISTS trait_modifier;
DROP TABLE IF EXISTS trait_tag;
DROP TABLE IF EXISTS trait_opposite;
DROP TABLE IF EXISTS trait_species_class;
DROP TABLE IF EXISTS trait_archetype;
DROP TABLE IF EXISTS trait;
CREATE TABLE trait (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    key          TEXT UNIQUE NOT NULL,
    cost         INTEGER,               -- base point cost; NULL if not specified
    category     TEXT,                  -- normal, cyborg, robotic, psionic, advanced_genetic, …
    initial      INTEGER DEFAULT 1,     -- 0=no, 1=yes; whether selectable at species creation
    randomized   INTEGER DEFAULT 1,     -- 0=no, 1=yes
    hidden       INTEGER DEFAULT 0,     -- 0=no, 1=yes
    required_dlc TEXT,                  -- NULL = base game; FK to dlc.name
    description  TEXT,                  -- cleaned flavour text from trait_<key>_desc loc
    effect       TEXT,                  -- non-numeric behavioural lines from custom_tooltip (e.g. Rooted's "Pops will not Automatically Resettle"); numeric lines dropped (those are modifier chips)
    source_file  TEXT,
    name         TEXT,                  -- localised, e.g. "Adaptive Frames" (trait_auto_mod_robotic)
    auto_mod     INTEGER NOT NULL DEFAULT 0, -- 1 = `auto_mod = yes`: turns into the trait of its category the pop's job prefers (job_auto_trait)
    FOREIGN KEY (required_dlc) REFERENCES dlc(name)
);

CREATE TABLE trait_archetype (
    trait_key TEXT NOT NULL,
    archetype TEXT NOT NULL,          -- BIOLOGICAL, LITHOID, ROBOT, MACHINE
    PRIMARY KEY (trait_key, archetype),
    FOREIGN KEY (trait_key) REFERENCES trait(key)
);

CREATE TABLE trait_species_class (
    trait_key         TEXT NOT NULL,
    species_class_key TEXT NOT NULL,  -- e.g. LITHOID, PSIONIC, PLANT
    PRIMARY KEY (trait_key, species_class_key),
    FOREIGN KEY (trait_key) REFERENCES trait(key)
);

CREATE TABLE trait_opposite (
    trait_key    TEXT NOT NULL,
    opposite_key TEXT NOT NULL,       -- mutually exclusive trait
    PRIMARY KEY (trait_key, opposite_key),
    FOREIGN KEY (trait_key) REFERENCES trait(key)
);

-- Specific portraits that may pick this trait even though their species class normally
-- wouldn't grant it (the trait's `portrait_override` list). This is how individual portraits
-- get cross-phenotype "bonus" traits — e.g. plantoid pla17 / lithoid lith_human get the
-- Humanoid traits, aquatic aqu7 gets Budding, humanoid_hp_16 gets the psionic traits.
CREATE TABLE trait_portrait_override (
    trait_key   TEXT NOT NULL,
    portrait_id TEXT NOT NULL,
    PRIMARY KEY (trait_key, portrait_id),
    FOREIGN KEY (trait_key) REFERENCES trait(key)
);

-- Empire-creation gates on a species trait: its allowed_/forbidden_ origins, civics and
-- ethics plus allowed_planet_classes (homeworld). Same shape as civic_requirement:
-- allowed_* → 'require_any' (group 1), forbidden_* → 'forbid'. E.g. Sedentary is
-- forbidden for the nomad origins; Aquatic needs an Ocean homeworld.
CREATE TABLE trait_requirement (
    trait_key TEXT NOT NULL,
    kind      TEXT NOT NULL,          -- 'origin' | 'civic' | 'ethic' | 'planet_class'
    operator  TEXT NOT NULL,          -- 'require_any' | 'forbid'
    value     TEXT NOT NULL,
    group_id  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (trait_key, kind, operator, value),
    FOREIGN KEY (trait_key) REFERENCES trait(key)
);

CREATE TABLE trait_tag (
    trait_key TEXT NOT NULL,
    tag       TEXT NOT NULL,          -- e.g. organic, positive, pop_output, research
    PRIMARY KEY (trait_key, tag),
    FOREIGN KEY (trait_key) REFERENCES trait(key)
);

CREATE TABLE trait_modifier (
    trait_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (trait_key, modifier_key),
    FOREIGN KEY (trait_key) REFERENCES trait(key)
);

-- Scaling effects (Familial, Noxious, Genetic Memory, Invasive Species): a modifier scaled
-- by a script `value:` — per 100 pops of a kind, per year of colony age, or per negative
-- trait. e.g. "+0.1% Happiness per 100 Familial pops (max +20%)", "+5% Pop Growth Speed per
-- negative trait" (cap NULL = uncapped).
CREATE TABLE trait_scaling_modifier (
    trait_key    TEXT NOT NULL,
    modifier_key TEXT NOT NULL,        -- e.g. "pop_happiness"
    rate         REAL NOT NULL,        -- value per one display unit (per 100 pops / per year / per trait)
    cap          REAL,                 -- value at the scaling value's max; NULL when uncapped
    unit         TEXT NOT NULL,        -- the "per X" unit, e.g. "100 Familial pops", "negative trait"
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (trait_key, modifier_key),
    FOREIGN KEY (trait_key) REFERENCES trait(key)
);

DROP TABLE IF EXISTS modifier_label;
CREATE TABLE modifier_label (
    modifier_key     TEXT PRIMARY KEY,
    label            TEXT NOT NULL,
    positive_is_good INTEGER NOT NULL DEFAULT 1, -- 0 when a higher value is worse for the empire
    percent          INTEGER                     -- shown as a %: common/scripted_modifiers' `percentage`
                                                 -- (1 yes, 0 no); NULL for the engine's own modifiers
);

DROP TABLE IF EXISTS species_archetype;
CREATE TABLE species_archetype (
    key                     TEXT PRIMARY KEY,
    trait_points            INTEGER,   -- base point budget for species creation
    max_traits              INTEGER,   -- pick limit (cost=0 traits don't count)
    robotic                 INTEGER DEFAULT 0,
    inherit_trait_points_from TEXT,    -- resolved before insert; kept for reference
    base_trait              TEXT,      -- canonical always-assigned trait (cost 0, free pick slot)
    source_file             TEXT,
    FOREIGN KEY (inherit_trait_points_from) REFERENCES species_archetype(key)
);

DROP TABLE IF EXISTS trait_category;
DROP TABLE IF EXISTS named_color;
CREATE TABLE named_color (
    key         TEXT PRIMARY KEY,  -- e.g. "trait_bg_psionic"
    r           INTEGER NOT NULL,
    g           INTEGER NOT NULL,
    b           INTEGER NOT NULL,
    a           INTEGER NOT NULL DEFAULT 255,
    source_file TEXT
);

CREATE TABLE trait_category (
    key           TEXT PRIMARY KEY,  -- matches trait.category, e.g. "psionic"
    label         TEXT NOT NULL,     -- display name, e.g. "Psionic Traits"
    color_key     TEXT,              -- FK to named_color.key, e.g. "trait_bg_psionic"
    display_order INTEGER NOT NULL DEFAULT 99,
    FOREIGN KEY (color_key) REFERENCES named_color(key)
);

DROP TABLE IF EXISTS ethic_policy_restriction;
DROP TABLE IF EXISTS ethic_tag;
DROP TABLE IF EXISTS ethic_attraction;
DROP TABLE IF EXISTS ethic_modifier;
DROP TABLE IF EXISTS ethic;
CREATE TABLE ethic (
    key             TEXT PRIMARY KEY,   -- e.g. "ethic_authoritarian"
    label           TEXT,               -- from localisation, e.g. "Authoritarian"
    cost            INTEGER NOT NULL DEFAULT 1,  -- 1 = regular, 2 = fanatic, 3 = absolute (4.6)
    category        TEXT,               -- "col" for normal empire ethics
    fanatic_variant TEXT,               -- key of the fanatic variant (on regular and absolute)
    regular_variant TEXT,               -- key of the regular variant (on fanatic and absolute)
    absolute_variant TEXT,              -- key of the absolute variant (on regular and fanatic, 4.6+)
    gestalt         INTEGER DEFAULT 0,  -- 1 for ethic_gestalt_consciousness
    category_value  INTEGER,            -- place on the axis; 4.6: absolute 0, fanatic 1, regular 2 |
                                        -- regular 4, fanatic 5, absolute 6 (4.5: 0, 1 | 3, 4)
    category_opposite INTEGER NOT NULL DEFAULT 0, -- 1 on the axis' second pole (egalitarian, xenophile, …)
    sort_order      INTEGER NOT NULL DEFAULT 0  -- order in the files: the index of a save's per-ethic arrays
);

CREATE TABLE ethic_attraction (
    ethic_key    TEXT NOT NULL,
    sort_order   INTEGER NOT NULL,         -- file order within the ethic
    kind         TEXT NOT NULL,            -- 'tag': a reason the tooltip names (pop_attraction_tag);
                                           -- 'country': an empire-wide factor (country_attraction)
    description  TEXT,                     -- localised desc, e.g. "Owns Robots"
    op           TEXT,                     -- 'country': 'factor' (× it, 4.5.2) or 'add' (+ it, 4.5.3),
                                           -- applied in sort_order onto a base of 1
    factor       REAL,                     -- 'country': the number, when one
    factor_text  TEXT,                     -- 'country': the script value otherwise
    per_json     TEXT,                     -- 'country': what it counts (a trigger leaf: the ruler and
                                           -- councilors with the ethic); the number is factor + per_value each
    per_value    REAL,
    trigger_json TEXT,                     -- the condition, normalised; NULL = always
    PRIMARY KEY (ethic_key, sort_order)
);

CREATE TABLE ethic_modifier (
    ethic_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (ethic_key, modifier_key),
    FOREIGN KEY (ethic_key) REFERENCES ethic(key)
);

DROP TABLE IF EXISTS ethic_tag_label;
CREATE TABLE ethic_tag_label (
    tag   TEXT PRIMARY KEY,
    label TEXT NOT NULL
);

CREATE TABLE ethic_tag (
    ethic_key  TEXT NOT NULL,
    tag        TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (ethic_key, tag),
    FOREIGN KEY (ethic_key) REFERENCES ethic(key)
);

CREATE TABLE ethic_policy_restriction (
    policy_key   TEXT NOT NULL,   -- e.g. "interference"
    option_key   TEXT NOT NULL,   -- e.g. "interference_aggressive"
    option_label TEXT,            -- localised label, e.g. "Aggressive Interference"
    ethic_key    TEXT NOT NULL,   -- e.g. "ethic_xenophile"
    PRIMARY KEY (policy_key, option_key, ethic_key),
    FOREIGN KEY (ethic_key) REFERENCES ethic(key)
);

-- Civics: the government civics an empire picks at creation (and can later swap).
-- `civic_type` is derived from the source file (normal / gestalt / corporate /
-- special). `selectable` is 0 for civics gated to non-player country types (fallen
-- empires, etc.). `description` is the cleaned effects tooltip; the numeric effects
-- live in civic_modifier and the eligibility rules in civic_requirement.
DROP TABLE IF EXISTS description_ref;
DROP TABLE IF EXISTS granted_trait;
DROP TABLE IF EXISTS civic_requirement;
DROP TABLE IF EXISTS civic_modifier;
DROP TABLE IF EXISTS council_position_modifier;
DROP TABLE IF EXISTS council_position;
DROP TABLE IF EXISTS civic;
CREATE TABLE civic (
    key          TEXT PRIMARY KEY,    -- e.g. "civic_technocracy"
    name         TEXT,                -- localised name
    description  TEXT,                -- cleaned effects tooltip
    civic_type   TEXT NOT NULL,       -- 'normal' | 'gestalt' | 'corporate' | 'special'
    required_dlc TEXT,                -- from playable host_has_dlc; NULL = base game
    selectable   INTEGER NOT NULL DEFAULT 1,  -- 0 = not player-pickable (fallen empire, …)
    locked       INTEGER NOT NULL DEFAULT 0,  -- 1 = `modification = no`: can't be added/removed after game start
    ascension_lock   TEXT,            -- locked to this single ascension path (blocks all others); NULL = unrestricted
    ascension_blocks TEXT,            -- comma-separated ascension paths blocked; all four = no ascension path at all (Natural Design); NULL = none
    icon         TEXT,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (required_dlc) REFERENCES dlc(name)
);

-- What an effect text names (a civic's, origin's, council seat's, edict's, agenda's or
-- building's), with the game's tooltip for it: each concept tag (`['concept_robot_assembly_plant',
-- …]`, `['trait:…']`) and job (£job_x£ icon, [x.GetName]) whose name the cleaned text contains (a
-- council seat: `effect` and `description`). The tooltip is the concept's `_desc`, or the
-- object's its `tooltip_override` names (common/game_concepts), or the job's effect text.
CREATE TABLE description_ref (
    source     TEXT NOT NULL,     -- 'civic' | 'origin' | 'council_position' | 'edict' | 'agenda' | 'building'
    source_key TEXT NOT NULL,     -- e.g. "origin_mechanists"
    label      TEXT NOT NULL,     -- the name as the description shows it, e.g. "Robot Assembly Plant"
    ref        TEXT NOT NULL,     -- what it names: a concept key, "trait:trait_x", "job:roboticist"
    object     TEXT,              -- the game object behind it: "job:<job>", "jobs:<job>,<job>" (a
                                  -- group, "Industrial Jobs"), "building:<key>", "technology:<key>",
                                  -- "trait:<key>"; NULL for a concept that is none of these
    tooltip    TEXT,              -- cleaned, one rule per line
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (source, source_key, label)
);

-- Council seats (common/governments/councilors): the base ones, the ruler's per authority, and
-- the extra seat a civic opens (`civic = …`). Modifiers scale with the leader's level (value =
-- per level).
CREATE TABLE council_position (
    key            TEXT PRIMARY KEY,  -- e.g. "councilor_agrarian_idyll"
    civic_key      TEXT,              -- the civic opening it; NULL for other seats
    possible_json  TEXT,              -- normalised `possible`; ruler seats: always = no (the authority grants them)
    name           TEXT,              -- e.g. "Elder Farmer"
    description    TEXT,
    leader_classes TEXT,              -- comma list: commander,official,scientist
    effect         TEXT,              -- custom tooltip (shown instead of / beside the modifiers)
    sort_order     INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (civic_key) REFERENCES civic(key)
);
CREATE TABLE council_position_modifier (
    position_key   TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,     -- per leader level
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (position_key, modifier_key),
    FOREIGN KEY (position_key) REFERENCES council_position(key)
);

CREATE TABLE civic_modifier (
    civic_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (civic_key, modifier_key),
    FOREIGN KEY (civic_key) REFERENCES civic(key)
);

-- Eligibility rules parsed from a civic's potential/possible blocks. `kind` is what
-- is being constrained (authority / ethic / civic / origin); `operator` is 'require'
-- (must have), 'forbid' (must not have), or 'require_any' (must have one of an OR set,
-- grouped by `group_id`); `value` is the constrained key.
CREATE TABLE civic_requirement (
    civic_key  TEXT NOT NULL,
    kind       TEXT NOT NULL,        -- 'authority' | 'ethic' | 'civic' | 'origin' | 'ship_type' | 'gameplay'
                                     -- | 'species_class' | 'archetype' | 'planet_class' (homeworld) | 'trait'
    operator   TEXT NOT NULL,        -- 'require' | 'forbid' | 'require_any'
    value      TEXT NOT NULL,        -- e.g. 'auth_corporate', 'ethic_materialist'
    group_id   INTEGER NOT NULL DEFAULT 0,  -- ties 'require_any' values from one OR set together
    PRIMARY KEY (civic_key, kind, operator, value),
    FOREIGN KEY (civic_key) REFERENCES civic(key)
);

-- Species traits a civic or origin gives the founder species (its top-level
-- `traits = { trait = … }`), e.g. Tankbound → trait_tankbound, Necrophage →
-- trait_necrophage. Keyed by civic OR origin key, hence no foreign key. The planner
-- applies the granted trait's opposites (Tankbound rules out Weak / Hollow Bones /
-- Photoadaptive).
CREATE TABLE granted_trait (
    owner_key TEXT NOT NULL,          -- civic or origin key
    trait_key TEXT NOT NULL,
    PRIMARY KEY (owner_key, trait_key)
);

-- Authorities (the empire's government type: Democratic, Imperial, Hive Mind, …).
-- One per empire, picked at creation. `country_modifier` numeric effects live in
-- authority_modifier; the ethics/archetype eligibility rules in authority_requirement.
-- `selectable` is 0 for authorities gated to a specific non-player country_type
-- (e.g. auth_ancient_machine_intelligence → ai_empire). `required_dlc` from a
-- playable `has_*` flag (corporate → MegaCorp).
DROP TABLE IF EXISTS authority_requirement;
DROP TABLE IF EXISTS authority_modifier;
DROP TABLE IF EXISTS authority;
CREATE TABLE authority (
    key          TEXT PRIMARY KEY,    -- e.g. "auth_imperial"
    name         TEXT,                -- localised name
    description  TEXT,                -- cleaned description tooltip
    required_dlc TEXT,                -- e.g. "MegaCorp"; NULL = base game
    selectable   INTEGER NOT NULL DEFAULT 1,  -- 0 = not player-pickable
    icon         TEXT,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    election_type TEXT NOT NULL DEFAULT 'none',  -- democratic / oligarchic / none (the trigger has_election_type)
    FOREIGN KEY (required_dlc) REFERENCES dlc(name)
);

CREATE TABLE authority_modifier (
    authority_key  TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (authority_key, modifier_key),
    FOREIGN KEY (authority_key) REFERENCES authority(key)
);

-- Eligibility rules parsed from an authority's `possible` block: kind 'ethic' (e.g.
-- forbids Gestalt) or 'archetype' (Machine Intelligence needs MACHINE, Hive Mind
-- forbids it) × operator require/forbid/require_any.
CREATE TABLE authority_requirement (
    authority_key TEXT NOT NULL,
    kind          TEXT NOT NULL,      -- 'ethic' | 'archetype'
    operator      TEXT NOT NULL,      -- 'require' | 'forbid' | 'require_any'
    value         TEXT NOT NULL,      -- e.g. 'ethic_gestalt_consciousness', 'MACHINE'
    group_id      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (authority_key, kind, operator, value),
    FOREIGN KEY (authority_key) REFERENCES authority(key)
);

-- Origins: the empire's starting scenario (one per empire). Like civics, the numeric
-- effects (where present — most origins are narrative/event-driven) live in
-- origin_modifier and the eligibility rules in origin_requirement. `selectable` is 0
-- for the non-playable file and for swap-variant forms (gated on already having an
-- origin) — the planner only loads selectable = 1.
DROP TABLE IF EXISTS origin_requirement;
DROP TABLE IF EXISTS origin_modifier;
DROP TABLE IF EXISTS origin;
CREATE TABLE origin (
    key            TEXT PRIMARY KEY,  -- e.g. "origin_shattered_ring"
    name           TEXT,              -- localised name
    description    TEXT,              -- cleaned effects tooltip
    required_dlc   TEXT,              -- from playable host_has_dlc; NULL = base game
    selectable     INTEGER NOT NULL DEFAULT 1,
    ascension_lock   TEXT,            -- locked to this single ascension path (blocks all others); NULL = unrestricted
    ascension_blocks TEXT,            -- comma-separated ascension paths blocked (when it still allows others); NULL = none
    starting_colony  TEXT,            -- forced starting world class (e.g. pc_gaia, pc_shattered_ring_habitable); NULL = normal
    forces_home_system INTEGER NOT NULL DEFAULT 0,  -- 1 = origin forces a fixed home system (a non custom-empire initializer)
    icon             TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (required_dlc) REFERENCES dlc(name)
);

CREATE TABLE origin_modifier (
    origin_key     TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (origin_key, modifier_key),
    FOREIGN KEY (origin_key) REFERENCES origin(key)
);

-- Eligibility rules parsed from an origin's potential/possible blocks (same shape as
-- civic_requirement): kind authority/ethic/civic/origin/archetype/… × operator
-- require/forbid/require_any. For origins these are mostly civic conflicts.
CREATE TABLE origin_requirement (
    origin_key TEXT NOT NULL,
    kind       TEXT NOT NULL,
    operator   TEXT NOT NULL,
    value      TEXT NOT NULL,
    group_id   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (origin_key, kind, operator, value),
    FOREIGN KEY (origin_key) REFERENCES origin(key)
);

-- Planet classes (the worlds): the colonizable climates and special habitable types,
-- plus the standard uninhabitable system bodies. `climate` groups habitability
-- (wet/dry/cold; NULL for special/uninhabitable); `is_standard` = a default startable
-- climate (initial = yes). Habitability itself is species-preference-based, not a
-- per-class number, so it's not stored.
DROP TABLE IF EXISTS planet_class_source;
DROP TABLE IF EXISTS terraform_link;
DROP TABLE IF EXISTS planet_class_modifier;
DROP TABLE IF EXISTS planet_class;
CREATE TABLE planet_class (
    key         TEXT PRIMARY KEY,   -- e.g. "pc_continental", "pc_gaia", "pc_barren"
    name        TEXT,               -- localised, e.g. "Continental World"
    climate     TEXT,               -- 'wet' | 'dry' | 'cold' | NULL
    colonizable INTEGER NOT NULL DEFAULT 0,
    is_standard INTEGER NOT NULL DEFAULT 0,  -- initial = yes (default startable climate)
    ideal       INTEGER NOT NULL DEFAULT 0,  -- ideal = yes: full habitability (Gaia); empire dashboard
    artificial  INTEGER NOT NULL DEFAULT 0,  -- is_artificial_planet = yes (trigger `is_artificial`): arkship, habitats, rings
    description TEXT,               -- `<key>_desc`, cleaned
    sort_order  INTEGER NOT NULL DEFAULT 0
);
-- A planet class's own `modifier` block: what a colony on it gets (Gaia: +10% job output).
CREATE TABLE planet_class_modifier (
    planet_class   TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (planet_class, modifier_key),
    FOREIGN KEY (planet_class) REFERENCES planet_class(key)
);
-- common/terraform: which class a planet can be terraformed into, and what it needs. `condition`
-- is what the game shows as missing (a technology); `potential` hides the link unless met (an
-- ascension perk: World Shaper for Gaia, Hive/Machine Worlds), normalised triggers both.
CREATE TABLE terraform_link (
    from_class     TEXT NOT NULL,
    to_class       TEXT NOT NULL,
    condition_json TEXT,
    potential_json TEXT,
    duration       INTEGER,           -- days
    energy_cost    REAL,              -- base, before the terraforming cost modifiers
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (from_class, to_class)
);
-- The decisions and megastructures whose effects create a planet of a class or turn one into it
-- (`create_planet`/`spawn_planet = { class = … }`, `change_pc`, also through a scripted effect: a Habitat Central
-- Complex makes a habitat by `spawn_habitat_effect`). Origins starting on one: origin.starting_colony.
CREATE TABLE planet_class_source (
    planet_class TEXT NOT NULL,
    kind         TEXT NOT NULL,       -- 'decision' | 'megastructure'
    source_key   TEXT NOT NULL,
    name         TEXT,                -- localised
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (planet_class, kind, source_key)
);

-- Pop jobs (reference / wiki): every job, its category (worker/specialist/ruler/drone
-- …), flavour description, and its base produced/upkeep resources in job_resource.
DROP TABLE IF EXISTS job_auto_trait;
DROP TABLE IF EXISTS job_modifier;
DROP TABLE IF EXISTS job_resource;
DROP TABLE IF EXISTS job;
CREATE TABLE job (
    key         TEXT PRIMARY KEY,   -- e.g. "miner", "metallurgist"
    name        TEXT,               -- localised, e.g. "Miner"
    category    TEXT,               -- worker | specialist | ruler | complex_drone | …
    description TEXT,               -- cleaned flavour tooltip
    budget_source TEXT,             -- resources.category: the country budget's source key
                                    -- (technician_drone → planet_technician); empire dashboard
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE job_resource (
    job_key  TEXT NOT NULL,
    kind     TEXT NOT NULL,         -- 'produces' | 'upkeep'
    resource TEXT NOT NULL,         -- e.g. "minerals", "alloys"
    amount   REAL NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (job_key, kind, resource),
    FOREIGN KEY (job_key) REFERENCES job(key)
);
-- A job's non-resource effects (planet/country modifiers): Amenities, Crime, Stability,
-- Planetary defense armies, Ethics attraction, Naval cap, … from planet_modifier /
-- country_modifier / triggered_planet_modifier blocks. Label + good/bad via modifier_label.
CREATE TABLE job_modifier (
    job_key    TEXT NOT NULL,
    modifier   TEXT NOT NULL,        -- modifier key, e.g. "planet_crime_add"
    value      REAL NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (job_key, modifier),
    FOREIGN KEY (job_key) REFERENCES job(key)
);
-- A job's `auto_trait_prio` (mostly from inline_scripts/jobs/automodding_priority_*): the traits,
-- in order, an auto-modding trait (trait.auto_mod) turns into on a pop working the job — the
-- first one of the auto-mod trait's own category (common/traits/000_documentation_autmodding_…).
CREATE TABLE job_auto_trait (
    job_key    TEXT NOT NULL,
    trait_key  TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (job_key, trait_key),
    FOREIGN KEY (job_key) REFERENCES job(key)
);

-- Colony designations (common/colony_types): name, description and the unconditional
-- planet modifiers each grants (inline colony_type_planet_modifier* scripts filled in;
-- triggered extras left out). Empire dashboard: the designation tooltip.
DROP TABLE IF EXISTS colony_type_modifier;
DROP TABLE IF EXISTS colony_type;
CREATE TABLE colony_type (
    key         TEXT PRIMARY KEY,   -- e.g. "col_mining"
    name        TEXT,               -- localised, e.g. "Mining World"
    description TEXT,
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE colony_type_modifier (
    colony_type_key TEXT NOT NULL,
    modifier        TEXT NOT NULL,  -- e.g. "miner_jobs_bonus_workforce_mult"
    value           REAL NOT NULL,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (colony_type_key, modifier),
    FOREIGN KEY (colony_type_key) REFERENCES colony_type(key)
);

-- Buildings (reference / wiki): every building, its category, description, build/upkeep
-- resources (building_resource), the jobs it provides (building_job), its other
-- modifiers (building_modifier) and the civics/origins it needs (building_unlock).
DROP TABLE IF EXISTS building_unlock;
DROP TABLE IF EXISTS building_conditional_modifier;
DROP TABLE IF EXISTS building_modifier;
DROP TABLE IF EXISTS building_job;
DROP TABLE IF EXISTS building_resource;
DROP TABLE IF EXISTS building;
CREATE TABLE building (
    key         TEXT PRIMARY KEY,   -- e.g. "building_foundry_1"
    name        TEXT,               -- localised, e.g. "Alloy Foundries"
    category    TEXT,               -- manufacturing | research | resource | amenity | …
    description TEXT,
    owner_type  TEXT,               -- 'corporate' (branch office) | 'subject_holding' | NULL
    -- an owned building's (owner_type set) build requirements, normalised trigger trees / JSON:
    owner_trigger_json TEXT,        -- what the owner needs (`branch_office_owner = {…}`)
    host_trigger_json  TEXT,        -- what the host colony needs (the rest of `potential`)
    allow_json         TEXT,        -- `allow` (pop_amount >= 2500, an upgraded capital)
    prerequisites_json TEXT,        -- the techs it needs, sorted
    potential_json     TEXT,        -- a building without owner_type: its `potential` as a condition
                                    -- on the empire (`owner = {…}` followed in place); NULL: none
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE building_resource (
    building_key TEXT NOT NULL,
    kind         TEXT NOT NULL,     -- 'cost' | 'upkeep' | 'produces'
    resource     TEXT NOT NULL,
    amount       REAL NOT NULL,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (building_key, kind, resource),
    FOREIGN KEY (building_key) REFERENCES building(key)
);
CREATE TABLE building_job (
    building_key TEXT NOT NULL,
    job          TEXT NOT NULL,     -- display name from job_<x>_add (e.g. "metallurgist")
    amount       REAL NOT NULL,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (building_key, job),
    FOREIGN KEY (building_key) REFERENCES building(key)
);
CREATE TABLE building_modifier (
    building_key TEXT NOT NULL,
    scope        TEXT NOT NULL,     -- 'planet' | 'country' | 'system' | 'station'
    modifier_key TEXT NOT NULL,
    value        REAL NOT NULL,     -- without ascension perks
    condition    TEXT,              -- an ascension perk the row needs; NULL = always
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (building_key, sort_order),
    FOREIGN KEY (building_key) REFERENCES building(key)
);
-- A branch office building's or holding's modifier blocks one by one, gates kept (building_modifier
-- sums them): scope 'planet' = the host colony, 'country' = the owner (a branch office's
-- corporate owner: its capital's jobs). owner_civic: the block needs the owner to have that civic;
-- condition: any other gate, as flat trigger text. Planner (MegaCorp) and dashboard.
CREATE TABLE building_conditional_modifier (
    building_key TEXT NOT NULL,
    scope        TEXT NOT NULL,     -- 'planet' | 'country'
    modifier_key TEXT NOT NULL,     -- jobs included (job_capital_trader_add)
    value        REAL NOT NULL,
    owner_civic  TEXT,
    condition    TEXT,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (building_key, sort_order),
    FOREIGN KEY (building_key) REFERENCES building(key)
);
-- A civic/origin a building hard-requires (potential/allow/can_build, scripted triggers
-- expanded; an optional path inside an OR with other conditions doesn't count).
CREATE TABLE building_unlock (
    owner_key    TEXT NOT NULL,     -- civic or origin key
    building_key TEXT NOT NULL,
    PRIMARY KEY (owner_key, building_key),
    FOREIGN KEY (building_key) REFERENCES building(key)
);

-- Job replacements: a civic/origin swaps a base job for a variant (Catalytic Processing:
-- Metallurgist → Catalytic Technician). Derived from each base job's `swap_type` blocks,
-- resolving the swap `trigger` through scripted_triggers to a has_civic / has_origin.
DROP TABLE IF EXISTS job_swap_modifier;
DROP TABLE IF EXISTS job_swap_resource;
DROP TABLE IF EXISTS job_swap;
CREATE TABLE job_swap (
    source_kind  TEXT NOT NULL,     -- 'civic' | 'origin'
    source_key   TEXT NOT NULL,     -- e.g. "civic_catalytic_processing"
    base_job     TEXT NOT NULL,     -- e.g. "foundry"
    base_name    TEXT,              -- e.g. "Metallurgist"
    swapped_job  TEXT NOT NULL,     -- e.g. "catalytic_technician"
    swapped_name TEXT,              -- e.g. "Catalytic Technician"
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (source_kind, source_key, base_job, swapped_job)
);
-- Each swap's effective resources, for both sides of the tooltip: the base job's
-- produces/upkeep evaluated in a plain empire (side='base') and with the swap condition
-- active (side='swapped', e.g. Catalytic Technician → alloys from Food, not Minerals).
CREATE TABLE job_swap_resource (
    source_key  TEXT NOT NULL,
    base_job    TEXT NOT NULL,
    swapped_job TEXT NOT NULL,
    side        TEXT NOT NULL,      -- 'base' | 'swapped'
    kind        TEXT NOT NULL,      -- 'produces' | 'upkeep'
    resource    TEXT NOT NULL,
    amount      REAL NOT NULL,
    PRIMARY KEY (source_key, base_job, swapped_job, side, kind, resource)
);
-- Same, for the job's non-resource modifiers (Crime, Stability, Amenities, …) on each
-- side of the swap (e.g. Enforcer −25 Crime/+0.2 Stability → Educator −20 Crime/+10% Ethics).
CREATE TABLE job_swap_modifier (
    source_key  TEXT NOT NULL,
    base_job    TEXT NOT NULL,
    swapped_job TEXT NOT NULL,
    side        TEXT NOT NULL,      -- 'base' | 'swapped'
    modifier    TEXT NOT NULL,
    value       REAL NOT NULL,
    PRIMARY KEY (source_key, base_job, swapped_job, side, modifier)
);

-- Home-system initializers usable as a custom-empire start (`usage = custom_empire`
-- in common/solar_system_initializers/*.txt). `name` is the localised system name.
DROP TABLE IF EXISTS initializer;
CREATE TABLE initializer (
    key        TEXT PRIMARY KEY,   -- e.g. "sol_system_initializer"
    name       TEXT,               -- localised, e.g. "Sol"
    sort_order INTEGER NOT NULL DEFAULT 0
);

-- Diplomacy/portrait rooms an empire can pick (the backdrop behind the ruler). Rooms
-- are gfx entities with no localisation, so the set is the distinct `room = "…"` values
-- used by the prescripted empires; `label` is derived from the key.
DROP TABLE IF EXISTS room;
CREATE TABLE room (
    key        TEXT PRIMARY KEY,   -- e.g. "default_room", "machine_room"
    label      TEXT,               -- derived, e.g. "Default", "Slaving Despots"
    sort_order INTEGER NOT NULL DEFAULT 0
);

-- Empire flag assets scanned from the flags/ directory: each icon category's files and
-- the background files (the colours come from named_color). Icons/backgrounds are .dds.
DROP TABLE IF EXISTS flag_asset;
CREATE TABLE flag_asset (
    kind       TEXT NOT NULL,      -- 'icon' | 'background'
    category   TEXT NOT NULL,      -- e.g. "pirate"; "backgrounds" for backgrounds
    file       TEXT NOT NULL,      -- e.g. "flag_pirate_2.dds"
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (kind, category, file)
);

-- Flag colour swatches from flags/colors.txt: the `map` colour of each, which the galaxy map
-- uses for an empire's territory and borders (a save's country.flag.colors names its swatches).
-- Shipsets (common/graphical_culture) and the ship kinds each builds: `uses_ship_category`
-- (empire dashboard: a bio-ship empire researches the bio hulls, not Battleships).
DROP TABLE IF EXISTS graphical_culture;
CREATE TABLE graphical_culture (
    key             TEXT PRIMARY KEY,  -- e.g. "biogenesis_02"
    ship_kinds_json TEXT NOT NULL      -- ["bio_ship","space_amoeba",…]; [] where none listed
);

DROP TABLE IF EXISTS flag_color;
CREATE TABLE flag_color (
    key TEXT PRIMARY KEY,          -- e.g. "blue"
    r   INTEGER NOT NULL,
    g   INTEGER NOT NULL,
    b   INTEGER NOT NULL
);

-- Prescripted (predefined) empires from prescripted_countries/*.txt — the built-in
-- empires the game ships, usable as starting points. Scalar setup in
-- prescripted_empire; the repeated picks (traits/civics/ethics) in
-- prescripted_empire_item. Same shape as a user_empire_designs.txt entry.
DROP TABLE IF EXISTS prescripted_empire_item;
DROP TABLE IF EXISTS prescripted_empire;
CREATE TABLE prescripted_empire (
    key                TEXT PRIMARY KEY,   -- e.g. "tzynn", "humans1"
    name               TEXT,              -- localised display name
    adjective          TEXT,              -- empire adjective, e.g. "Tzynn"
    ship_prefix        TEXT,              -- e.g. "TIS"
    species_class      TEXT,              -- phenotype, e.g. "REP", "HUM", "MACHINE"
    species_portrait   TEXT,
    species_name       TEXT,              -- species (singular) name
    species_plural     TEXT,              -- species plural
    species_adjective  TEXT,              -- species adjective
    secondary_class    TEXT,              -- second founding species (Syncretic/Necrophage/…); NULL if none
    secondary_portrait TEXT,
    secondary_name     TEXT,
    secondary_plural   TEXT,
    secondary_adjective TEXT,
    ruler_name         TEXT,              -- starting leader's name
    planet_name        TEXT,              -- homeworld name
    system_name        TEXT,              -- home system / star name
    authority          TEXT,              -- e.g. "auth_imperial"
    government         TEXT,              -- e.g. "gov_star_empire"
    origin             TEXT,              -- e.g. "origin_default"
    planet_class       TEXT,              -- e.g. "pc_desert"
    initializer        TEXT,              -- home-system initializer, e.g. "sol_system_initializer"
    graphical_culture  TEXT,              -- ship appearance, e.g. "reptilian_01"
    ship_size          TEXT,              -- a nomad's arkship type, e.g. "science_arkship_tier_1"; NULL otherwise
    selectable         INTEGER NOT NULL DEFAULT 1,  -- 0 = design-only template (playable = empire_design_never)
    sort_order         INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE prescripted_empire_item (
    empire_key TEXT NOT NULL,
    kind       TEXT NOT NULL,      -- 'trait' | 'secondary_trait' | 'civic' | 'ethic'
    value      TEXT NOT NULL,      -- e.g. "trait_strong", "civic_slaver_guilds", "ethic_authoritarian"
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (empire_key, kind, value),
    FOREIGN KEY (empire_key) REFERENCES prescripted_empire(key)
);

-- Precursors: the ancient civilisations whose archaeology chains grant rewards.
-- The precursor<->reward mapping is spread across event files (no single source
-- file joins them), so the spine is the hand-curated PRECURSORS config; the
-- effect numbers and display names below are pulled from the game files.
DROP TABLE IF EXISTS precursor_homeworld_reward;
DROP TABLE IF EXISTS precursor_technology;
DROP TABLE IF EXISTS precursor_building_modifier;
DROP TABLE IF EXISTS precursor_building_resource;
DROP TABLE IF EXISTS precursor_building;
DROP TABLE IF EXISTS precursor_reward_modifier;
DROP TABLE IF EXISTS precursor_relic_active_modifier;
DROP TABLE IF EXISTS precursor_relic_resource;
DROP TABLE IF EXISTS precursor_relic_passive_text;
DROP TABLE IF EXISTS precursor_relic_modifier;
DROP TABLE IF EXISTS precursor_relic;
DROP TABLE IF EXISTS precursor;
DROP TABLE IF EXISTS relic_passive_text;
DROP TABLE IF EXISTS relic_modifier;
DROP TABLE IF EXISTS relic_active_modifier;
DROP TABLE IF EXISTS relic;
CREATE TABLE precursor (
    key                TEXT PRIMARY KEY,   -- e.g. "precursor_1", "precursor_baol_1"
    name               TEXT,               -- localised, e.g. "Vultaum"
    required_dlc       TEXT,               -- NULL = base game; FK to dlc.name
    system_initializer TEXT,               -- home system, e.g. "vultaumar_system"
    picture            TEXT,               -- GFX_precursor_*
    num_digsites       INTEGER,            -- archaeological_site_type count in the chain
    sort_order         INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (required_dlc) REFERENCES dlc(name)
);

CREATE TABLE precursor_relic (
    precursor_key TEXT PRIMARY KEY,        -- 0..1 relic per precursor (First League/Irassian have none)
    relic_key     TEXT NOT NULL,           -- e.g. "r_reality_perforator"
    name          TEXT,                    -- localised relic name, e.g. "Vultaum Reality Perforator"
    portrait      TEXT,                    -- GFX_relic_*
    score         INTEGER,                 -- relic score value
    description   TEXT,                    -- flavour text (<relic_key>_desc)
    active_effect TEXT,                    -- localised triumph (active) ability tooltip
    active_mode   TEXT,                    -- 'direct' | 'random' | 'choice' (how active mods are applied)
    active_detail TEXT,                    -- how the active modifiers are granted (random/duration), e.g.
                                           --   "One at random for 2–5 years, or all of them for 1 year"
    triumph_cooldown_days INTEGER,         -- cooldown after activating the triumph effect
    FOREIGN KEY (precursor_key) REFERENCES precursor(key)
);

-- Temporary modifiers a triumph can grant via its event (e.g. the Vultaum Reality
-- Perforator's random combat buffs). Resolved by following active_effect's
-- country_event → the event's (locked_)random_list → add_modifier → static modifier.
CREATE TABLE precursor_relic_active_modifier (
    relic_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,          -- e.g. "ship_weapon_damage"
    modifier_value REAL NOT NULL,
    group_label    TEXT,                   -- for 'choice' actives, the option name (e.g. "Martial Guidance")
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (relic_key, modifier_key, group_label),
    FOREIGN KEY (relic_key) REFERENCES precursor_relic(relic_key)
);

-- Relic passive effects (triggered_country_modifier). condition holds the
-- 'potential' qualifier when the passive only applies to some empire types.
CREATE TABLE precursor_relic_modifier (
    relic_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    condition      TEXT,                   -- NULL = always; else e.g. "is_machine_empire = yes"
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (relic_key, modifier_key, condition),
    FOREIGN KEY (relic_key) REFERENCES precursor_relic(relic_key)
);

-- Non-numeric passive effects (a relic's triggered_country_modifier custom_tooltip),
-- e.g. the Cybrex Warform armies, or the Cryo Core's wilderness-only district. Like
-- precursor_relic_modifier, `condition` holds the 'potential' when it only applies
-- to some empire types (NULL = always).
CREATE TABLE precursor_relic_passive_text (
    relic_key  TEXT NOT NULL,
    text       TEXT NOT NULL,
    condition  TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (relic_key, text),
    FOREIGN KEY (relic_key) REFERENCES precursor_relic(relic_key)
);

-- Resources involved in the triumph (active) ability: 'cost' = spent to activate
-- (resources.cost), 'produces' = gained (active_effect add_resource). scales = 1
-- when the amount grows with use (a multiplier, e.g. Cybrex cybrex_count: the War
-- Forge produces 1000 alloys at first use, +1000 each subsequent use).
CREATE TABLE precursor_relic_resource (
    relic_key  TEXT NOT NULL,
    kind       TEXT NOT NULL,              -- 'cost' | 'produces'
    resource   TEXT NOT NULL,              -- e.g. "unity", "minerals", "alloys"
    amount     REAL NOT NULL,
    scales     INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (relic_key, kind, resource),
    FOREIGN KEY (relic_key) REFERENCES precursor_relic(relic_key)
);

-- Every relic (common/relics), not only a precursor's: what one an event gives does, for the empire
-- dashboard. Columns as in precursor_relic; the passive effects in relic_modifier and
-- relic_passive_text, shaped as precursor_relic_modifier / precursor_relic_passive_text.
CREATE TABLE relic (
    key           TEXT PRIMARY KEY,        -- e.g. "r_the_defragmentor"
    name          TEXT,                    -- "The Defragmentor"
    description   TEXT,                    -- flavour text (<key>_desc)
    active_effect TEXT,                    -- localised triumph (active) ability tooltip
    active_detail TEXT,                    -- how the triumph's modifiers are granted, if it has some
    triumph_cooldown_days INTEGER,
    sort_order    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE relic_modifier (
    relic_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    condition      TEXT,                   -- NULL = always; else e.g. "is_machine_empire = yes"
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (relic_key, modifier_key, condition),
    FOREIGN KEY (relic_key) REFERENCES relic(key)
);

-- What the triumph grants for its duration (the Defragmentor's relic_defragmentor), as
-- precursor_relic_active_modifier.
CREATE TABLE relic_active_modifier (
    relic_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    group_label    TEXT,                   -- a 'choice' triumph's option name
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (relic_key, modifier_key, group_label),
    FOREIGN KEY (relic_key) REFERENCES relic(key)
);

CREATE TABLE relic_passive_text (
    relic_key  TEXT NOT NULL,
    text       TEXT NOT NULL,
    condition  TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (relic_key, text),
    FOREIGN KEY (relic_key) REFERENCES relic(key)
);

-- The permanent empire modifier granted for completing the chain. Vultaum has
-- several variants (player choice + empire type); 'variant' distinguishes them.
CREATE TABLE precursor_reward_modifier (
    precursor_key  TEXT NOT NULL,
    static_modifier TEXT NOT NULL,         -- e.g. "artifact_cybrex_research_completed"
    variant        TEXT NOT NULL DEFAULT 'default',
    name           TEXT,                   -- localised modifier name (if any)
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (precursor_key, static_modifier, modifier_key),
    FOREIGN KEY (precursor_key) REFERENCES precursor(key)
);

-- Precursor buildings, of two kinds (see `source`): 'homeworld' = unique buildings
-- granted on the precursor's home planet; 'technology' = empire-wide buildable
-- buildings unlocked by the precursor's "Secrets of …" technology (tech_key) — for
-- those, scope is 'planet' or 'starbase' (orbital).
CREATE TABLE precursor_building (
    precursor_key   TEXT NOT NULL,
    building_key    TEXT NOT NULL,         -- e.g. "building_zroni_equilibrator", "cybrex_mining_hub"
    name            TEXT,                  -- localised building name
    scope           TEXT,                  -- "planet" or "starbase"
    source          TEXT NOT NULL DEFAULT 'homeworld',  -- 'homeworld' | 'technology'
    tech_key        TEXT,                  -- unlocking tech (source='technology'); else NULL
    category        TEXT,                  -- e.g. "government", "resource"
    build_time_days INTEGER,               -- base_buildtime (resolving @vars)
    empire_limit    INTEGER,               -- base_cap_amount: max buildable per empire (NULL = uncapped)
    planet_limit    INTEGER,               -- planet_limit: max buildable per planet (NULL = uncapped)
    can_demolish    INTEGER,               -- 1 = demolishable, 0 = not
    PRIMARY KEY (precursor_key, building_key),
    FOREIGN KEY (precursor_key) REFERENCES precursor(key)
);

-- A precursor building's resources block: 'cost' (one-off to build), 'upkeep'
-- (monthly), 'produces' (monthly output). Amounts resolve @scripted_variables.
CREATE TABLE precursor_building_resource (
    building_key TEXT NOT NULL,
    kind         TEXT NOT NULL,            -- 'cost' | 'upkeep' | 'produces'
    resource     TEXT NOT NULL,            -- e.g. "minerals", "energy", "sr_zro"
    amount       REAL NOT NULL,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (building_key, kind, resource)
);

-- A precursor building's modifiers (one row per scope+modifier, with both the base
-- and the Archaeo-Engineers-boosted value already resolved). scope: 'planet' =
-- planet_modifier, 'country' = country_modifier, 'system'/'station' = the orbital
-- starbase building's triggered_system_/station_modifier, 'job' = jobs added via
-- the building's jobs/* inline_script (job_<x>_add, the regular-empire variant —
-- gestalt/FE empires get the calculator/archivist equivalents).
--   modifier_value = the value without ascension perks (the default).
--   ae_value       = the *total* value with the Archaeo-Engineers ascension perk
--                    (NULL when the perk makes no difference). Correctly handles
--                    both 'replacement' buildings (a NOT-AE base block + an AE block
--                    — e.g. Cybrex +100% → +150%) and 'additive' ones (an always-on
--                    base + an AE bonus on top — e.g. League +50 → +100).
--   condition      = NULL normally, or a *different* ascension perk's key (e.g.
--                    'ap_cosmogenesis') when the modifier only applies with that perk.
CREATE TABLE precursor_building_modifier (
    building_key   TEXT NOT NULL,
    scope          TEXT NOT NULL,          -- 'planet' | 'country' | 'system' | 'station' | 'job'
    modifier_key   TEXT NOT NULL,          -- e.g. "ship_shield_damage_mult", "job_biologist_add"
    modifier_value REAL NOT NULL,          -- value without ascension perks
    ae_value       REAL,                   -- total value with Archaeo-Engineers (NULL = no change)
    condition      TEXT,                   -- NULL, or a different required ascension-perk key
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (building_key, scope, modifier_key, condition)
);

-- A precursor's "Secrets of …" technology: a permanent research option granted by
-- the discovery special project (cannot appear in normal research draws). Each
-- unlocks one empire-wide building (unlocks_building_key → precursor_building).
CREATE TABLE precursor_technology (
    precursor_key       TEXT NOT NULL,
    tech_key            TEXT NOT NULL,      -- e.g. "tech_secrets_cybrex"
    name                TEXT,               -- localised tech name
    cost                INTEGER,            -- research cost (resolving @vars)
    tier                INTEGER,
    area                TEXT,               -- e.g. "society"
    category            TEXT,               -- e.g. "archaeostudies"
    unlocks_building_key TEXT,              -- the building this tech unlocks
    PRIMARY KEY (precursor_key, tech_key),
    FOREIGN KEY (precursor_key) REFERENCES precursor(key)
);

-- The one-time "Homeworld reward" granted by the event that fires when a
-- precursor's home world is finally discovered (separate from the permanent
-- empire modifier in precursor_reward_modifier and the relic). Two reward shapes
-- share this table: a scaled resource burst (add_monthly_resource_mult — a
-- multiplier on the empire's current monthly output of that resource, clamped to
-- [min, max]); and the flat random minor_artifacts payout (resource =
-- 'minor_artifacts', multiplier = NULL, min/max = the payout bounds, e.g.
-- 750..1500 for a large reward). Not every precursor grants every shape.
CREATE TABLE precursor_homeworld_reward (
    precursor_key TEXT NOT NULL,
    resource      TEXT NOT NULL,           -- e.g. "unity", "engineering_research", "minor_artifacts"
    multiplier    REAL,                    -- add_monthly_resource_mult value (×output); NULL = flat amount
    min_amount    REAL NOT NULL,
    max_amount    REAL NOT NULL,
    sort_order    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (precursor_key, resource),
    FOREIGN KEY (precursor_key) REFERENCES precursor(key)
);

-- Convenience header view: one row per precursor with its (0..1) relic and
-- building pre-joined. The multi-row effects stay in their child tables —
-- join precursor_relic_modifier on relic_key, precursor_reward_modifier on key.
DROP VIEW IF EXISTS precursor_full;
CREATE VIEW precursor_full AS
SELECT
    p.key, p.name, p.required_dlc, p.system_initializer, p.num_digsites, p.picture,
    pr.relic_key, pr.name AS relic_name, pr.score AS relic_score,
    pr.description AS relic_description, pr.active_effect AS relic_active_effect,
    pb.building_key, pb.name AS building_name, pb.scope AS building_scope
FROM precursor p
LEFT JOIN precursor_relic    pr ON pr.precursor_key = p.key
LEFT JOIN precursor_building pb ON pb.precursor_key = p.key
ORDER BY p.sort_order;

-- Deposit dictionary: every orbital/planetary/blocker deposit, so home-system
-- planet deposits resolve to exact resource yields, modifiers and clear costs.
DROP TABLE IF EXISTS deposit_habitat_modifier;
DROP TABLE IF EXISTS deposit_modifier;
DROP TABLE IF EXISTS deposit_resource;
DROP TABLE IF EXISTS deposit;
CREATE TABLE deposit (
    key         TEXT PRIMARY KEY,       -- e.g. "d_minerals_10", "d_ruined_arcology"
    name        TEXT,                   -- localised name
    category    TEXT,                   -- e.g. "orbital_mining_deposits", "deposit_cat_blockers"
    is_blocker  INTEGER NOT NULL DEFAULT 0,
    clear_time  INTEGER,                -- days to clear (blockers)
    prerequisites TEXT,                 -- technologies needed to clear it, comma-separated
    source_file TEXT
);
CREATE TABLE deposit_resource (
    deposit_key TEXT NOT NULL,
    kind        TEXT NOT NULL,          -- 'produces' | 'cost' | 'upkeep'
    resource    TEXT NOT NULL,          -- e.g. "minerals", "physics_research"
    amount      REAL NOT NULL,
    PRIMARY KEY (deposit_key, kind, resource),
    FOREIGN KEY (deposit_key) REFERENCES deposit(key)
);
CREATE TABLE deposit_modifier (
    deposit_key    TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    PRIMARY KEY (deposit_key, modifier_key),
    FOREIGN KEY (deposit_key) REFERENCES deposit(key)
);
-- What an orbital deposit gives a habitat in its system (`habitat_modifier`), e.g. d_minerals_3 →
-- district_hab_mining_max_add 2. Empire dashboard: habitat sites.
CREATE TABLE deposit_habitat_modifier (
    deposit_key    TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    PRIMARY KEY (deposit_key, modifier_key),
    FOREIGN KEY (deposit_key) REFERENCES deposit(key)
);

-- Precursor home systems (1..n per precursor) and their planets/deposits.
-- planet.id is the synthetic "<initializer>#<index>" so child rows resolve in
-- both the SQL dump and SQLite without relying on autoincrement/lastrowid.
DROP TABLE IF EXISTS precursor_megastructure;
DROP TABLE IF EXISTS precursor_planet_modifier;
DROP TABLE IF EXISTS precursor_planet_deposit;
DROP TABLE IF EXISTS precursor_planet;
DROP TABLE IF EXISTS precursor_system;
CREATE TABLE precursor_system (
    precursor_key TEXT NOT NULL,
    initializer   TEXT NOT NULL,         -- e.g. "fen_habbanis_system"
    name          TEXT,                  -- localised system name
    star_class    TEXT,                  -- e.g. "sc_g"
    sort_order    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (precursor_key, initializer),
    FOREIGN KEY (precursor_key) REFERENCES precursor(key)
);
CREATE TABLE precursor_planet (
    id                 TEXT PRIMARY KEY,  -- "<initializer>#<index>"
    precursor_key      TEXT NOT NULL,
    initializer        TEXT NOT NULL,
    name               TEXT,
    planet_class       TEXT,              -- e.g. "pc_relic", "pc_nuked", "pc_cybrex"
    planet_class_label TEXT,              -- localised, e.g. "Relic World", "Tomb World"
    size               INTEGER,
    is_moon            INTEGER NOT NULL DEFAULT 0,
    is_homeworld       INTEGER NOT NULL DEFAULT 0,  -- carries a *_homeworld planet flag
    flags              TEXT,              -- space-joined planet flags
    sort_order         INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (precursor_key) REFERENCES precursor(key)
);
CREATE TABLE precursor_planet_deposit (
    planet_id   TEXT NOT NULL,
    deposit_key TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (planet_id)   REFERENCES precursor_planet(id),
    FOREIGN KEY (deposit_key) REFERENCES deposit(key)
);
CREATE TABLE precursor_planet_modifier (
    planet_id       TEXT NOT NULL,
    static_modifier TEXT NOT NULL,        -- e.g. "first_league_homeworld"
    modifier_key    TEXT NOT NULL,
    modifier_value  REAL NOT NULL,
    PRIMARY KEY (planet_id, static_modifier, modifier_key),
    FOREIGN KEY (planet_id) REFERENCES precursor_planet(id)
);
CREATE TABLE precursor_megastructure (
    precursor_key TEXT NOT NULL,
    initializer   TEXT NOT NULL,
    type          TEXT NOT NULL,          -- e.g. "hyper_relay_ruined"
    type_label    TEXT,                   -- localised, e.g. "Ruined Hyper Relay"
    count         INTEGER NOT NULL DEFAULT 1,  -- e.g. 4 for the Cybrex ruined ring sections
    PRIMARY KEY (precursor_key, initializer, type),
    FOREIGN KEY (precursor_key) REFERENCES precursor(key)
);

DROP TABLE IF EXISTS tech_fallen_empire;
CREATE TABLE tech_fallen_empire (
    key          TEXT PRIMARY KEY,
    label        TEXT,
    description  TEXT,
    area         TEXT NOT NULL,
    area_label   TEXT,
    category     TEXT,
    category_label TEXT,
    building_key TEXT,               -- FK to building.key; NULL for ship-component techs
    sort_order   INTEGER NOT NULL DEFAULT 0
);

-- Every non-repeatable tech with its base research cost (before empire size, galaxy setting and
-- other cost modifiers). The empire dashboard names a save's current research from this.
-- Static modifiers (common/static_modifiers) with their numeric effects — the empire dashboard
-- names and explains those a save puts on the empire (`country.timed_modifier`).
DROP TABLE IF EXISTS static_modifier_modifier;
DROP TABLE IF EXISTS static_modifier;
CREATE TABLE static_modifier (
    key         TEXT PRIMARY KEY,          -- e.g. "galactic_market_founder"
    name        TEXT,                      -- e.g. "Market Nexus"
    description TEXT,
    tooltip     TEXT                       -- custom_tooltip text, the only effect shown for some
);
CREATE TABLE static_modifier_modifier (
    static_key     TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (static_key, modifier_key),
    FOREIGN KEY (static_key) REFERENCES static_modifier(key)
);
-- Anomaly categories and their level (empire dashboard: anomaly research time).
DROP TABLE IF EXISTS anomaly_category;
CREATE TABLE anomaly_category (
    key   TEXT PRIMARY KEY,                -- e.g. "GEN_PLAYGROUND_CAT"
    level INTEGER,                         -- difficulty; vs. the scientist's level picks the research days
    name  TEXT,
    description   TEXT,
    outcomes_json TEXT                     -- [{"event":"anomaly.35","name":"Crashed Scout Craft"}]: on_success events
);
-- Names of the prescripted empires (loc keys PRESCRIPTED_* and EMPIRE_DESIGN_*): rulers,
-- species, empires, as a save names them (`key="PRESCRIPTED_ruler_name_humans1"`), and the
-- random names that are localisation keys (systems: "VOIDWORM_SYSTEM_12"), for the empire dashboard.
DROP TABLE IF EXISTS prescripted_name;
CREATE TABLE prescripted_name (
    key  TEXT PRIMARY KEY,                 -- e.g. "PRESCRIPTED_ruler_name_humans1"
    text TEXT NOT NULL                     -- e.g. "Dolores Muwanga"
);
-- Species rights (common/species_rights/<kind>/): every option per kind, `kind` being the save's
-- field in country.modules.standard_species_rights_module.primary, with its tooltip and the
-- unconditional pop group modifiers it grants (species_right_modifier).
DROP TABLE IF EXISTS species_right_modifier;
DROP TABLE IF EXISTS species_right;
CREATE TABLE species_right (
    key            TEXT PRIMARY KEY,       -- e.g. "living_standard_normal"
    kind           TEXT NOT NULL,          -- citizenship / living_standard / military_service / …
    kind_order     INTEGER NOT NULL,       -- the game's order of the kinds
    name           TEXT,                   -- e.g. "Decent Conditions"
    description    TEXT,                   -- the game's tooltip (`<key>_tooltip`)
    is_slavery     INTEGER NOT NULL DEFAULT 0, -- a citizenship whose species takes a slavery type
    is_purge       INTEGER NOT NULL DEFAULT 0, -- a citizenship whose species takes a purge type
    potential_json TEXT,
    allow_json     TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE species_right_modifier (
    right_key   TEXT NOT NULL,
    modifier    TEXT NOT NULL,             -- e.g. "pop_bonus_workforce_mult"
    value       REAL NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (right_key, modifier),
    FOREIGN KEY (right_key) REFERENCES species_right(key)
);
-- Leader traits (common/traits, the leader files) and their untriggered modifiers by scope
-- (country, self, councilor, fleet, army, planet, sector), for the empire dashboard.
DROP TABLE IF EXISTS leader_trait_modifier;
DROP TABLE IF EXISTS leader_trait;
CREATE TABLE leader_trait (
    key            TEXT PRIMARY KEY,       -- e.g. "trait_ruler_eye_for_talent_2", "leader_trait_resilient"
    name           TEXT,
    description    TEXT,
    leader_classes TEXT,                   -- comma list
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE leader_trait_modifier (
    trait_key      TEXT NOT NULL,
    scope          TEXT NOT NULL,          -- where it applies: modifier (wherever assigned), self, councilor,
                                           -- fleet, army, planet, sector, galcom, federation, background_planet
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    potential_json TEXT,                   -- a triggered block's condition, normalised (THIS the leader); NULL: always
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (trait_key, sort_order)    -- one modifier may come under several conditions
);
-- The empire focus (common/country_focus): categories, the cards (tasks) and the rewards per
-- category, each a research option offered at `cost` focus progress.
DROP TABLE IF EXISTS focus_category;
DROP TABLE IF EXISTS focus_card;
DROP TABLE IF EXISTS focus_reward;
CREATE TABLE focus_category (
    key         TEXT PRIMARY KEY,          -- core_focus / exploration / conquest / development
    name        TEXT,
    description TEXT,
    selectable  INTEGER NOT NULL DEFAULT 1,
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE focus_card (
    key         TEXT PRIMARY KEY,          -- e.g. "development_focus_100"
    category    TEXT,
    tier        INTEGER,
    name        TEXT,
    hint        TEXT,                      -- how to do it
    requirement TEXT,                      -- the condition's success texts
    progress_json TEXT,                    -- [{"category":"development","amount":10}]: what finishing it gives
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE focus_reward (
    key         TEXT PRIMARY KEY,          -- e.g. "development_rewards_2"
    category    TEXT,
    cost        REAL,                      -- focus progress needed
    options_json TEXT,                     -- [{"tech":"tech_x","when":<trigger>|null}]: the research option it adds
                                           -- (permanent until researched), by if/else branch
    sort_order  INTEGER NOT NULL DEFAULT 0
);
-- Timers of player actions (decisions, artifact and astral actions, enclave deals): the timed
-- modifiers and timed flags an action sets or waits on, for the empire dashboard's upcoming list.
DROP TABLE IF EXISTS action_timer;
CREATE TABLE action_timer (
    timer_kind  TEXT NOT NULL,             -- modifier / flag
    timer_key   TEXT NOT NULL,             -- e.g. "arcane_deciphering_cooldown"
    action_kind TEXT NOT NULL,             -- decision / artifact_action / astral_action / relic /
                                           -- diplomatic_action / federation_law / enclave
    action_key  TEXT NOT NULL,             -- e.g. "artifact_arcane_deciphering", an enclave option's name key
    action_name TEXT,
    role        TEXT NOT NULL,             -- cooldown: the action waits for it to end (NOT = { has_* });
                                           -- bonus: only an `if` in its effect waits (the action
                                           -- stays possible, without that part); effect: only sets it
    days        INTEGER,                   -- its length where the action sets it with a number
    PRIMARY KEY (timer_kind, timer_key, action_kind, action_key)
);
-- An astral action's own cooldown (`cooldown`, days): tracked by the engine, not by a modifier.
DROP TABLE IF EXISTS astral_action_cooldown;
CREATE TABLE astral_action_cooldown (
    key   TEXT PRIMARY KEY,                -- e.g. "action_dimensional_lock"
    name  TEXT,
    days  INTEGER NOT NULL
);
-- Astral actions (common/astral_actions), the empire dashboard's astral tab: what each costs and
-- how many completed astral rifts unlock it (the game's Astral Actions window).
DROP TABLE IF EXISTS astral_action;
CREATE TABLE astral_action (
    key              TEXT PRIMARY KEY,     -- e.g. "action_astral_boost"
    name             TEXT,
    description      TEXT,                 -- `<key>_desc`
    unlock_threshold INTEGER NOT NULL,     -- completed astral rifts it needs (0: none)
    cooldown_days    INTEGER,              -- `cooldown`, days
    usages           INTEGER,              -- `usages`: how often it can be taken at all (NULL: no limit)
    upgrade          TEXT,                 -- `upgrade`: the action that replaces it once used up
    costs_json       TEXT NOT NULL,        -- [{"resources":{"astral_threads":1},"scaled":{"value":
                                           -- "scaled_astral_action_cost","base":500,"increase":50,
                                           -- "variable":"astral_boost_usage_count","max":1000}|null,
                                           -- "when":{"variable","op","value"}|<trigger>|null}]: one per
                                           -- `cost` block, every one whose `when` holds is paid; a scaled
                                           -- cost is resources × min(max, base + increase × variable),
                                           -- with "base_days" also × triumph days left / base_days
    potential_json   TEXT,                 -- normalised `potential`: shown at all
    allow_json       TEXT,                 -- normalised `allow`
    sort_order       INTEGER NOT NULL      -- file order: the game window's
);
-- Astral rift types (common/astral_rifts).
DROP TABLE IF EXISTS astral_rift;
CREATE TABLE astral_rift (
    key          TEXT PRIMARY KEY,         -- e.g. "tropical_habitat" (the save's rift `type`)
    name         TEXT,                     -- e.g. "Tropical Habitat"
    randomized   INTEGER NOT NULL,         -- 0: never rolled at random (an origin's or event's own rift)
    settled_only INTEGER NOT NULL,         -- 1: its weight is 0 for nomads
    relic        TEXT,                     -- `can_reward_relic`: the relic it can give
    first_event  TEXT,                     -- e.g. "astral_rift.3100"
    sort_order   INTEGER NOT NULL
);
-- The events entering a system fires (on_entering_system_first_time, on_entering_system,
-- on_entering_system_fleet), by the star flags they test on that system (system_events.py).
DROP TABLE IF EXISTS system_entry_event;
CREATE TABLE system_entry_event (
    event_id            TEXT PRIMARY KEY,      -- e.g. "leviathans.3202"
    on_action           TEXT NOT NULL,         -- on_entering_system_first_time | _system | _system_fleet
    title               TEXT,                  -- e.g. "Crystalline Asteroids"
    description         TEXT,                  -- the first desc; a scope's name as "…"
    star_flags_json     TEXT NOT NULL,         -- the system has all of them, e.g. ["guardians_hive_system"]
    any_star_flags_json TEXT,                  -- and one of these (an OR), e.g. enclave.100's tunnels
    not_star_flags_json TEXT,                  -- and none of these, e.g. ["hivers_defeated"]
    once_flag           TEXT,                  -- a country flag that makes it fire once per empire:
                                               -- the trigger wants it unset, the event sets it
                                               -- (apoc.1: encountered_first_gateway)
    sort_order          INTEGER NOT NULL       -- its place in the on_action's list
);
-- Situations (common/situations) and their approaches and stages, special projects
-- (common/special_projects).
-- Event chains (common/event_chains): the situation log's entries a country runs and completes —
-- precursors (`vultaum_chain`, 6 artifacts), the L-Cluster (`l_cluster_chain`, 7 insights).
DROP TABLE IF EXISTS event_chain;
CREATE TABLE event_chain (
    key           TEXT PRIMARY KEY,        -- e.g. "cybrex_chain"
    title         TEXT,                    -- `<key>_title`: "Precursors - The Cybrex"
    category      TEXT,                    -- `situation_log_category`: precursors / developments / …
    counters_json TEXT                     -- [{"key":"cybrex_artifacts","max":6}]; NULL: none
);
DROP TABLE IF EXISTS situation_block;
DROP TABLE IF EXISTS situation_stage_modifier;
DROP TABLE IF EXISTS situation_stage;
DROP TABLE IF EXISTS situation_approach;
DROP TABLE IF EXISTS situation;
DROP TABLE IF EXISTS special_project;
CREATE TABLE situation (
    key         TEXT PRIMARY KEY,          -- e.g. "situation_alloys_deficit"
    name        TEXT,
    description TEXT,
    category    TEXT,                      -- positive / negative / neutral
    permanent   INTEGER NOT NULL DEFAULT 0 -- 1: never ends at either extreme (`permanent = yes`:
                                           -- Operational Reserves, Passenger Satisfaction)
);
CREATE TABLE situation_approach (
    situation_key TEXT NOT NULL,
    key           TEXT NOT NULL,           -- e.g. "deficit_approach_do_nothing"
    name          TEXT,
    tooltip       TEXT,
    is_default    INTEGER NOT NULL DEFAULT 0,
    sort_order    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (situation_key, key)
);
CREATE TABLE situation_stage (
    situation_key TEXT NOT NULL,
    key           TEXT NOT NULL,           -- e.g. "situation_nomad_economy_stage_2_stable"
    name          TEXT,                    -- e.g. "Medium"
    sort_order    INTEGER NOT NULL,        -- the stage's index: a save's `situations.<id>.stage`
    PRIMARY KEY (situation_key, key)
);
-- What stops a situation: a `monthly_progress` modifier with `mult = 0` or `factor = 0` — while
-- its conditions hold, the situation makes no progress (empire dashboard: what an ascension needs,
-- e.g. Gene Tailoring for genetic ascension, a Chamber of Silence for the Endbringers' Shroud).
CREATE TABLE situation_block (
    situation_key TEXT NOT NULL,
    sort_order    INTEGER NOT NULL,
    text          TEXT,                    -- the modifier's `desc`, localised: why it stopped
    trigger_json  TEXT NOT NULL,           -- normalised; `owner` followed; num_buildings as
                                           -- {leaf, building, cmp, value}
    PRIMARY KEY (situation_key, sort_order),
    FOREIGN KEY (situation_key) REFERENCES situation(key)
);
-- The country flags a stage's `on_first_enter` events set (empire dashboard: how to get a
-- building gated on a flag — 4.6 Cyberization stage 2's cyber.200 sets augmentation_center_available).
DROP TABLE IF EXISTS situation_stage_flag;
CREATE TABLE situation_stage_flag (
    situation_key TEXT NOT NULL,
    stage_key     TEXT NOT NULL,
    flag          TEXT NOT NULL,
    event_id      TEXT NOT NULL,
    PRIMARY KEY (situation_key, stage_key, flag, event_id)
);
-- A situation stage's modifiers while the situation is in it (empire dashboard: research speed
-- from the Nomad Economy's thriving stage and the like).
CREATE TABLE situation_stage_modifier (
    situation_key  TEXT NOT NULL,
    stage_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (situation_key, stage_key, modifier_key)
);
CREATE TABLE special_project (
    key           TEXT PRIMARY KEY,        -- e.g. "GAS_GIANT_BODIES_PROJECT"
    name          TEXT,
    description   TEXT,
    days          INTEGER,                 -- days_to_research (a ship's or fleet's project)
    cost          REAL,                    -- research cost, its base (the field halts meanwhile)
    department    TEXT,                    -- physics_technology / society_technology / engineering_technology
    outcomes_json TEXT,                    -- on_success events, as anomaly_category's
    event_chain   TEXT,                    -- e.g. "contract_colony_startup_chain" (contract.event_chain)
    requirements_json TEXT,                -- what must be there, e.g. {"carries_colony": 1} (an arkship), {"shipclass_science_ship": 1, "leader": "scientist"}
    arkship_branches INTEGER NOT NULL DEFAULT 0 -- 1: on_success differs by arkship type (is_science_arkship / is_military_arkship)
);
-- What anomaly categories, special projects and dig sites lead to: their events followed down to
-- the effects (extractor/outcomes.py documents the node kinds), for the empire dashboard.
DROP TABLE IF EXISTS outcome;
CREATE TABLE outcome (
    kind      TEXT NOT NULL,               -- anomaly / project / dig_site / event (a choice event, by id)
    key       TEXT NOT NULL,               -- anomaly_category.key, special_project.key, dig_site.key, event id
    tree_json TEXT NOT NULL,               -- [{"t":"event","id":"anomaly.2010","o":[…]}, …]
    flags_json TEXT,                       -- country flags set on the way: [{"k":"found_voyager"}, {"k":…,"ch":2}] (ch: dig-site chapter); NULL: none
    PRIMARY KEY (kind, key)
);
-- Archaeological site types (common/archaeological_site_types); a save's
-- `archaeological_sites.sites.<id>.type` is the key.
DROP TABLE IF EXISTS dig_site;
CREATE TABLE dig_site (
    key         TEXT PRIMARY KEY,          -- e.g. "site_star_petal"
    name        TEXT,                      -- e.g. "Gas Giant Structure"
    description TEXT,
    stages      INTEGER NOT NULL           -- chapters
);
-- Nomads contracts (common/missions, those whose mission category has is_contract = yes), for
-- the empire dashboard's contracts tab. A save's `missions.<id>.mission` is the key.
DROP TABLE IF EXISTS contract;
CREATE TABLE contract (
    key              TEXT PRIMARY KEY,     -- e.g. "contract_harvest_minerals"
    name             TEXT,                 -- e.g. "Remote Physics Research"
    category         TEXT NOT NULL,        -- e.g. "resource_contract", "science_contract_internal"
    time_to_accept   INTEGER,              -- days an offer stays open; NULL = no limit
    time_to_complete INTEGER,              -- days to finish once accepted; NULL = no limit
    event_chain      TEXT,                 -- its special projects share it (special_project.event_chain)
    steps            INTEGER,              -- progress needed (the first counter's max): Espionage Support 2 → 2
    reward_json      TEXT,                 -- {"scaled":[{"trade","resource","amount"}…] (× contract_bonus_value; a 2nd = partial success), "cruise", "fixed":{res:n}, "trust", "opinion"}; NULL: none found
    failed_opinion   REAL,                 -- the issuer's opinion of us on failure or cancel, e.g. -75
    operator_techs_json TEXT,              -- techs the operator needs (possible_operator), e.g. ["tech_mine_volatile_motes"]
    offer_techs_json TEXT,                 -- techs before it is offered at all (potential_operator), groups of which any one will do, e.g. [["tech_planetary_engineering"]]
    description      TEXT,                 -- what the operator does, e.g. "Transport delegates to [from.capital_scope.GetName] …"
    location         INTEGER NOT NULL      -- 1: the contract has a system (`location = yes`), 0: none (the game's default)
);
-- Display names of districts and zones (district specialisations, 4.x), for the empire dashboard.
DROP TABLE IF EXISTS district;
CREATE TABLE district (
    key   TEXT PRIMARY KEY,                -- e.g. "district_city"
    name  TEXT,                            -- e.g. "City District"
    color TEXT                             -- e.g. "#1c75bd", its grid-box icon's border; NULL = no icon
);
-- Government types (common/governments, e.g. "gov_representative_democracy" → "Representative
-- Democracy"), the name the game derives from authority, ethics and civics. Empire dashboard.
DROP TABLE IF EXISTS government_type;
CREATE TABLE government_type (
    key   TEXT PRIMARY KEY,
    name  TEXT
);
-- Cost and upkeep of districts and ship sizes (stations, outposts, …), the regular empire's
-- (unconditional, else first block), before modifiers. Empire dashboard: one-off spending, trade-offs.
DROP TABLE IF EXISTS district_resource;
CREATE TABLE district_resource (
    key      TEXT NOT NULL,                -- e.g. "district_mining"
    kind     TEXT NOT NULL,                -- 'cost' | 'upkeep' | 'produces'
    resource TEXT NOT NULL,
    amount   REAL NOT NULL,
    PRIMARY KEY (key, kind, resource)
);
-- The triggered resource blocks of a building, district, ship size or starbase part, next to its
-- `*_resource` row (the regular empire's). Per kind that has any triggered block, every block of
-- that kind: the game sums those whose trigger holds, and an untriggered one always applies.
-- 4.6: `buildings/nomadic_cost_switcher` (minerals, or rare crystals ×0.1 for a nomad),
-- `country_uses_bio_ships`, `is_wilderness_empire`, `is_megacorp` surcharges, origins, civics.
DROP TABLE IF EXISTS resource_variant;
CREATE TABLE resource_variant (
    source       TEXT NOT NULL,            -- the *_resource table: building_resource, district_resource,
                                           -- ship_size_resource, starbase_module_resource, starbase_building_resource
    key          TEXT NOT NULL,            -- the definition's key
    kind         TEXT NOT NULL,            -- 'cost' | 'upkeep' | 'produces'
    block        INTEGER NOT NULL,         -- the kind's blocks in file order, inline scripts after
    resource     TEXT NOT NULL,
    amount       REAL NOT NULL,            -- times the block's `mult`
    trigger_json TEXT,                     -- a condition on the empire (`owner`/`from` followed in
                                           -- place); planet or ship tests stay leaves; NULL: always
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (source, key, kind, block, resource)
);
DROP TABLE IF EXISTS district_job;
CREATE TABLE district_job (
    key    TEXT NOT NULL,                  -- e.g. "district_mining"
    job    TEXT NOT NULL,                  -- from job_<x>_add, e.g. "miner"
    amount REAL NOT NULL,                  -- positions, in pops (the save's job positions' unit)
    PRIMARY KEY (key, job)
);
-- Megastructure stages (empire dashboard: what a planned one costs). One row per stage it is
-- upgraded from, NULL for a first stage (dyson_sphere_1 ← dyson_sphere_0; dyson_sphere_2 ←
-- dyson_sphere_1 and dyson_swarm_3).
DROP TABLE IF EXISTS megastructure_resource;
DROP TABLE IF EXISTS megastructure;
CREATE TABLE megastructure (
    key          TEXT NOT NULL,            -- e.g. "dyson_sphere_1", "civilian_arkship_megastructure"
    upgrade_from TEXT
);
-- A stage's cost and upkeep, before modifiers. ships: 'any' | 'bio' | 'regular' — the
-- `country_uses_bio_ships` variant a block is gated on (bio empires pay part in food).
CREATE TABLE megastructure_resource (
    key      TEXT NOT NULL,
    kind     TEXT NOT NULL,                -- 'cost' | 'upkeep'
    resource TEXT NOT NULL,
    ships    TEXT NOT NULL,
    amount   REAL NOT NULL,
    PRIMARY KEY (key, kind, resource, ships)
);
-- base_buildtime of districts, ship sizes and buildings, megastructures' build_time, days before
-- modifiers (stations have none).
DROP TABLE IF EXISTS build_time;
CREATE TABLE build_time (
    key  TEXT PRIMARY KEY,
    days REAL NOT NULL
);
DROP TABLE IF EXISTS ship_size_resource;
CREATE TABLE ship_size_resource (
    key      TEXT NOT NULL,                -- e.g. "mining_station", "starbase_outpost"
    kind     TEXT NOT NULL,
    resource TEXT NOT NULL,
    amount   REAL NOT NULL,
    PRIMARY KEY (key, kind, resource)
);
-- Starbase modules and buildings (empire dashboard: what a system cost, the starbase planner).
-- Names from `sm_<key>`; category, potential and possible from the part's own block (ships.py).
DROP TABLE IF EXISTS starbase_part_modifier;
DROP TABLE IF EXISTS starbase_part;
CREATE TABLE starbase_part (
    key            TEXT PRIMARY KEY,       -- e.g. "solar_panel_network", "hydroponics_bay"
    kind           TEXT NOT NULL,          -- 'module' | 'building'
    name           TEXT,
    category       TEXT,                   -- e.g. "sm_colony_cat", "sm_military_cat"
    potential_json TEXT,                   -- normalised trigger tree (starbase scope), NULL = none
    possible_json  TEXT
);
-- A starbase part's modifiers per scope: `<scope>_modifier` and `triggered_<scope>_modifier`
-- (the latter with its `potential` as trigger_json). Scopes: station (the starbase itself),
-- system (every colony and station in the system: the Transit Hub's resettlement), planet
-- (an orbital ring's planet), country, orbit, ship, defense_platform, waystation_network_*.
CREATE TABLE starbase_part_modifier (
    key          TEXT NOT NULL,
    scope        TEXT NOT NULL,
    modifier_key TEXT NOT NULL,            -- e.g. "planet_resettlement_unemployed_mult"
    value        REAL NOT NULL,
    trigger_json TEXT,                     -- NULL = always
    sort_order   INTEGER NOT NULL,
    PRIMARY KEY (key, sort_order),
    FOREIGN KEY (key) REFERENCES starbase_part(key)
);
-- Ship designs' parts (empire dashboard: a design's base stats; empire modifiers not applied).
-- A ship size (common/ship_sizes): base hull and speed, its section slots, the component sets it
-- needs, the `modifier` block (evasion, armor, …) as {key: value}, resources {kind: {res: n}}.
DROP TABLE IF EXISTS ship_size;
CREATE TABLE ship_size (
    key                TEXT PRIMARY KEY,   -- e.g. "corvette", "starbase_starport"
    name               TEXT,
    class              TEXT,               -- e.g. "shipclass_military"
    hitpoints          REAL,
    speed              REAL,
    size_multiplier    REAL,               -- naval capacity used / command points
    is_station         INTEGER NOT NULL DEFAULT 0,
    section_slots_json TEXT,               -- ["mid"], ["bow", "mid", "stern"]
    required_sets_json TEXT,               -- ["power_core", "ftl_components", …]
    modifiers_json     TEXT,
    resources_json     TEXT
);
-- A section template (common/section_templates): its weapon slots in order and utility slots.
DROP TABLE IF EXISTS section_template;
CREATE TABLE section_template (
    key                  TEXT PRIMARY KEY, -- e.g. "CORVETTE_MID_S2PD1"
    ship_size            TEXT,
    slot                 TEXT,             -- `fits_on_slot`: "mid", "bow", …
    component_slots_json TEXT,             -- [{"name": "SMALL_GUN_01", "template": "small_turret"}]
    utility_slots_json   TEXT,             -- {"small": 3, "aux": 1}
    modifiers_json       TEXT,
    resources_json       TEXT
);
-- A component (common/component_templates): utility, weapon or strike craft; its `modifier`
-- block (armor, shields, reactor output as power, speed, …) and, for weapons, the stats the
-- game reads from component_templates/*.csv (damage, cooldown, range, accuracy, tracking, …).
DROP TABLE IF EXISTS component_template;
CREATE TABLE component_template (
    key            TEXT PRIMARY KEY,       -- e.g. "SMALL_MASS_DRIVER_1"
    name           TEXT,
    kind           TEXT NOT NULL,          -- 'utility' | 'weapon' | 'strike_craft'
    size           TEXT,                   -- small, medium, large, aux, …
    component_set  TEXT,                   -- e.g. "power_core", "MASS_DRIVER_1"
    type           TEXT,                   -- a weapon's: instant, missile, point_defence, …
    power          REAL,                   -- negative: drawn, positive: a reactor's output
    tags_json      TEXT,                   -- e.g. ["weapon_type_kinetic", "s_slot"]
    modifiers_json TEXT,
    weapon_json    TEXT,                   -- {"min_damage": 5, "max_damage": 16, "cooldown": 20, …}
    resources_json TEXT
);
-- Starbase levels: how many modules and buildings each holds; cost and upkeep are its ship size's.
DROP TABLE IF EXISTS starbase_level;
CREATE TABLE starbase_level (
    key            TEXT PRIMARY KEY,       -- e.g. "starbase_level_starport"
    ship_size      TEXT,                   -- e.g. "starbase_starport" (ship_size_resource)
    next_level     TEXT,
    module_slots   INTEGER NOT NULL DEFAULT 0,
    building_slots INTEGER NOT NULL DEFAULT 0
);
DROP TABLE IF EXISTS starbase_module_resource;
CREATE TABLE starbase_module_resource (
    key      TEXT NOT NULL,
    kind     TEXT NOT NULL,                -- 'cost' | 'upkeep' | 'produces' (unconditional block)
    resource TEXT NOT NULL,
    amount   REAL NOT NULL,
    PRIMARY KEY (key, kind, resource)
);
DROP TABLE IF EXISTS starbase_building_resource;
CREATE TABLE starbase_building_resource (
    key      TEXT NOT NULL,
    kind     TEXT NOT NULL,
    resource TEXT NOT NULL,
    amount   REAL NOT NULL,
    PRIMARY KEY (key, kind, resource)
);
-- Planet decisions (common/decisions, `owned_planets_only = yes`): cost tiers, conditions and the
-- modifiers their effect adds or removes at its top level (empire dashboard: what-ifs).
DROP TABLE IF EXISTS decision;
CREATE TABLE decision (
    key            TEXT PRIMARY KEY,       -- e.g. "decision_planet_luxuries_boost"
    name           TEXT,
    cost_json      TEXT,                   -- [{"when": <trigger>|null, "cost": {"consumer_goods": 100}}]
    potential_json TEXT,                   -- planet scope; `owner = {…}` unwrapped to the country's
    allow_json     TEXT,
    adds_json      TEXT,                   -- [{"modifier": "planet_luxuries_boost", "days": 3600}], -1 = for good
    removes_json   TEXT,                   -- ["bleak_planet"]
    sort_order     INTEGER NOT NULL DEFAULT 0
);
-- common/strategic_resources: market lots (price per unit = market_price / market_amount, in
-- trade) and the AI's weights (empire dashboard: values in trade, the AI's view of a deal).
DROP TABLE IF EXISTS economic_category;
DROP TABLE IF EXISTS pop_category_automation;
DROP TABLE IF EXISTS strategic_resource;
-- Economic categories (common/economic_categories): what a job's, building's or pop's resources
-- are booked under, and its parent. A `<category>_…_mult` modifier applies to the category and every
-- category below it, an `_add` one to the category alone (the folder's README); empire dashboard:
-- which output bonuses reach a job.
CREATE TABLE economic_category (
    key     TEXT PRIMARY KEY,           -- e.g. "planet_physicists"
    parent  TEXT                        -- e.g. "planet_researchers"; NULL at the top
);
-- What one automated job costs a month, by its stratum (common/pop_categories,
-- `automation_resources.upkeep`; booked under `planet_automated_jobs`, scaled by
-- `planet_automated_jobs_upkeep_mult`). A job's stratum is `job.category`. Empire dashboard: the
-- district automation what-if (automated workforce / 100 × amount).
CREATE TABLE pop_category_automation (
    category TEXT NOT NULL,              -- e.g. "worker", "simple_drone"
    resource TEXT NOT NULL,              -- e.g. "energy"
    amount   REAL NOT NULL,              -- e.g. 4 per automated job a month
    PRIMARY KEY (category, resource)
);
CREATE TABLE strategic_resource (
    key           TEXT PRIMARY KEY,        -- e.g. "energy"
    name          TEXT,
    category      TEXT,                    -- basic / advanced / research / …
    tradable      INTEGER NOT NULL DEFAULT 0,
    market_amount REAL,                    -- NULL: not on the market
    market_price  REAL,
    max           REAL,                    -- base storage
    ai_weight     REAL,                    -- `ai_weight.weight`, conditions left out
    ai_wants      REAL,                    -- `ai_wants.base`, conditions left out
    deficit_trade REAL,                    -- trade a month per unit a colony is short of it
                                           -- (`deficit_trade_conversion_mult`, sign flipped)
    sort_order    INTEGER NOT NULL DEFAULT 0
);
-- AI personalities: how good a deal must be for them (1.0 = equal for both sides).
DROP TABLE IF EXISTS personality;
CREATE TABLE personality (
    key               TEXT PRIMARY KEY,    -- e.g. "peaceful_traders"
    name              TEXT,
    trade_willingness REAL,
    research_agreement_acceptance REAL,  -- added to the acceptance of a research agreement
    commercial_pact_acceptance    REAL   -- … and of a commercial pact
);
-- AI attitudes; trade = 0 refuses every trade deal (OFFER_TRADE_ACCEPTANCE_ATTITUDE).
DROP TABLE IF EXISTS attitude;
CREATE TABLE attitude (
    key   TEXT PRIMARY KEY,                -- e.g. "cordial"
    name  TEXT,
    trade INTEGER NOT NULL DEFAULT 0,
    alliance INTEGER NOT NULL DEFAULT 0,  -- behaviour alliance: pacts' *_ACCEPTANCE_ATTITUDE_ALLIANCE
    coexist  INTEGER NOT NULL DEFAULT 0   -- behaviour coexist: *_ACCEPTANCE_ATTITUDE_COEXIST
);
-- Opinion modifiers, base values (conditional factors left out); e.g. opinion_trade_gift.
DROP TABLE IF EXISTS opinion_modifier;
CREATE TABLE opinion_modifier (
    key          TEXT PRIMARY KEY,
    name         TEXT,
    opinion      REAL,
    accumulative INTEGER NOT NULL DEFAULT 0,
    min          REAL,
    max          REAL,
    decay        REAL                      -- per month
);
-- Zones (district specialisations, 4.x): names for the dashboard, the rest for the planner's
-- District Specializations page (extractor/zones.py; inline scripts expanded).
DROP TABLE IF EXISTS zone_modifier;
DROP TABLE IF EXISTS zone_resource;
DROP TABLE IF EXISTS district_zone_slot;
DROP TABLE IF EXISTS zone_slot;
DROP TABLE IF EXISTS zone;
CREATE TABLE zone (
    key   TEXT PRIMARY KEY,                -- e.g. "zone_research_unity"
    name  TEXT,                            -- e.g. "Archives"
    description        TEXT,               -- <key>_desc
    potential_json     TEXT,               -- `potential` as a condition on the empire (planet tests stay leaves); NULL: none
    unlock_json        TEXT,               -- `unlock` (several AND together), the same way
    tech               TEXT,               -- show_in_tech: the tech whose card lists it
    zone_sets_json     TEXT,               -- e.g. ["urban","habitat_urban"]: the slots that take it (zone_slot.zone_sets_json)
    building_sets_json TEXT,               -- {"include","exclude","buildings","excluded_buildings","triggered":[{"if",…}]}; NULL: none named
    max_buildings      INTEGER,            -- `max_buildings`; NULL: not set (slots then come from zone_building_slots_add)
    sort_order         INTEGER NOT NULL DEFAULT 0
);
-- A zone's effects, one row per modifier key of each modifier block. Jobs are job_<x>_add rows
-- (workforce). per_district: multiplied by the district level (triggered_district_planet_modifier).
CREATE TABLE zone_modifier (
    zone_key       TEXT NOT NULL,
    sort_order     INTEGER NOT NULL,
    scope          TEXT NOT NULL,          -- 'planet' | 'country'
    per_district   INTEGER NOT NULL,       -- 1: per district level
    modifier_key   TEXT NOT NULL,          -- e.g. "job_foundry_add", "planet_housing_add"
    value          REAL NOT NULL,          -- times the block's numeric `mult`s and a script value's default
    planet         TEXT,                   -- 'planet' | 'habitat' | 'ecumenopolis' | 'ring_world'; NULL: any
    condition_json TEXT,                   -- the rest of the block's `potential`, on the empire; NULL: always
    cases_json     TEXT,                   -- [{"if", "value"}]: the value instead when the condition holds (first wins); Void Dwellers' habitat ×1.5
    mult_text      TEXT,                   -- a `mult` that could not be read (e.g. "modifier:mining_district_housing_add")
    PRIMARY KEY (zone_key, sort_order)
);
-- A zone's cost, the regular empire's (unconditional, else first block); nomads' in resource_variant.
CREATE TABLE zone_resource (
    key      TEXT NOT NULL,
    kind     TEXT NOT NULL,
    resource TEXT NOT NULL,
    amount   REAL NOT NULL,
    PRIMARY KEY (key, kind, resource)
);
-- Zone slots (common/zone_slots) and the districts that offer them.
CREATE TABLE zone_slot (
    key            TEXT PRIMARY KEY,       -- e.g. "slot_city_02"
    zone_sets_json TEXT NOT NULL,          -- included_zone_sets
    include_json   TEXT NOT NULL,          -- zones named directly
    exclude_json   TEXT NOT NULL,
    start_zone     TEXT,                   -- placed in a new slot
    potential_json TEXT,
    unlock_json    TEXT,                   -- e.g. an upgraded capital, a tech
    sort_order     INTEGER NOT NULL
);
CREATE TABLE district_zone_slot (
    district_key TEXT NOT NULL,
    slot_key     TEXT NOT NULL,
    sort_order   INTEGER NOT NULL,
    PRIMARY KEY (district_key, slot_key)
);
-- The scripts that build a new empire's capital (planner: starting capital), as an ordered
-- effect list (see extractor/game_start.py). One row per setup effect.
DROP TABLE IF EXISTS game_start_script;
CREATE TABLE game_start_script (
    key          TEXT PRIMARY KEY,         -- "generate_start_buildings_and_districts" | "void_dweller_home_planet_setup"
    effects_json TEXT NOT NULL
);
-- What a tech unlocks, as the game's research card lists it (dashboard and planner tech tooltips).
DROP TABLE IF EXISTS technology_unlock;
CREATE TABLE technology_unlock (
    tech_key   TEXT NOT NULL,
    kind       TEXT NOT NULL,   -- derived from `prerequisites`: building, district, component (a component set), ship (a ship size), army; line: the tech's own `prereqfor_desc` lines, their label prefixed; feature (`feature_flags`)
    item_key   TEXT NOT NULL,   -- the object's key; for an own line its title's loc key
    label      TEXT,            -- the object's name; an own line's title carries its prefix ("Unlocks Megastructure: Dyson Swarm")
    detail     TEXT,            -- an own line's or a feature's description
    sort_order INTEGER NOT NULL, -- per tech: own lines first, then derived ones by kind and name
    condition_json TEXT,         -- a derived object's `show_tech_unlock_if`, a condition on the empire: the card lists it only then; NULL: always
    PRIMARY KEY (tech_key, kind, item_key)
);
-- What researching a tech needs (empire dashboard: techs within reach).
DROP TABLE IF EXISTS technology_requirement;
CREATE TABLE technology_requirement (
    tech_key           TEXT PRIMARY KEY,
    prerequisites_json TEXT NOT NULL,      -- ["tech_sensors_4"]: all researched first
    prerequisites_any_json TEXT NOT NULL DEFAULT '[]', -- [["tech_battleships","tech_stingers"]]: one of each group researched first (OR)
    potential_json     TEXT,               -- normalised trigger: who can get it at all (NULL: anyone)
    is_rare            INTEGER NOT NULL DEFAULT 0,
    is_dangerous       INTEGER NOT NULL DEFAULT 0
);
DROP TABLE IF EXISTS technology_modifier;
DROP TABLE IF EXISTS technology;
CREATE TABLE technology (
    key          TEXT PRIMARY KEY,
    label        TEXT,
    description  TEXT,
    area         TEXT NOT NULL,          -- physics / society / engineering
    category     TEXT,                   -- field key, e.g. "industry"
    tier         INTEGER,
    cost         REAL,                   -- base cost: @tierXcostY resolved; `cost = { factor = … }` takes the factor
    sort_order   INTEGER NOT NULL DEFAULT 0
);
-- The tech's `modifier = { … }` block (permanent effects once researched), @vars resolved.
CREATE TABLE technology_modifier (
    tech_key       TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tech_key, modifier_key),
    FOREIGN KEY (tech_key) REFERENCES technology(key)
);
DROP TABLE IF EXISTS tech_repeatable_modifier;
DROP TABLE IF EXISTS tech_repeatable;
CREATE TABLE tech_repeatable (
    key          TEXT PRIMARY KEY,
    label        TEXT,
    description  TEXT,
    area         TEXT NOT NULL,          -- physics / society / engineering
    area_label   TEXT,                   -- Physics / Society / Engineering
    category     TEXT,                   -- field key, e.g. "industry"
    category_label TEXT,                 -- localised, e.g. "Industry"
    levels       INTEGER,                -- -1 = unlimited
    sort_order   INTEGER NOT NULL DEFAULT 0,
    prerequisites_json     TEXT NOT NULL DEFAULT '[]', -- as technology_requirement: all researched first
    prerequisites_any_json TEXT NOT NULL DEFAULT '[]'  -- one of each group researched first
);
CREATE TABLE tech_repeatable_modifier (
    tech_key       TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tech_key, modifier_key),
    FOREIGN KEY (tech_key) REFERENCES tech_repeatable(key)
);
-- Whitelisted values from common/defines (tradition cost formula, slot limits).
DROP TABLE IF EXISTS game_define;
DROP TABLE IF EXISTS setup_scenario;
CREATE TABLE setup_scenario (
    key           TEXT PRIMARY KEY,        -- the galaxy size, e.g. "medium" (the save's galaxy.template)
    num_stars     REAL,
    defaults_json TEXT                     -- {"num_empires": 9, "num_nomad_empires": 2, …}: save key → default
);
CREATE TABLE game_define (
    key   TEXT PRIMARY KEY,                -- e.g. "TRADITION_COST_TRADITION_EXP"
    value REAL NOT NULL
);

-- Traditions and ascension perks. Conditions are stored as normalised JSON trigger
-- trees (extractor/triggers.py normalize_trigger) that the planner evaluates against an
-- empire profile: {"op":"and"|"or"|"not","args":[…]} | {"leaf":k,"value":v[,"cmp":">"]}.
DROP TABLE IF EXISTS tradition_modifier;
DROP TABLE IF EXISTS tradition_swap;
DROP TABLE IF EXISTS tradition_prereq;
DROP TABLE IF EXISTS tradition;
DROP TABLE IF EXISTS tradition_category_desc;
DROP TABLE IF EXISTS tradition_category;
DROP TABLE IF EXISTS ascension_perk;
CREATE TABLE tradition_category (
    key            TEXT PRIMARY KEY,       -- e.g. "tradition_expansion"
    name           TEXT,
    potential_json TEXT,                   -- who may adopt the tree; NULL = everyone
    required_dlc   TEXT,                   -- FK to dlc.name; top-level DLC gate of potential
    adopt_key      TEXT NOT NULL,          -- FK to tradition.key
    finish_key     TEXT NOT NULL,          -- FK to tradition.key
    sort_order     INTEGER NOT NULL DEFAULT 0,
    color          TEXT,                   -- '#rrggbb', the tree's colour in game (its header's hexagons)
    FOREIGN KEY (required_dlc) REFERENCES dlc(name)
);
-- Per-empire-type description variants (`desc = { trigger text }`), first match wins.
CREATE TABLE tradition_category_desc (
    category_key TEXT NOT NULL,
    trigger_json TEXT,                     -- NULL = unconditional
    description  TEXT,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (category_key, sort_order),
    FOREIGN KEY (category_key) REFERENCES tradition_category(key)
);
CREATE TABLE tradition (
    key            TEXT PRIMARY KEY,       -- e.g. "tr_expansion_colonization_fever"
    category_key   TEXT NOT NULL,
    role           TEXT NOT NULL,          -- adopt / finish / normal
    name           TEXT,
    description    TEXT,                   -- flavour text (loc <key>_delayed)
    possible_json  TEXT,
    unlocks_agenda TEXT,                   -- council_agenda.key (base variant)
    tooltip        TEXT,                   -- custom_tooltip text (effects not expressed as modifiers)
    sort_order     INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (category_key) REFERENCES tradition_category(key)
);
-- Tree edges: tradition_key needs requires_key (has_tradition in its possible).
CREATE TABLE tradition_prereq (
    tradition_key TEXT NOT NULL,
    requires_key  TEXT NOT NULL,
    PRIMARY KEY (tradition_key, requires_key)
);
CREATE TABLE ascension_perk (
    key             TEXT PRIMARY KEY,      -- e.g. "ap_the_flesh_is_weak"
    name            TEXT,
    description     TEXT,                  -- flavour text (loc <key>_desc)
    is_path         INTEGER NOT NULL DEFAULT 0,  -- 1 = from 00_ascension_paths.txt
    potential_json  TEXT,                  -- shown at all
    possible_json   TEXT,                  -- may be picked; its num_ascension_perks bound is
                                           -- the tier, which can differ per empire type
    required_dlc    TEXT,
    tooltip         TEXT,
    sort_order      INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (required_dlc) REFERENCES dlc(name)
);
-- tradition_swap: variant replacing a tradition or ascension perk (owner_key) when its
-- trigger holds; the highest weight wins among several true ones.
CREATE TABLE tradition_swap (
    id              TEXT PRIMARY KEY,      -- "<owner_key>#<n>" (`name` is optional and not unique)
    owner_key       TEXT NOT NULL,         -- tradition.key or ascension_perk.key
    loc_key         TEXT,                  -- the swap's `name`, if any
    name            TEXT,                  -- localised (owner's name when inherit_name / unnamed)
    description     TEXT,                  -- NULL = owner's
    trigger_json    TEXT,
    inherit_effects INTEGER NOT NULL DEFAULT 0,  -- 1 = owner's modifiers apply, not its own
    weight          REAL NOT NULL DEFAULT 1,
    tooltip         TEXT,
    sort_order      INTEGER NOT NULL DEFAULT 0
);
-- Edicts and council agendas; unlocked_by_json lists the traditions/perks their potential/allow
-- ask for (has_(active_)tradition / has_ascension_perk, scripted triggers expanded).
DROP TABLE IF EXISTS edict;
DROP TABLE IF EXISTS council_agenda;
DROP TABLE IF EXISTS policy_option;
DROP TABLE IF EXISTS policy;
DROP TABLE IF EXISTS faction_demand;
DROP TABLE IF EXISTS pop_faction_type;
CREATE TABLE edict (
    key            TEXT PRIMARY KEY,       -- e.g. "map_the_stars"
    name           TEXT,
    description    TEXT,
    category       TEXT,                   -- resources.category: edicts / campaigns / rare_edicts …
    length         INTEGER,                -- days; -1 = perpetual (until cancelled)
    cost_json      TEXT,                   -- {"cost":{"unity":10},"upkeep":{"unity":10}} (before multipliers)
    potential_json TEXT,
    allow_json     TEXT,
    unlocked_by_json TEXT,                 -- ["tr_…","ap_…"]: traditions/perks that unlock it
    prerequisites_json TEXT,               -- ["tech_gene_crops"]: techs it needs
    tooltip        TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0
);
-- Scripted triggers (common/scripted_triggers) without $parameters$, normalised like every
-- *_json trigger, so a reader can look inside `is_dark_consortium_empire = yes`.
DROP TABLE IF EXISTS scripted_trigger;
CREATE TABLE scripted_trigger (
    key          TEXT PRIMARY KEY,
    trigger_json TEXT
);
-- Modifiers: owner_key = key (while enacted) and "<key>#finish" (finish_modifier, a static
-- modifier lasting finish_days after launch) in tradition_modifier.
-- Policies (common/policies) and their options; an option's modifiers are in tradition_modifier
-- under owner_key = the option key.
CREATE TABLE policy (
    key            TEXT PRIMARY KEY,       -- e.g. "diplomatic_stance"
    name           TEXT,
    description    TEXT,
    category       TEXT,                   -- diplomacy / economy / military / …; comma-separated if several (war_philosophy)
    potential_json TEXT,
    allow_json     TEXT,                   -- when it may be changed (e.g. not at war)
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE policy_option (
    key            TEXT PRIMARY KEY,       -- option `name`, e.g. "diplo_stance_belligerent"
    policy_key     TEXT NOT NULL,
    name           TEXT,
    description    TEXT,
    potential_json TEXT,
    valid_json     TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0
);
-- Pop faction types (common/pop_faction_types) and what they demand, including the demands
-- their pop_faction_types/demand_* inline scripts add.
CREATE TABLE pop_faction_type (
    key            TEXT PRIMARY KEY,       -- e.g. "imperialist"
    name           TEXT,
    description    TEXT,
    guiding_ethic  TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE faction_demand (
    faction_key        TEXT NOT NULL,
    sort_order         INTEGER NOT NULL,
    title              TEXT,               -- shown while fulfilled
    unfulfilled_title  TEXT,
    description        TEXT,
    fulfilled_effect   REAL,               -- approval while fulfilled (0.001 = none)
    unfulfilled_effect REAL,
    potential_json     TEXT,               -- when the demand applies (the owner's scope)
    trigger_json       TEXT,               -- fulfilled when true (the owner's scope)
    PRIMARY KEY (faction_key, sort_order)
);
CREATE TABLE council_agenda (
    key            TEXT PRIMARY KEY,       -- e.g. "agenda_superior_colonies(_nomad)"
    name           TEXT,
    description    TEXT,
    cost           REAL,                   -- agenda progress needed to launch
    finish_days    INTEGER,                -- finish_modifier duration
    cooldown_days  INTEGER,                -- until it can be picked again (agenda_cooldown, else the define)
    potential_json TEXT,                   -- shown at all (empire-type variants split here)
    allow_json     TEXT,                   -- selectable
    unlocked_by_json TEXT,                 -- ["tr_…","ap_…"]: traditions/perks that unlock it
    effect_tooltip TEXT,                   -- launch effect text
    sort_order     INTEGER NOT NULL DEFAULT 0
);
-- Modifiers of traditions, ascension perks, swaps, edicts and agendas (owner_key = their
-- key, a tradition_swap.id, or "<agenda>#finish").
-- potential_json is set for triggered_modifier blocks.
CREATE TABLE tradition_modifier (
    owner_key      TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    potential_json TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (owner_key, sort_order)
);
-- Federation types (event-only ones skipped), the perks each level grants, and the laws.
-- unlocked_by_json / excluded_by_json: tradition/swap/perk/ethic/civic keys the type's `allow`
-- asks for outside / inside a NOT (scripted triggers expanded: is_militarist → both ethics).
DROP TABLE IF EXISTS federation_type_perk;
DROP TABLE IF EXISTS federation_perk_modifier;
DROP TABLE IF EXISTS federation_perk;
DROP TABLE IF EXISTS federation_type;
DROP TABLE IF EXISTS federation_law;
DROP TABLE IF EXISTS federation_law_category;
CREATE TABLE federation_type (
    key              TEXT PRIMARY KEY,     -- e.g. "hegemony_federation"
    name             TEXT,
    description      TEXT,
    base_intel       INTEGER,
    potential_json   TEXT,
    allow_json       TEXT,                 -- who may form it
    unlocked_by_json TEXT,                 -- ["tr_…","ethic_…","civic_…"]
    excluded_by_json TEXT,                 -- ["civic_barbaric_despoilers"]
    ai_weight_json   TEXT,                 -- how an AI weighs forming/accepting it (as federation_law)
    sort_order       INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE federation_perk (
    key            TEXT PRIMARY KEY,       -- e.g. "federation_fleet_size_1"
    name           TEXT,
    description    TEXT,                   -- flavour (<key>_desc)
    effect         TEXT,                   -- custom_tooltip + modifier-block description texts
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE federation_type_perk (
    type_key       TEXT NOT NULL,
    level          INTEGER NOT NULL,       -- 1..5
    experience     REAL,                   -- XP to the next level; NULL at the top level
    perk_key       TEXT NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (type_key, sort_order),
    FOREIGN KEY (type_key) REFERENCES federation_type(key),
    FOREIGN KEY (perk_key) REFERENCES federation_perk(key)
);
CREATE TABLE federation_perk_modifier (
    perk_key       TEXT NOT NULL,
    scope          TEXT NOT NULL,          -- members / federation / leader (president) / envoy
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    potential_json TEXT,                   -- *_triggered_modifier blocks
    sort_order     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (perk_key, sort_order),
    FOREIGN KEY (perk_key) REFERENCES federation_perk(key)
);
CREATE TABLE federation_law_category (
    key            TEXT PRIMARY KEY,       -- e.g. "law_category_centralization"
    name           TEXT,
    description    TEXT,
    potential_json TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE federation_law (
    key            TEXT PRIMARY KEY,       -- e.g. "centralization_low"
    category_key   TEXT NOT NULL,
    name           TEXT,
    description    TEXT,
    potential_json TEXT,
    allow_json     TEXT,
    types_json     TEXT,                   -- ["trade_federation"]: only for these types
    required_centralization INTEGER,
    unlocks_centralization INTEGER,        -- centralization laws: the level they raise it to
    cohesion_growth REAL,                  -- per month while enacted
    enact_cohesion REAL,                   -- once, when enacted (on_enact add_cohesion)
    -- how an AI member weighs it in a vote: {base, modifiers: [{factor, add, trigger, label}]},
    -- triggers in the voter's scope with federation./from./ruler. scopes opened (dotted leaves)
    ai_weight_json TEXT,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (category_key) REFERENCES federation_law_category(key)
);
-- Diplomatic actions, for how an AI answers one: the base acceptance, the vote it needs among the
-- actor's federation, `possible` and the scripted `ai_acceptance` (as federation_law.ai_weight_json;
-- the engine adds terms of its own from the defines).
DROP TABLE IF EXISTS diplomatic_action;
CREATE TABLE diplomatic_action (
    key                     TEXT PRIMARY KEY,   -- e.g. "action_invite_to_federation"
    name                    TEXT,               -- ACTION_<KEY>_TITLE, e.g. "Form Research Agreement"
    description             TEXT,               -- ACTION_<KEY>_DESC, else _TYPE_DESC
    ai_acceptance_base      REAL,               -- AI_acceptance_base_value
    requires_alliance_vote  INTEGER,            -- 1/0, NULL when not set
    requires_unanimous_vote INTEGER,
    requires_actor_federation_leader INTEGER,
    possible_json           TEXT,
    ai_acceptance_json      TEXT,
    sort_order              INTEGER NOT NULL DEFAULT 0
);
-- What pacts, rivalries and the federation cost or give a month (`common/diplomacy_economy`):
-- one row per resource; `trigger_json` says when it applies, `free_json` its free cases (the NOR's
-- alternatives, each the [key, value] conditions it names, scopes flattened).
DROP TABLE IF EXISTS diplomacy_upkeep;
CREATE TABLE diplomacy_upkeep (
    key           TEXT NOT NULL,   -- e.g. "research_agreement"
    scope         TEXT NOT NULL,   -- "once" (per country) or "per_relation" (per partner)
    category      TEXT,            -- the budget's economic category, e.g. "research_agreements"
    kind          TEXT NOT NULL,   -- "upkeep" or "produces"
    resource      TEXT NOT NULL,
    amount        REAL NOT NULL,
    trigger_json  TEXT,
    free_json     TEXT,            -- [[["has_federation_perk", "diplomacy_upkeep_1"]], …]; NULL: never free
    sort_order    INTEGER NOT NULL DEFAULT 0
);
-- The engine's game rules (`common/game_rules`), by the triggers each refers to: the planner shows
-- a hand-written note on a rule only while the rule still exists and still uses its trigger.
DROP TABLE IF EXISTS game_rule;
CREATE TABLE game_rule (
    key        TEXT PRIMARY KEY,   -- e.g. "can_excavate_outside_borders"
    uses_json  TEXT NOT NULL       -- every key used in it, sorted (["has_research_agreement", …])
);
-- Galactic Community resolutions by category and group (the dashboard names them; a
-- resolution's effects are the static_modifier of the same key), and the names of subject
-- agreement terms, term values and presets (the save stores keys only).
DROP TABLE IF EXISTS resolution;
DROP TABLE IF EXISTS resolution_category;
DROP TABLE IF EXISTS resolution_group;
DROP TABLE IF EXISTS specialist_perk;
DROP TABLE IF EXISTS specialist_level;
DROP TABLE IF EXISTS specialist_type;
DROP TABLE IF EXISTS agreement_term_value;
DROP TABLE IF EXISTS agreement_term;
DROP TABLE IF EXISTS agreement_preset;
CREATE TABLE resolution_group (
    key        TEXT PRIMARY KEY,           -- e.g. "commerce_industry"
    name       TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE resolution_category (
    key        TEXT PRIMARY KEY,           -- e.g. "resolution_category_commerce"
    group_key  TEXT,
    name       TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE resolution (
    key            TEXT PRIMARY KEY,       -- e.g. "resolution_mutualdefense_the_readied_shield"
    category_key   TEXT,                   -- NULL: no category lists it (event-only)
    name           TEXT,
    description    TEXT,
    level          INTEGER,
    target         INTEGER NOT NULL DEFAULT 0, -- 1: names a target country
    influence_cost REAL,
    repeal         INTEGER NOT NULL DEFAULT 0, -- 1: fire_and_forget — repeals one in force, never stays
    potential_json TEXT,                   -- offered at all (normalized trigger, proposer's scope)
    allow_json     TEXT,                   -- proposable: the tier below in force, none of it active
    valid_target_json TEXT,                -- target = 1: which empire it may name (target's scope)
    ai_weight_json TEXT,                   -- {"base":7,"modifiers":[{"factor":2,"add":null,"trigger":…}]}: an AI's vote
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE agreement_term (
    key        TEXT PRIMARY KEY,           -- e.g. "subject_integration"
    name       TEXT,                       -- "Subject Integration"
    term_type  TEXT,                       -- discrete, discrete_number, resource, specialist_type
    hidden     INTEGER NOT NULL DEFAULT 0, -- 1: not on the negotiation screen
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE agreement_term_value (
    key        TEXT PRIMARY KEY,           -- e.g. "subject_can_not_be_integrated"
    term_key   TEXT,
    name       TEXT,                       -- "Integration Prohibited"
    sort_order INTEGER NOT NULL DEFAULT 0
);
-- Subject specialisations (`common/specialist_subject_types`, `…_perks`): each type's levels, the
-- experience to the next one and the perks it brings — the empire dashboard's subjects tab.
CREATE TABLE specialist_type (
    key             TEXT PRIMARY KEY,      -- e.g. "specialist_bulwark"
    name            TEXT,                  -- "Bulwark"
    preferred_ethic TEXT,                  -- "ethic_militarist": converts faster
    sort_order      INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE specialist_level (
    type_key   TEXT NOT NULL,
    level      INTEGER NOT NULL,           -- 1, 2, 3
    xp_next    REAL,                       -- experience needed for the next level; NULL at the top
    perks_json TEXT,                       -- ["bulwark_1_modifier", …]
    PRIMARY KEY (type_key, level)
);
CREATE TABLE specialist_perk (
    key            TEXT PRIMARY KEY,       -- e.g. "bulwark_1_overlord_modifier"
    name           TEXT,                   -- "Bulwark Advisory"
    description    TEXT,                   -- `<key>_desc`, when the localisation has one
    main_perk      INTEGER NOT NULL DEFAULT 0,
    subject_json   TEXT,                   -- subject_modifier: {"ship_armor_hardening_add": 0.05}
    overlord_json  TEXT,                   -- overlord_modifier (and overlord_relay_network_modifier)
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE agreement_preset (
    key        TEXT PRIMARY KEY,           -- e.g. "preset_protectorate"
    name       TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0
);
-- The Shroud: patrons (cardinal and diagonal positions on the circle of radius 1), the accords and
-- covenant each offers, which callings and deeds each draws from, and the callings' tiers and the
-- deeds with their attunement towards the patron. Saves name all of them by key.
DROP TABLE IF EXISTS patron_accord_modifier;
DROP TABLE IF EXISTS patron_accord;
DROP TABLE IF EXISTS patron_calling_of;
DROP TABLE IF EXISTS patron_deed_of;
DROP TABLE IF EXISTS patron;
DROP TABLE IF EXISTS calling_tier;
DROP TABLE IF EXISTS calling;
DROP TABLE IF EXISTS deed;
CREATE TABLE patron (
    key           TEXT PRIMARY KEY,        -- e.g. "the_composer_of_strands"
    name          TEXT,                    -- "Composer of Strands"
    category      TEXT,                    -- major_patron, minor_patron, great_patron
    x             REAL,                    -- position on the Shroud plane
    y             REAL,
    color         TEXT,                    -- '#rrggbb'
    covenant      TEXT,
    covenant_desc TEXT,
    sort_order    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE patron_accord (
    patron_key     TEXT NOT NULL,
    kind           TEXT NOT NULL,          -- passive, active
    key            TEXT NOT NULL,          -- e.g. "ACCORD_LIFE"
    name           TEXT,                   -- "Growth"
    description    TEXT,                   -- an active one's effect, its custom_tooltip texts
    cost_json      TEXT,                   -- an active one's activation cost: {"sr_zro": 150}
    cooldown       INTEGER,                -- days between activations
    first_cooldown INTEGER,                -- days before the first, after the covenant
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE patron_accord_modifier (
    accord_key     TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE patron_calling_of (
    patron_key  TEXT NOT NULL,
    calling_key TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE patron_deed_of (
    patron_key TEXT NOT NULL,
    deed_key   TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE calling (
    key         TEXT PRIMARY KEY,          -- e.g. "calling_establish_colony"
    name        TEXT,                      -- "Calling of Flight"
    description TEXT,
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE calling_tier (
    calling_key  TEXT NOT NULL,
    tier         INTEGER NOT NULL,
    attunement   REAL,                     -- the reward towards the patron
    trigger_desc TEXT,                     -- what completes it, where the calling has a text
    counter      TEXT,                     -- the patron objective it counts: po_establish_colony
    counter_max  INTEGER,                  -- how many it needs
    requirement  TEXT                      -- the counter's text: "Establish a Research Agreement."
);
CREATE TABLE deed (
    key         TEXT PRIMARY KEY,          -- e.g. "deed_host_new_species"
    name        TEXT,                      -- "Hosting"
    description TEXT,
    attunement  REAL,                      -- towards its patron (+), away for the opposite (−)
    counter     TEXT,                      -- the patron objective it counts: po_claim_system
    requirement TEXT,                      -- the counter's text: "Claim a System."
    sort_order  INTEGER NOT NULL DEFAULT 0
);
-- Ambitions (the game's keys say "crisis"): the paths an ascension perk starts
-- (`activate_crisis_progression`), their levels in order with the currency each needs, the
-- requirements as the game words them and the menace perks granted, and the objectives that earn
-- the currency. For the dashboard, which reads a country's path and level from saves by key.
DROP TABLE IF EXISTS ideology_building;
DROP TABLE IF EXISTS ideology_concept;
DROP TABLE IF EXISTS tenet_unlock;
DROP TABLE IF EXISTS tenet_council_bypass;
DROP TABLE IF EXISTS tenet_tier_modifier;
DROP TABLE IF EXISTS tenet_tier;
DROP TABLE IF EXISTS tenet_swap;
DROP TABLE IF EXISTS tenet;
DROP TABLE IF EXISTS ideology_strength_source;
DROP TABLE IF EXISTS ideology_modifier;
DROP TABLE IF EXISTS ideology_strength_level;
DROP TABLE IF EXISTS ideology;
DROP TABLE IF EXISTS crisis_path_level;
DROP TABLE IF EXISTS crisis_path_objective;
DROP TABLE IF EXISTS crisis_path_perk;
DROP TABLE IF EXISTS crisis_path;
DROP TABLE IF EXISTS crisis_level_perk;
DROP TABLE IF EXISTS crisis_level;
DROP TABLE IF EXISTS crisis_objective;
DROP TABLE IF EXISTS menace_perk_modifier;
DROP TABLE IF EXISTS menace_perk;
DROP TABLE IF EXISTS specimen_resource;
DROP TABLE IF EXISTS specimen_modifier;
DROP TABLE IF EXISTS specimen;
CREATE TABLE crisis_path (
    key         TEXT PRIMARY KEY,          -- e.g. "nemesis_path"
    currency    TEXT,                      -- the resource earned: menace, integrity, feral_insight, …
    name        TEXT,                      -- "Galactic Nemesis"
    description TEXT,
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE crisis_path_perk (
    path_key TEXT NOT NULL,
    perk_key TEXT NOT NULL                 -- the ascension perk that starts it, e.g. "ap_become_the_crisis"
);
CREATE TABLE crisis_path_level (
    path_key   TEXT NOT NULL,
    level_key  TEXT NOT NULL,              -- crisis_level.key
    level      INTEGER NOT NULL,           -- 1-based, the order they unlock in
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE crisis_path_objective (
    path_key      TEXT NOT NULL,
    objective_key TEXT NOT NULL,           -- crisis_objective.key
    sort_order    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE crisis_level (
    key               TEXT PRIMARY KEY,    -- e.g. "crisis_level_2"
    name              TEXT,                -- "Concern"
    required_currency REAL,                -- the path's currency needed
    requirements_json TEXT NOT NULL,       -- ["Has completed the first … Special Project"]: the allow's tooltips
    allow_json        TEXT,                -- `allow`, normalised; NULL = none
    sort_order        INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE crisis_level_perk (
    level_key  TEXT NOT NULL,
    perk_key   TEXT NOT NULL,              -- menace_perk.key
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE crisis_objective (
    key            TEXT PRIMARY KEY,       -- e.g. "crisobj_destroy_empires"
    name           TEXT,
    description    TEXT,
    reward_json    TEXT NOT NULL,          -- steps in file order: [{"op":"base","value":700},
                                           -- {"op":"subtract","by":"count_playable_country","mult":25},
                                           -- {"op":"round_to","value":50},{"op":"min","value":100}]
    recurring      INTEGER NOT NULL DEFAULT 0, -- 0/1: paid again each time (yearly, monthly)
    potential_json TEXT,                   -- who may pursue it (country scope); NULL = everyone
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE menace_perk (
    key         TEXT PRIMARY KEY,          -- e.g. "menp_crisis_corvette"
    name        TEXT,
    description TEXT,
    sort_order  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE menace_perk_modifier (
    perk_key       TEXT NOT NULL,
    scope          TEXT NOT NULL,          -- country, federation
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    sort_order     INTEGER NOT NULL DEFAULT 0
);
-- Grand Archive specimens (common/specimens). Their modifiers apply while the specimen is in an
-- active exhibit, each × its category's value:<category>_specimens_modifiers_mult (1 + the
-- category's and the general specimens_produces_mult); resources likewise.
CREATE TABLE specimen (
    key        TEXT PRIMARY KEY,           -- e.g. "acidic_spores"
    name       TEXT,                       -- "Acidic Spores"
    category   TEXT,                       -- aesthetic_wonder, historical_item, xeno_geology
    rarity     TEXT,                       -- common, rare, epic, exceptional
    tradable   INTEGER NOT NULL DEFAULT 1, -- 0: is_tradable = no
    sellable   INTEGER NOT NULL DEFAULT 1, -- 0: is_sellable = no
    icon       TEXT,                       -- GFX_specimen_*
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE specimen_modifier (
    specimen_key   TEXT NOT NULL,
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    condition      TEXT,                   -- the block's potential, as precursor_relic_modifier's
    sort_order     INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (specimen_key) REFERENCES specimen(key)
);
CREATE TABLE specimen_resource (
    specimen_key TEXT NOT NULL,
    resource     TEXT NOT NULL,            -- produced a month, e.g. unity
    amount       REAL NOT NULL,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (specimen_key) REFERENCES specimen(key)
);
-- Ideologies (4.6, common/ideologies): one type per ethic (xenophobe twice, picked by the
-- empire's secondary ethic), what adopting one gives at each strength level, where Ideological
-- Strength comes from, and the tenets codified for it. Which strength level opens which tenet
-- slot is engine logic, in no file.
CREATE TABLE ideology (
    key                     TEXT PRIMARY KEY,  -- e.g. "xenophobe_militarist"
    ethic                   TEXT,              -- "ethic_xenophobe" (the file names the fanatic one)
    secondary_ethic         TEXT,              -- xenophobe variants: the ethic that favours this one
    opposed_secondary_ethic TEXT,              -- … and the one that rules it out
    faction                 TEXT,              -- pop faction type that represents it: "supremacist"
    faction_name            TEXT,              -- "Supremacist Faction"
    reach                   TEXT,              -- ideology_reach_type key: default_reach, militarist_reach
    type_name               TEXT,              -- what the game calls it: "Ideology", "Religion"
    sort_order              INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE ideology_strength_level (
    ideology_key TEXT NOT NULL,
    level        INTEGER NOT NULL,             -- 0-based, as the trigger adopted_ideology_level
    start_value  REAL,
    end_value    REAL,                         -- 250, 500, 750, 1000
    FOREIGN KEY (ideology_key) REFERENCES ideology(key)
);
CREATE TABLE ideology_modifier (
    ideology_key   TEXT NOT NULL,
    scope          TEXT NOT NULL,              -- country (the adopter), system (in its reach), pop_group (followers)
    level          INTEGER,                    -- strength level the block is gated on; NULL = any
    header         TEXT,                       -- the tooltip header it shows under: "Inside Reach:"
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    scaled_by      TEXT,                       -- `mult` the running game knows: "value:adopted_ideology_ethic_attraction"
    potential_json TEXT,                       -- the block's potential, normalised
    sort_order     INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (ideology_key) REFERENCES ideology(key)
);
CREATE TABLE ideology_strength_source (
    category       TEXT,                       -- "From Galactic Strength", …; NULL = outside the categories
    label          TEXT,                       -- "Base Galactic Strength"
    op             TEXT,                       -- add, subtract, mult, set
    value          REAL,                       -- NULL when only the running game knows it
    value_ref      TEXT,                       -- then what it is: "value:advocate_bonus"
    condition_json TEXT,                       -- when it counts (country scope), normalised
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE tenet (
    key            TEXT PRIMARY KEY,           -- e.g. "tenet_idolism"
    name           TEXT,
    description    TEXT,
    ethics_json    TEXT NOT NULL,              -- ["ethic_authoritarian"]; [] = any ideology
    priority       TEXT NOT NULL,              -- high (always offered), default, low (only when nothing else is)
    source_civic   TEXT,                       -- the origin or civic it comes from
    potential_json TEXT,                       -- who may get it (country scope), normalised
    first_tier     INTEGER,
    unlock_text    TEXT,                       -- on_unlock's tooltips
    lock_text      TEXT,                       -- on_lock's
    sort_order     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE tenet_swap (
    tenet_key    TEXT NOT NULL,
    trigger_json TEXT,                         -- e.g. is_hive_empire = yes
    name         TEXT,                         -- NULL = the tenet's own
    description  TEXT,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (tenet_key) REFERENCES tenet(key)
);
CREATE TABLE tenet_tier (
    tenet_key   TEXT NOT NULL,
    tier        INTEGER NOT NULL,              -- Intensity, 1-3
    effect_text TEXT,                          -- the tier's custom tooltips (effects not written as modifiers)
    FOREIGN KEY (tenet_key) REFERENCES tenet(key)
);
CREATE TABLE tenet_tier_modifier (
    tenet_key      TEXT NOT NULL,
    tier           INTEGER NOT NULL,
    scope          TEXT NOT NULL,              -- country, colony, system, pop_group, leader
    modifier_key   TEXT NOT NULL,
    modifier_value REAL NOT NULL,
    potential_json TEXT,                       -- who it applies to (e.g. is_gestalt = no)
    possible_json  TEXT,                       -- shown always, active only while this holds
    sort_order     INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (tenet_key) REFERENCES tenet(key)
);
CREATE TABLE tenet_unlock (
    tenet_key  TEXT NOT NULL,
    tier       INTEGER,                        -- NULL = on codifying it; else from that tier
    kind       TEXT NOT NULL,                  -- edict, policy, agenda, decision, … (the loc link's type)
    target_key TEXT NOT NULL,                  -- e.g. "broadcasting_authoritarian"
    sort_order INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (tenet_key) REFERENCES tenet(key)
);
CREATE TABLE tenet_council_bypass (
    tenet_key    TEXT NOT NULL,                -- while active, this leader class of this ethic
    leader_class TEXT,                         -- may occupy any non-enclave council position
    ethic        TEXT,                         -- (game rule can_leader_bypass_councilor_conditions)
    FOREIGN KEY (tenet_key) REFERENCES tenet(key)
);
CREATE TABLE ideology_concept (
    key        TEXT PRIMARY KEY,               -- e.g. "concept_ideological_strength_sources"
    name       TEXT,
    text       TEXT,                           -- its tooltip, @variables filled in
    sort_order INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE ideology_building (
    building_key   TEXT NOT NULL,              -- building.key, e.g. "building_ideological_church"
    potential_json TEXT,                       -- its potential, which tests the owner's ideology
    sort_order     INTEGER NOT NULL DEFAULT 0
);
"""
