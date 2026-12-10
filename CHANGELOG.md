# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `astral_action`: each astral action's cost (scaled costs as their formula's parameters,
  conditional costs with their variable check), the completed astral rifts it needs
  (`unlock_threshold`), cooldown, uses and upgrade, `potential` and `allow`, in the game window's
  order. `astral_rift`: every astral rift type with its name, whether it is rolled at random or
  excluded for nomads, and the relic it can give. For the empire dashboard's astral tab.

### Fixed

- `relic` and its modifier tables hold every relic: `common/relics/grand_archive_relics.txt` was
  never read, so 21 relics (the Entangled Relay, the Modularium, the celestial charts, …) were
  missing (47 → 68 in 4.6.2).

## [0.2.1] - 2026-12-09

### Fixed

- `diplomatic_action.description` of `action_form_research_agreement` is back (NULL in 0.2.0). A
  scripted text that shows nothing unless one of its cases matches (`default = EMPTY_STRING`,
  4.6.2's `[Actor.GetNomadResearchAgreementExcavationText]`) now reads as it does for every
  empire it does not match, instead of making the whole text unreadable as scoped.

## [0.2.0] - 2026-12-09

### Changed

- `sql/stellaris.sql` is extracted from the public Stellaris 4.6.2 (Corona Borealis v4.6.2,
  9281): the Magma Conduit district and the volcanic exotic-gas zone, the tenet Expanding the
  Dialectic and its unlocks, the surplus policy, the Sovereign and Khan civics without a civic
  point, the authorities' egalitarian bans that the tenet opens. One loss:
  `diplomatic_action.description` of `action_form_research_agreement` is NULL, because 4.6.2's
  text names a scope (the nomad dig-site sentence) and scoped texts are not extracted.

## [0.1.33] - 2026-12-09

### Added

- Shroud: what an active accord does (the game's tooltip text), its Zro cost and its cooldowns
  (`patron_accord.description`, `cost_json`, `cooldown`, `first_cooldown`); per calling tier the
  patron objective it counts, how many, and the game's text for it (`calling_tier.counter`,
  `counter_max`, `requirement`: "Establish a Research Agreement.").
  Deeds too: the objective each counts and its text (`deed.counter`, `requirement`, "Claim a
  System.").
- `modifier_label.percent`: whether the game shows a modifier as a % (common/scripted_modifiers'
  `percentage`, 1 or 0; NULL for the engine's own modifiers, which declare nothing).

## [0.1.32] - 2026-12-08

### Added

- `description_ref`: the names a civic's or origin's effect text shows (concepts, traits,
  buildings, technologies, jobs), each with the game's tooltip for it and the game object it
  stands for (`object`; "Industrial Jobs" names Metallurgists and Artisans).
  Council seats' effects and descriptions, edicts', agendas' and buildings' descriptions too.
- Planet classes: `description`, and `planet_class_modifier` (what a colony there gets);
  `terraform_link` (common/terraform: from, to, condition, potential, duration, base energy
  cost); `planet_class_source` (the decisions and megastructures that create a planet of a class
  or convert one, through scripted effects too: the Habitat Central Complex's habitat).
- `prescripted_empire.ship_size`: a nomad empire's arkship type (`science_arkship_tier_1`).
- `job_auto_trait`: each job's preferred traits for auto-modding, and `trait.auto_mod`: which
  traits auto-mod (Adaptive Frames turns into Power Drills on a miner, …).
- `trait.name`: the trait's name in the game ("Adaptive Frames", not `trait_auto_mod_robotic`).

### Fixed

- Effect texts no longer turn the icon in front of a name into words: "Additional Starting
  Technologies: Engineering Research Powered Exoskeletons" reads "… Powered Exoskeletons", and
  Mechanist's "Jobs Robotic Produces Robot Pops" reads "Robot Pops".
- An indented line is folded into the line above only when that line heads it (ends in ":", or
  is a label like "Mechanical Pops"): Mechanist's "Robot Pops: 800, Mechanical Trait: Adaptive
  Frames" is two lines again, and "Gain access to the Cybernetics tradition tree., Requires an
  available Tradition slot" (four ascension perks) too.
- Texts that name a pop category with a scope command (`[pop_cat_worker.GetNamePlural]`, 4.6's
  `$WORKERS_NO_ICON$`) lost the name: "Job Efficiency for" (Egalitarian's, Authoritarian's) now
  reads "Job Efficiency for Specialists" / "… Workers", and ~400 modifier labels, tooltips and
  descriptions get back their "Workers", "Elites", "Menial Drones" and so on.

## [0.1.31] - 2026-12-05

### Added

- `diplomacy_upkeep`: what each pact, rivalry and envoy task costs or gives a month, with the
  condition under which it is free (`common/diplomacy_economy`).
- `game_rule`: the game rules and the triggers each refers to, so the planner can tell when a
  rule it explains changes (a nomad's right to dig in a research partner's space).
- `diplomatic_action.description`, and the defines for a research agreement's research speed and
  a commercial pact's trade share.

### Fixed

- `diplomatic_action.name` was empty for 70 of 72 actions: it now reads the game's
  `ACTION_<KEY>_TITLE`. The association actions are named in `action_timer` too.
- `authority_requirement` keeps the egalitarian bans of oligarchic, dictatorial, imperial and
  corporate on 4.6.2, which moved them into an `OR` that the tenet Expanding the Dialectic opens
  (with Shared Burdens or Worker Cooperative). On the 4.6.2 beta 9 of 24 rows were lost; the rules
  read are those at empire creation, when no empire has the tenet.

## [0.1.30] - 2026-12-01

### Changed

- Game data for 4.6.1 "Corona Borealis" (the dump's `game_version` is `v4.6.1 (25d2)`): Deep Sleep
  (its decision, the Cryo-Pods' energy cost to clear), Shroud attunement for the Willpower civics,
  the knight's stability, Laterality's specialist output, a bio-ship cost for the Galactic Halls,
  leader recruitment weight on species traits (`leader_species_weight_mult`).
- `technology_unlock`: 4.6.1 names the bio component sets after the regular ones, so a bio drive
  reads "FTL Components" like the regular drive instead of "Imprinted Breach Point Memories", and
  the bio sensors are left out, their "Sensors" being part of the tech's own "Gravitic Sensors"
  line. Whether the game's research card shows them this way is not checked yet.

### Fixed

- `faction_demand` had lost demands since 4.6.0. The nine ethic factions now take theirs from
  `pop_faction_types/demands/<faction>`, which pulls in the shared ruler, council and Stately
  Acclaim demands and the Galactic Community outraged/pleased ones. Those nested scripts are now
  followed, as is the short form `inline_script = …/custodian`. Each ethic faction gains its 7
  shared demands, Traditionalists their 4 Consecration ones; Manifesti, the Cybernetic Creeds and
  the Fire Cult gain their Custodian ones (the Creeds and the Cult also Consecration).
- `pop_faction_type` had never held the 21 secret societies (The Curtain, The Grand Dance, The
  Masquerade, one type per ethic, e.g. `the_curtain_xenophobe`): `00_secret_societies.txt` defines
  them through top-level inline scripts, which are now expanded. Their name and description come
  from `swappable_data`'s default. 413 demands with them.

## [0.1.29] - 2026-11-29

### Added

- How an AI weighs federations, for the empire dashboard's federation tab: `federation_law` gains
  `ai_weight_json` (each modifier with its tooltip `label`), `enact_cohesion` (the one-off cohesion
  cost) and `unlocks_centralization`; `federation_type` gains `ai_weight_json`; the new
  `diplomatic_action` table holds every action's base acceptance, vote rules, `possible` and
  scripted `ai_acceptance`. The federation vote and acceptance defines (`FEDERATION_LAW_*`,
  `FEDERATION_ACCEPTANCE_*`, `RELATIVE_POWER_*`, `FEDERATION_COHESION_TO_XP`, `FEDERATION_ENVOY_BASE_EFFECT`, …) go into
  `game_define`.
- `ai_weight_json` (resolutions too) reads a modifier's `subtract = N` as `add = -N`; it was
  taken for a condition before (none of the resolutions has one).
- Zones (district specialisations) in full, for the planner's District Specializations page: `zone`
  gains description, potential, unlock, tech, zone sets, building sets and building cap;
  `zone_modifier` holds their jobs and other effects per planet kind and empire kind (Void Dwellers'
  habitat ×1.5 as a case), `zone_resource` their cost, `zone_slot` and `district_zone_slot` which
  district takes which zones.
- `outcome` rows of kind `event`: every choice event (visible, two or more options) with what each
  option does, keyed by event id — for the event a save has open.
- `outcome` rows of kind `event` also for every event fired with a delay (`days` or `random`), hidden
  ones included: what a save's scheduled events (`delayed_event`) will do.
- An event's options carry `n`, the indices of the `option` blocks they stand for, where alike options
  were merged: how a save's choice history names an option.
- Outcome trees name the traits `modify_species` adds and removes, a random trait by tag
  (`add_random_trait_by_tag`: the Growth Splinter's Genetic Entertainment) and opinion changes.
- Outcome trees name what changes in the world: buildings, districts, zones, traditions, ethics,
  civics and government, removed modifiers, deposits and traits, a planet or ship changing hands,
  armies, a new empire, hostility, trust, planet size, killed pops, contact. A pre-FTL world's setup
  adds no buildings to the tree. New pops carry their number (`size`, else the game's
  `POP_BULK_UNIT_SIZE`) and whose species they are; a change of owner says whether a planet or ship
  changes hands and to whom, as written.
- `relic`, `relic_modifier`, `relic_active_modifier`, `relic_passive_text`: every relic, not only a
  precursor's, with its passive and triumph effects.

### Fixed

- A choice event's row follows its one-option follow-up windows instead of naming them: C.A.R.E.'s
  options showed only "→ The C.A.R.E Interactive Interface", not the special project, influence or
  hostile planet behind it. A further choice event stays a reference to its own row.
- Text cleanup no longer drops a word repeated across a sentence ("Very well. We'll see…" read
  "Very We'll see…", "This... this is unforgivable." lost "This..."): 286 texts.
- Leveled leader traits (`leader_trait_expertise_computing_2`) have names: the base trait's with
  its tier ("Expertise: Computing II"), in `leader_trait` and in outcome trees; option names
  written as `name = { text = … }` are read; `random_common` reads "a random common trait".
- Outcome trees no longer count effects a `tooltip = { … }` only shows (the Alien Box's trait twice,
  the nanite swarm's modifier twice), and an `else_if` without a `limit` ends its chain as an
  `else` instead of leaving "otherwise: nothing".

## [0.1.28] - 2026-11-28

### Added

- `resource_variant`: every conditional cost, upkeep and output block of buildings, districts,
  ship sizes and starbase parts with its condition, so a reader can give each empire its own cost
  (a nomad's Augmentation Center: 80 rare crystals, not 800 minerals; bio ships, wilderness,
  megacorp surcharges).
- `technology_unlock.condition_json`: the empires a research card lists a building, district or
  component for (`show_tech_unlock_if`: Planetary Power Grid's Chloroplastic Cyst is the
  wilderness empire's Energy Nexus).
- `building.potential_json` for every building, and `situation_stage_flag`: the country flags a
  situation stage sets — how an empire gets a building such as the Augmentation Center.
- `tenet_council_bypass`: the tenets that let one leader class of one ethic take any non-enclave
  council position (Sacred Counsel, Chain of Command, Rationality), from the game rule
  `can_leader_bypass_councilor_conditions`.
- `situation_block`: what stops a situation, from each `monthly_progress` modifier with
  `mult = 0` or `factor = 0`: its text and conditions, `owner` blocks followed, a colony scope
  holding only building checks as `owns_building`, `num_buildings` as a leaf with its building
  (47 on 4.6.0 and 4.6.1: an ascension's Genomic Research Facility, Augmentation Center, Identity Complex,
  Gene Tailoring, Psi Corps, Great Awakening, Chamber of Silence).

### Fixed

- Windows: progress and SQL on stdout/stderr are written as UTF-8. A redirected stream used the
  code page (cp1252), and the first `→` in the progress ended the extraction with a
  `UnicodeEncodeError` (the dashboard 0.2.1, a player's report).
- With `--mod`, a mod's localisation no longer beats the game's outside `replace/`: a mod's own
  files sort after the game's, and of one key's texts the highest version wins (before: the
  lowest). Sort Those Buildings' fallback names ("building_energy_nexus Placeholder") had
  replaced 10 vanilla building names, Energy Nexus and Mineral Purification Hubs among them.
  The unmodded dump is unchanged.
- `modifier_label.positive_is_good`: lower is better for every cooldown, empire size, amenities
  usage, border friction and maximum market price increase key. 13 keys were coloured the wrong
  way, among them Council Agenda Cooldown, Border Friction, Maximum Market Price Increase and
  the ideologies' Empire Size from System.
- `faction_demand`: a condition wrapped in `owner? = { … }` is read as the owner's conditions.
  It used to be an opaque `owner` scope, which affected 122 of 340 demands on 4.6.1, many of
  them on 4.6.0 too (the technologist's research restrictions, among others). An owner block
  beside the faction's own conditions, or inside an `OR`, is now followed in place too, so no
  demand keeps an opaque `owner` (22 more, among them all 18 Cybernetic Creed demands).
- `deposit.clear_time`: a `time` given as a scripted variable is resolved. 4.6.1's Deprecated
  Cryo-Pods (360 days) read as NULL.

## [0.1.27] - 2026-11-26

### Added

- `outcome` effects: `d`, every condition as written, whatever its scope, for display only —
  each `if` branch's `limit` (planet and ship conditions were dropped: Living Metal Marvel's
  `has_deposit_for` read as depending on your empire), weighted random branches and event
  options. A scope block opens as `scope.test` (`leader.has_trait`) instead of staying opaque; in
  a ship's event the owner and controller are our empire. `c` is unchanged.
- `prescripted_name`: the `common/species_names` keys — name, plural, home planet and home
  system (`SPEC_Backatta_system` is "Ba Grax", so `AofB` reads "Authority of Ba Grax"); 2006 rows
  on 4.6.0.

## [0.1.26] - 2026-11-24

### Added

- Ideologies (4.6, `extractor/ideologies.py`): `ideology` (one per ethic, xenophobe twice by
  secondary ethic, with faction and reach), `ideology_strength_level` (0…3, ending at
  250/500/750/1000), `ideology_modifier` (what adopting gives per strength level, inside the reach
  and to followers), `ideology_strength_source` (the `monthly_increase` sources by category),
  `ideology_concept` (the game's concept tooltips, numbers filled), `tenet` with `tenet_swap`
  (hive and machine variants), `tenet_tier` / `tenet_tier_modifier` (Intensity 1–3) and
  `tenet_unlock` (the edicts, policies and agendas a tenet's tooltips link), and
  `ideology_building`. Which strength level opens which tenet slot is engine logic, in no file.
- `game_define`: the tenet defines, and a block define with several entries also as `<KEY>_<n>`
  (`TENET_AMENDMENT_INFLUENCE_COST_1` … `_3`).

### Fixed

- `crisis_path`: Force of Will has a name and description (its ascension perk's; the path has no
  `<currency>_crisis_description_title`).
- A three-part concept link (`['policy:trade_policy:trade_policy_knowledge_exchange']`,
  `['diplomatic_stance:diplo_stance_animosity']`) resolves to its last part: Enmity's finisher
  read "Unlocks the $diplomatic_stance:diplo_stance_animosity$ Diplomatic Stance".

## [0.1.25] - 2026-11-23

### Added

- Game data for 4.6.0 "Corona Borealis" and Willpower: absolute ethics, the new civics and origins,
  Galactic Halls, ideological buildings and beacons, the Cultural Envoy, the Doctrinal Proxy.
- `ethic.absolute_variant`: the absolute form of a regular or fanatic ethic (4.6). Absolute ethics
  cost 3 and sit at the ends of the axis: `category_value` is now 0…6 (4.5: 0…4).
- Willpower's release date.
- `building_job`: the Culture Worker slots of monuments, memorials and ideological buildings
  (4.6: +100/200/300, ideological +200/400/600). Their job script takes `COUNT` instead of
  `AMOUNT`, and the ideological buildings name it inside a shared body script, which is now
  followed one level.

### Fixed

- Policy restrictions written with ethic scripted triggers are read: 4.6 writes
  `is_pacifist = no` or `NOR = { is_fanatic_xenophobe = yes }` instead of `has_ethic`, which had
  cut the table from 21 rows to 2. Restrictions written that way in 4.5 come back too (the
  refugee and first-contact policies, purge and AI policy options).
- Civics and origins gated by a scripted DLC trigger (`has_force_of_will_dlc = yes`) carry their DLC:
  Willpower, Nomads, The Machine Age, Shadows of the Shroud and others read as base game.

## [0.1.24] - 2026-11-23

### Added

- `contract.offer_techs_json`: the techs a contract needs before the game offers it, read from
  `potential_operator` as groups of which any one tech will do (Clear Blockers needs Planetary
  Engineering, Deep Scan any arkship or sensor tech).

## [0.1.23] - 2026-11-21

### Added

- `specimen`, `specimen_modifier`, `specimen_resource`: the Grand Archive's 258 specimens with
  category, rarity, whether they can be traded or sold, the modifiers they give while exhibited
  (each block's `potential` as `condition`) and the resources they produce.

### Fixed

- Localisation values with quotes inside them were cut at the first one: 1519 texts in 4.5.4, among
  them descriptions of techs, edicts and modifiers (`An accelerated plume of neutron radiation` for
  Neutron Sweep) and two specimen names that read empty (`"Ageless" Miracle Cream`).
- Prescripted names keep a scope command as a `$…$` placeholder the save fills: a separatist
  empire read "Commune" instead of "Fellnoll Commune" (`NAME_fotd_seperatists`).

## [0.1.22] - 2026-11-21

### Added

- `event_chain`: every event chain's title, its situation-log category and its counters with their
  maximum — the precursors (6 artifacts each) and the L-Cluster (7 insights).
- `situation.permanent`: the files' `permanent = yes`, a situation that never ends (4.5.4:
  Operational Reserves, every nomad's, and the Forever Cruise's Passenger Satisfaction).
- `contract.location`: whether a contract has a system (`location = yes`).
- Loc keys handed to a scripted effect that does `set_name = $P$` become prescripted names (a
  mod's renamed systems, the Ancient Highway's portals and nodes).

### Fixed

- Special projects made of a top-level `inline_script` were skipped (44 in 4.5.4, the onboard
  contracts' research projects among them).
- `$key$` references to dotted keys stayed unresolved ("$ancrel.21.name$", the Ruined World dig
  site, and 412 other texts).
- `--mod` with a relative path left dangling links.

## [0.1.21] - 2026-11-18

### Added

- `contract`: `event_chain`, `steps`, `reward_json` (the operator's reward: scaled trade and
  resource, fixed influence, trust, opinion), `failed_opinion`, `operator_techs_json` and
  `description` (`{issuer}` / `{system}` placeholders); `special_project`: `event_chain`,
  `requirements_json` and `arkship_branches` — what a Nomads contract asks and pays.
- `planet_class.artificial`: the class's `is_artificial_planet` (arkship, habitats, ring segments,
  crystal habitat), what the trigger `is_artificial` asks.
- `personality.research_agreement_acceptance` and `commercial_pact_acceptance`, `attitude.alliance`
  and `coexist`, and the defines `RESEARCH_AGREEMENT_ACCEPTANCE_*`, `COMMERCIAL_PACT_ACCEPTANCE_*`
  and `OPINION_GOOD`: what an AI's acceptance of either pact is made of.

## [0.1.20] - 2026-11-17

### Added

- `megastructure` and `megastructure_resource`: every megastructure stage, which stage it is
  upgraded from, and its cost and upkeep before modifiers — split by `ships` (`any`, `regular`,
  `bio`) where a bio-ship empire pays differently. `build_time` gains each stage's build time.
- `outcome.flags_json`: the country flags an outcome sets in our empire's scope, with a dig
  site's chapter (`ch`).
- Names an event gives with a plain `set_name = <key>` in `events/` and `common/` (110 more rows
  in 4.5): a save names what an event renamed by that key.

## [0.1.19] - 2026-11-17

### Added

- `outcome` trees carry the conditions on the player's empire (`c`): an event's own `trigger`, an
  option's conditions, an `if` chain's limits, a weighted branch's modifier. Only what asks
  something of the empire: in a ship or fleet event, only the `owner = { … }` part.
- `special_project.cost`: a research project's cost (its `base`; 0 for a ship's project).

### Fixed

- `special_project.days` written as an `@variable` was empty (10 projects in 4.5.4).

## [0.1.18] - 2026-11-15

### Added

- `outcome`: what each anomaly category, special project and dig site leads to, its events
  followed through options, random lists, conditions, scripted effects and follow-up events down
  to the effects (resources, months of income, tech progress, deposits, modifiers, traits,
  specimens, relics, further projects), as a JSON tree per key.
- `dig_site`: archaeological site types with their name, description and number of chapters.

### Fixed

- `outcomes_json` names an event by its own `title` key: events titled `<id>.title`
  (extreme_frontiers.445 "Orbital Slingshot Advancements") were unnamed.

## [0.1.17] - 2026-11-14

### Fixed

- `prescripted_name` holds name-list planet names that differ from their key
  (`HUMAN1_PLANET_StPomeroy` = "St. Pomeroy", 1556 on 4.5.4): a save names a colony named from
  the list by that key.

## [0.1.16] - 2026-11-12

### Added

- Subject specialisations (`specialist_type`, `specialist_level`, `specialist_perk`): each
  type's levels, the XP to the next and the perks they bring, with what the subject and the
  overlord get; the subject defines (renegotiation cooldown and cost, loyalty from opinion,
  specialist XP) in `game_define`. For the empire dashboard's subjects tab.
- `setup_scenario`: each galaxy size's setup defaults (empire counts, wormholes, gateways,
  hyperlanes, planet odds, crisis strength) from `map/setup_scenarios`, and the setup screen's
  `*_DEFAULT` defines (game length, sliders, cosmic storm caps per size) in `game_define` — for
  the dashboard's galaxy tab.

- `pop_category_automation`: what one automated job costs a month by its stratum
  (`automation_resources` in `common/pop_categories`) — for the empire dashboard's district
  automation what-if.

### Changed

- The dump is 4.5.4's (one change: `is_expellable_nomad_fleet` leaves waystation ships out).

### Fixed

- `decision.adds_json`: a modifier's `days` given as an @variable (the minor artifact decisions'
  `@minor_artifact_decision_duration`, 3600) read as -1, "for good"; three decisions affected.

## [0.1.15] - 2026-11-09

### Added

- `--mod` takes an older mod's zip too (`archive=` in its registration file instead of `path=`):
  it is unpacked and then read like a folder; `meta.mods` names the zip.

## [0.1.14] - 2026-11-09

### Added

- Nomads contracts (`contract`): every mission that is a contract, with its name, category and
  how long an offer stays open — for the empire dashboard's contracts tab.
- `--cache DIR` keeps each parsed file, by its content: a later run parses only the files it has
  not seen — another set of mods, a mod update. Entries unused for 60 days are removed.

### Changed

- Extracting with mods is about three times faster (45 mods: 34 s → 14 s; 10 s with a warm
  `--cache`; the game alone 9 s → 6 s). The output is unchanged.

## [0.1.13] - 2026-11-07

### Added

- What each tech unlocks, as the game's research card lists it (`technology_unlock`): its own card
  lines ("Unlocks Megastructure: Dyson Swarm"), its features ("Unlocks Feature: Auto-Research
  Technologies"), and the buildings, districts, component sets, ship sizes and armies that need it.
- Repeatable techs name the tech they need (`tech_repeatable.prerequisites_json`).
- Each tradition tree's colour in game (`tradition_category.color`, `#rrggbb`): the hexagons behind
  its header, e.g. Expansion green, Discovery blue.

## [0.1.12] - 2026-11-06

### Added

- What each situation stage does (`situation_stage_modifier`): its modifiers while the situation
  is in that stage, e.g. the Nomad Economy's thriving stage: +10 % research speed.
- The economic categories (`economic_category`): what each job's, building's or pop's resources are
  booked under, with its parent — which output bonuses reach a job.

## [0.1.11] - 2026-11-04

### Added

- Ambitions: crisis paths with their levels, objectives and perks, and the menace perks with their
  modifiers (`crisis_path*`, `crisis_level*`, `crisis_objective`, `menace_perk*`). Reward
  formulas are kept as ordered steps.
- Planet decisions (`decision`): cost tiers, conditions with owner scopes unwrapped, modifiers
  added and removed.
- What a colony deficit costs per resource: `strategic_resource.deficit_trade` (the game's
  `deficit_trade_conversion_mult`).

### Changed

- The dump is Stellaris 4.5.3's (build 4e91, public).

## [0.1.10] - 2026-11-01

### Fixed

- A localisation text that only refers to another (`$key$`) is resolved through chains of such
  references; before, one level deep only, and whether a chain resolved depended on the order the
  keys were read, an unresolved one coming out NULL. 4.5.2 gains 28 names and descriptions: the
  Psi Corps tradition of the Shroud tree, the arkship techs, nine starbase modules, Organo-Machine
  Interfacing's assimilator agenda, Empire Size, three origins' texts (`$concept_…$` before) and
  more.

## [0.1.9] - 2026-11-01

### Added

- `building`: an owned building's build requirements — `owner_trigger_json` (what the owner
  needs: `is_legit_or_legal_criminal`, `is_illegal_criminal`, a civic, an origin …),
  `host_trigger_json` (the host colony's), `allow_json` and `prerequisites_json` (techs). NULL
  for the other buildings.

## [0.1.8] - 2026-11-01

### Added

- `building.owner_type`: `corporate` for a MegaCorp's branch office buildings (35 on 4.5.2),
  `subject_holding` for an overlord's holdings (30), else NULL.
- `building_conditional_modifier`: those buildings' modifier blocks one by one with their gate —
  the owner's civic a bonus needs (`owner_civic`), any other condition as text — and whether it
  goes to the host colony (`planet`) or the owner (`country`: a branch office's owner capital).
  `building_modifier` sums them regardless of the gate and is unchanged.

## [0.1.7] - 2026-10-31

### Fixed

- `technology_requirement.prerequisites_json` kept nothing of a `prerequisites` block that also
  holds an `OR = { … }` group (the dict parser drops bare entries beside `key = value` pairs):
  Mega-Engineering and six other techs read as needing no tech. Read now from the raw files
  (`prerequisite_blocks`); no other table changed.

### Added

- `technology_requirement.prerequisites_any_json`: the `OR` groups, one tech of each needed
  first (17 techs on 4.5.2).
- `graphical_culture`: every shipset with the ship kinds it builds (`ship_kinds`) — what
  `uses_ship_category = bio_ship` asks (the Biogenesis shipsets research the bio hulls).
  No other table changed.

## [0.1.6] - 2026-10-31

`sql/stellaris.sql` regenerated from the public game (4.5.2, build 9776) with this code — v0.1.5
shipped it from older code: `system_entry_event` (73 events on 4.5.2), `ethic_attraction.op` /
`per_*`, `leader_trait_modifier`'s triggered and delegate modifiers (1083 → 2104 rows), 174 static
modifier values, 1239 ship and army names, and the five new defines are in it now. No table lost
rows.

### Added

- `meta.steam_branch`: the Steam branch the extracted install is on (`public`, `stellaris_test`).
- The extractor refuses to write the release's dump (`sql/stellaris.sql`) or its DB
  (`sqlite/stellaris.sqlite`) from a beta of the game, or when the branch cannot be told.
- `scripts/release-check`: fails when the dump is older than the code's schema or not from the
  public game. v0.1.5's dump fails it: 4.5.2's, but from before `system_entry_event` and v0.1.5's
  `ethic_attraction` and `leader_trait_modifier` columns.

## [0.1.5] - 2026-10-31

Reads Stellaris 4.5.3 (open beta, build 7793) as well as 4.5.2, which wrote some of it in a new
form; the extraction ran without an error on 4.5.3 but lost these silently.

### Added

- `system_entry_event`: the popups entering a system fires (`on_entering_system_first_time`,
  `on_entering_system`, `on_entering_system_fleet`) and the star flags each tests on that system —
  title, description, the flags needed (all of, and one of where the trigger has an `OR`) and
  forbidden, and the country flag that makes it show once per empire. 73 of 4.5.3's 163; the
  hidden ones and those testing no star flag are left out.
- `ethic_attraction.op`: how a `country_attraction` rule applies — `factor` (× it, 4.5.2) or
  `add` (+ it, 4.5.3, onto a base of 1), in `sort_order`. 4.5.3's `add` rules had no number.
- The define `TECH_COST_DIFFICULTY_SCALE_MULT` (0.025): how much the difficulty raises tech costs,
  for the empire dashboard's research due dates.
- `leader_trait_modifier`: what a trait does while its leader is the Galactic Community's or the
  federation's delegate (scopes `galcom`, `federation`), and on its home colony
  (`background_planet`); and the triggered blocks with their condition (`potential_json`) — 748
  modifiers of 145 traits were missing, Righteous's crime among them — and the blocks a trait
  pulls in by `inline_script` (the Expertise traits' Technocracy research, × their tier). The key is now
  (`trait_key`, `sort_order`): one modifier may come under several conditions.
- The defines `LEADER_EXPERIENCE_REQUIREMENT_BASE_VALUE` / `_SCALE_VALUE` (100, 300) and
  `LEADER_BASE_SKILL_CAP` (10): when a leader levels up, for the empire dashboard's Upcoming list.
- The define `LEADER_POOL_REFRESH_TIME` (1800 days): when the recruitable leaders are replaced,
  for the empire dashboard's Upcoming list.
- `ethic_attraction.per_json` / `per_value`: "From Council" read from its script value
  (`count_councilors_with_ethic`: + 0.1 per ruler or councilor with the ethic), so a save can
  answer it — the rule's number is `factor` + `per_value` for each leader the leaf counts.

### Fixed

- `modifier_label.positive_is_good`: lower is better for devastation too
  (`planet_storm_devastation_mult`, a scientist governor's −2 % a level).
- `static_modifier_modifier`: effects whose value is a scripted variable (`@planet_job_mult`)
  were left out — 174 of them, among them every leader class's governor effect per level
  (`skill_official_planet_governor`, …).
- `prescripted_name` also holds the name lists' fleet and army names that differ from their key
  (`NECROID1_FLEET_MaelstromFleet` = "Maelstrom Fleet"), which a save names fleets by.
- `ethic_attraction.factor_text` is NULL, not the text `None`, for a rule without a value.
- `building_modifier`: the Fallen Empire buildings' job automation, which 4.5.3 moved into the
  inline script `jobs/fe_automation` (the regular and the gestalt job, as before), including
  4.5.3's new Logistic Drone automation of the Virtual Bliss Plaza and Omni-Bliss Nexus.
- Triggers: a safe scope (`owner? = { … }`) is the scope (`owner`), no longer a test of its own.

## [0.1.4] - 2026-10-31

### Added

- `ethic.sort_order`: the order the ethics are defined in, which is the index of a save's
  per-ethic lists (`country.ethics_distribution`, …), for the empire dashboard's ethics tab.
- `situation_stage`: each situation's stages with their names, in the order a save's `stage`
  counts them (the nomads' Operational Reserves: Critical, Low, Medium, High).
- `ethic_attraction`: each ethic's own attraction rules — the empire-wide `country_attraction`
  factors and the `pop_attraction_tag` reasons — with their conditions, normalised; the scopes
  the reasons look into (council and governor ethics, assigned jobs, our species' living standards
  and traits; another organic species, all on full citizenship, one enslaved) as leaves a save
  can answer.
- Defines for a colony's amenities, happiness and stability (`MIN|MAX_PLANET_AMENITIES`,
  `LOW|HIGH_HAPPINESS_STABILITY_EFFECT`, `BASE|MIN|MAX|LOW_PLANET_STABILITY`, `BASE_HAPPINESS`,
  crime).
- `authority.election_type` (democratic / oligarchic / none), which `has_election_type` tests.
- `prescripted_name` also holds the name lists' ship names that differ from their key
  (`HUM1_SHIP_PeshnabtheFaithful` = "Peshnab the Faithful"), as a save names ships by key.

## [0.1.3] - 2026-10-27

### Added

- `game_start_script`: the game-start scripts that build a new empire's capital
  (`generate_start_buildings_and_districts`, `void_dweller_home_planet_setup`) as ordered effect
  lists, for the empire planner's starting capital.
- `ethic.category_value` and `category_opposite`: each ethic's place on its axis, and the
  federation-cohesion defines for ethics (`FEDERATION_BASE_ETHICS`, `FEDERATION_ETHICS_PENALTY`,
  `FEDERATION_OPPOSING_ETHICS_PENALTY`) in `game_define`, for the empire dashboard's diplomacy tab.

## [0.1.2] - 2026-10-26

### Added

- Species rights carry the game's tooltip, which citizenships take a slavery or purge type, and
  the modifiers each right grants its pops (`species_right_modifier`), for the empire dashboard.
- `action_timer`: the timed modifiers and timed flags each decision, artifact action, astral
  action, relic, diplomatic action, federation law and enclave deal sets or waits on, for the
  empire dashboard's cooldowns — those set by the events an action fires included, and a timer
  only an effect's `limit` waits on as role `bonus` (the action stays possible: Insult with
  Satisfying Insults); `astral_action_cooldown`, each astral action's own cooldown.

### Fixed

- A tooltip line opening with an icon is no longer folded into the line above
  ("Adds the Tankbound trait., Farmers, …"): only `$t$`'s four spaces indent a sub-item.
- Stratum icons are dropped like other decoration icons ("Pop Cat Ruler Elites" → "Elites").

## [0.1.1] - 2026-10-24

### Added

- What it takes to propose each Galactic Community resolution — the tier below in force, DLCs,
  traditions — which resolutions are repeals, and how the AI weighs each when voting.
- Build cost and upkeep of districts and ship sizes (stations, outposts, ships' hulls), the jobs
  each district adds, and build times.
- What each technology needs: its prerequisites, who can get it at all, and whether it is rare or
  dangerous.
- Starbase modules and buildings: names, cost, upkeep, output and build time.
- Strategic resources' market lots and AI weights, AI personalities' trade willingness, which AI
  attitudes trade, and opinion modifiers.
- More game defines: outpost and claim costs, the market fee, pop growth, and the AI's trade
  constants.
- Which budget source each job's output is booked under (drone jobs share the organic jobs'),
  and the colony designations with their descriptions and modifiers.

### Fixed

- Building build costs were missing for every building that declares them through the game's
  cost script (most of them since 4.x).

## [0.1.0] - 2026-10-20

First public release.

### Added

- Parses an installed copy of Stellaris (4.3–4.5) into a normalised SQLite database and an SQL
  dump: empires (origins, ethics, authorities, civics), species and traits, jobs, buildings and
  districts, technology, traditions and ascension perks, edicts, policies, council agendas,
  situations, the Shroud, Galactic Community resolutions, subject agreements, DLCs, localised
  names and descriptions, and the game version.
- Python 3.10+, standard library only; deterministic output.
