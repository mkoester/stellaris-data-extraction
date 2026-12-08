#!/usr/bin/env python3
"""Unit tests for the outcome trees of anomalies, special projects and dig sites."""
import unittest

from extractor.game_start import parse_ordered
from extractor.outcomes import Outcomes, _Ctx, choice_event, definition_index, delayed_ids, event_index

# Shaped like anomaly.2010 and anomaly.2015/.2020 (events/anomaly_events_4.txt, 4.5).
EVENTS = """
@tier1researchreward = 12
ship_event = {
    id = flags.1
    title = "flags.1.name"
    immediate = { set_country_flag = not_ours }
    option = {
        name = OK
        owner = { set_country_flag = found_thing set_country_flag = $NAME$ set_country_flag = found_thing }
        owner = { set_country_flag = { flag = timed_thing days = 360 } }
        from = { set_country_flag = their_flag }
    }
}
ship_event = {
    id = anomaly.2010
    title = "anomaly.2010.name"
    immediate = { from = { clear_deposits = yes } }
    option = {
        name = anomaly.2010.a
        enable_special_project = { name = "BOTANICAL_GARDEN_PROJECT" location = FROM owner = root }
    }
    option = {
        name = anomaly.2010.b
        owner = { add_monthly_resource_mult = { resource = society_research value = @tier1researchreward min = 250 max = 100000 } }
    }
}
ship_event = {
    id = anomaly.2015
    title = "PROJECT_COMPLETE"
    option = { name = OK leader = { add_experience = 200 } }
}
ship_event = {
    id = anomaly.2020
    hide_window = yes
    immediate = { owner = { add_resource = { minor_artifacts = 50 } } }
}
ship_event = {
    id = loop.1
    title = loop.1.name
    option = { name = OK hidden_effect = { ship_event = { id = loop.1 days = 400 } } }
}
ship_event = {
    id = orb.1
    title = orb.1.name
    option = { name = orb.1.a }
    option = {
        name = orb.1.b
        trigger = { owner = { has_civic = civic_hive_devouring_swarm } leader = { has_trait = x } }
        owner = { add_resource = { food = 100 } }
    }
}
country_event = {
    id = gate.1
    title = gate.1.name
    trigger = { is_gestalt = no }
    option = { name = OK if = { limit = { has_ethic = ethic_xenophile } add_resource = { unity = 10 } } else = { add_resource = { energy = 10 } } }
}
country_event = {
    id = story.5
    title = story.5.name
    option = { name = OK add_resource = { energy = 1 } }
}
country_event = {
    id = later.1
    hide_window = yes
    immediate = { country_event = { id = later.2 days = 36000 random = 180 } }
}
country_event = {
    id = later.2
    hide_window = yes
    immediate = { add_resource = { physics_research = 500 } }
}
country_event = {
    id = bio.3220
    title = bio.3220.name
    option = {
        trigger = { has_country_flag = boring_humanoid_choice }
        name = bio.3220.humanoid
        hidden_effect = {
            add_random_trait_by_tag = { SPECIES = event_target:boring_species TAG = humanoid NOTTAG = special }
            event_target:fallen_empire_hive_growth = {
                add_opinion_modifier = { who = root modifier = opinion_accepted_fallen_empire_request }
            }
        }
    }
    option = { name = bio.3220.b }
}
country_event = {
    id = distar.3055
    title = distar.3055.name
    option = {
        name = distar.3055.a
        hidden_effect = {
            if = { limit = { has_trait = trait_strong } modify_species = { species = this add_trait = trait_social_pheromones } }
            else_if = { modify_species = { species = this add_trait = trait_social_pheromones } }
            country_event = { id = distar.3057 days = 5 }
        }
    }
    option = { name = distar.3055.d }
}
country_event = {
    id = distar.3057
    title = distar.3057.name
    option = {
        name = OK
        tooltip = { modify_species = { species = this add_trait = trait_social_pheromones } }
        country_event = { id = later.2 }
    }
}
country_event = {
    id = choice.1
    title = choice.1.name
    option = { name = choice.1.a country_event = { id = distar.3055 } }
    option = { name = choice.1.b }
}
"""
# Shaped like small_artifact_reward and add_expertise_trait_to_leader_or_research_node_effect.
EFFECTS = """
small_artifact_reward = {
    if = {
        limit = { has_ancrel = yes }
        locked_random_list = {
            33 = { owner = { add_resource = { minor_artifacts = 50 } } }
            33 = { owner = { add_resource = { minor_artifacts = 150 } } }
        }
    }
}
give_trait = { leader = { add_trait = { trait = $TRAIT$ } } }
"""
LOC = {'anomaly.2010.name': 'Botanical Paradise', 'anomaly.2010.a': 'Explore it.',
       'anomaly.2010.b': 'Abandon it.', 'PROJECT_COMPLETE': 'Special Project Completed',
       'OK': 'OK', 'BOTANICAL_GARDEN_PROJECT': 'Explore The Botanical Paradise',
       'leader_trait_carefree': 'Carefree', 'story.5.name': 'Contact Report',
       'trait_social_pheromones': 'Social Pheromones', 'trait_nascent_stage': 'Nascent Stage', 'opinion_accepted_fallen_empire_request': 'Accepted Request'}


def make(shared=frozenset()):
    idx = event_index(EVENTS)
    variables = {k: float(v) for k, v in idx.items() if k.startswith('@')}
    events = {k: v for k, v in idx.items() if not k.startswith('@')}
    traits = {'trait_nascent_stage': (frozenset({'negative', 'humanoid', 'mammalian'}), -2),
              'trait_familial': (frozenset({'positive', 'humanoid'}), 1),
              'trait_special_x': (frozenset({'humanoid', 'special'}), 2)}
    return Outcomes(events, definition_index(EFFECTS), LOC, variables, shared=shared, trait_tags=traits)


def block(text):
    return parse_ordered(text)[0][2]


class TestConditions(unittest.TestCase):
    def test_ship_option_keeps_only_the_owner_part(self):
        (ev,) = make().root('orb.1', 'anomaly')
        self.assertNotIn('c', ev['o'][0])
        self.assertEqual(ev['o'][1]['c'], {'op': 'and', 'args': [
            {'leaf': 'has_civic', 'value': 'civic_hive_devouring_swarm'},
            {'leaf': 'complex', 'value': 'yes'}]})

    def test_country_event_trigger_and_if_limits(self):
        (ev,) = make().root('gate.1')
        self.assertEqual(ev['c'], {'leaf': 'is_gestalt', 'value': 'no'})
        (node,) = ev['o'][0]['e']
        self.assertEqual(node['c'], [{'leaf': 'has_ethic', 'value': 'ethic_xenophile'}, None])

    def test_unknown_scope_writes_no_condition(self):
        tree = make().root(block('x = { if = { limit = { has_ethic = e } add_resource = { a = 1 } } }'))
        self.assertNotIn('c', tree[0])
        tree = make().root(block('x = { if = { limit = { has_ethic = e } add_resource = { a = 1 } } }'),
                           scope='country')
        self.assertEqual(tree[0]['c'], [{'leaf': 'has_ethic', 'value': 'e'}])

    def test_every_limit_is_kept_for_display(self):
        # Living Metal Marvel's shape (strange_worlds.2050): a planet's limit asks nothing of us
        tree = make().root(block('x = { if = { limit = { has_deposit_for = shipclass_research_station } '
                                 'clear_deposits = yes } }'))
        self.assertNotIn('c', tree[0])
        self.assertEqual(tree[0]['d'], [{'leaf': 'has_deposit_for',
                                         'value': 'shipclass_research_station'}])
        tree = make().root(block('x = { if = { limit = { has_ethic = e } add_resource = { a = 1 } } '
                                 'else = { add_resource = { a = 2 } } }'))
        self.assertEqual(tree[0]['d'], [{'leaf': 'has_ethic', 'value': 'e'}, None])

    def test_a_ship_condition_on_the_ship_alone_is_dropped(self):
        on_success = block('on_success = { 0 = { modifier = { add = 1 leader = { x = y } } '
                           'anomaly_event = anomaly.2015 } 1 = anomaly.2020 }')
        (r,) = make().root(on_success, 'anomaly')
        self.assertNotIn('c', r['b'][0])
        # kept for display: what the branch's weight hangs on
        self.assertEqual(r['b'][0]['d'], {'leaf': 'leader.x', 'value': 'y'})

    def test_an_option_condition_is_kept_for_display(self):
        (ev,) = make().root('orb.1', 'anomaly')
        # the owner is our empire: its tests unprefixed; the scientist's named after its scope
        self.assertEqual(ev['o'][1]['d'], {'op': 'and', 'args': [
            {'leaf': 'has_civic', 'value': 'civic_hive_devouring_swarm'},
            {'leaf': 'leader.has_trait', 'value': 'x'}]})
        self.assertNotIn('d', ev['o'][0])


class TestOutcomes(unittest.TestCase):
    def test_event_with_options(self):
        tree = make().root('anomaly.2010', 'anomaly')
        self.assertEqual(tree, [{
            't': 'event', 'id': 'anomaly.2010', 'title': 'Botanical Paradise',
            'e': [{'t': 'clear_deposits'}],
            'o': [{'name': 'Explore it.', 'cond': False,
                   'e': [{'t': 'project', 'k': 'BOTANICAL_GARDEN_PROJECT',
                          'name': 'Explore The Botanical Paradise'}]},
                  {'name': 'Abandon it.', 'cond': False,
                   'e': [{'t': 'months', 'r': 'society_research', 'n': 12, 'min': 250,
                          'max': 100000}]}]}])

    def test_project_random_list_and_hidden_event(self):
        # BOTANICAL_GARDEN_PROJECT's on_success; a hidden event's effects are spliced in
        on_success = block('on_success = { random_list = { 50 = { ship_event = { id = anomaly.2015 } } '
                           '50 = { ship_event = { id = anomaly.2020 } } } }')
        (r,) = make().root(on_success)
        self.assertEqual(r['t'], 'random')
        self.assertEqual([b['w'] for b in r['b']], [50, 50])
        self.assertEqual(r['b'][0]['e'][0]['title'], 'Special Project Completed')
        self.assertEqual(r['b'][1]['e'], [{'t': 'res', 'r': 'minor_artifacts', 'n': 50}])

    def test_weighted_anomaly_outcomes(self):
        # AST_CLUSTER_CAT: 0 plus 1 when the modifier holds, beside a plain 1
        on_success = block('on_success = { 0 = { modifier = { add = 1 leader = { x = y } } '
                           'anomaly_event = anomaly.2015 } 1 = anomaly.2020 }')
        (r,) = make().root(on_success, 'anomaly')
        self.assertEqual([(b['w'], b['cond'], b.get('w_if')) for b in r['b']],
                         [(0, True, 1), (1, False, None)])

    def test_scripted_effects_with_parameters_and_locked_lists(self):
        tree = make().root(block('x = { small_artifact_reward = yes give_trait = { TRAIT = leader_trait_carefree } }'))
        self.assertEqual(tree[0]['t'], 'if')
        self.assertEqual(tree[0]['b'][0][0]['t'], 'random')
        self.assertEqual(tree[1], {'t': 'trait', 'k': 'leader_trait_carefree', 'name': 'Carefree'})

    def test_cycle_becomes_ref(self):
        (ev,) = make().root('loop.1')
        self.assertEqual(ev['o'][0]['e'], [{'t': 'ref', 'id': 'loop.1', 'title': None}])

    def test_shared_side_event_is_a_ref(self):
        # story.5 (the first-contact catalogue) fired from 175 places in 4.5
        tree = make(shared=frozenset({'story.5'})).root('anomaly.2010')
        self.assertEqual(tree[0]['id'], 'anomaly.2010')   # a root is never a side event
        nested = make(shared=frozenset({'story.5'})).walk(
            block('x = { country_event = { id = story.5 } }'), 1, _Ctx())
        self.assertEqual(nested, [{'t': 'ref', 'id': 'story.5', 'title': 'Contact Report',
                                   'shared': True}])

    def test_later(self):
        self.assertEqual(make().root('later.1'),
                         [{'t': 'later', 'days': 36090,
                           'e': [{'t': 'res', 'r': 'physics_research', 'n': 500}]}])

    def test_title_from_title_key(self):
        self.assertEqual(make().title('anomaly.2015'), 'Special Project Completed')


class TestChoiceEvents(unittest.TestCase):
    """Shaped like bio.3220 (the Growth Splinter's demand) and the Alien Box (distar.3055/.3057),
    events/biogenesis_events.txt and distant_stars_events_2.txt, 4.6."""

    def test_random_trait_by_tag_and_opinion(self):
        (ev,) = make().root('bio.3220')
        self.assertEqual(ev['o'][0]['c'], {'leaf': 'has_country_flag', 'value': 'boring_humanoid_choice'})
        self.assertEqual(ev['o'][0]['e'], [
            {'t': 'trait_tag', 'tag': 'humanoid', 'not': 'special',
             'traits': [{'k': 'trait_familial', 'name': None, 'cost': 1},
                        {'k': 'trait_nascent_stage', 'name': 'Nascent Stage', 'cost': -2}]},
            {'t': 'opinion', 'k': 'opinion_accepted_fallen_empire_request', 'name': 'Accepted Request'}])

    def test_species_traits_and_a_limitless_else_if(self):
        (ev,) = make().root('distar.3055')
        pheromones = {'t': 'species', 'add': [{'k': 'trait_social_pheromones', 'name': 'Social Pheromones'}]}
        # both branches give the same: an else_if without a limit is an else, so they collapse
        self.assertEqual(ev['o'][0]['e'][0], pheromones)
        # the follow-up only shows the trait in a tooltip: it adds nothing
        follow = ev['o'][0]['e'][1]
        self.assertEqual(follow['id'], 'distar.3057')
        self.assertNotIn(pheromones, follow['o'][0]['e'])

    def test_choice_event_row_stops_at_the_next_choice(self):
        oc = make()
        self.assertTrue(choice_event(oc.event('distar.3055')))
        self.assertFalse(choice_event(oc.event('distar.3057')))   # one option
        self.assertFalse(choice_event(oc.event('later.2')))       # hidden
        # a window with one option is followed: it often holds the reward
        (ev,) = oc.follow('distar.3055', 0, _Ctx(choice_rows=True))
        follow = ev['o'][0]['e'][1]
        self.assertEqual((follow['t'], follow['id']), ('event', 'distar.3057'))
        # and the hidden event behind it
        self.assertEqual(follow['o'][0]['e'], [{'t': 'res', 'r': 'physics_research', 'n': 500}])
        # a later choice event is a ref: it has a row of its own
        (ev,) = oc.follow('choice.1', 0, _Ctx(choice_rows=True))
        self.assertEqual(ev['o'][0]['e'], [{'t': 'ref', 'id': 'distar.3055', 'title': None}])


# C.A.R.E. (ancrel.2062–2067), copied from events/ancient_relics_arcsite_events_1.txt, 4.6.1 beta
CARE = """
country_event = {
    id = ancrel.2062
    title = "ancrel.2062.name"
    desc = "ancrel.2062.desc"
    location = event_target:mechanocalibrator_planet

    diplomatic = yes

    is_triggered_only = yes

    picture_event_data = {
        portrait = event_target:mechanocalibrator_ai
        room = personality_hegemonic_imperialists_room
        planet_background = event_target:mechanocalibrator_planet
    }

    option = {
        name = "ancrel.2062.a"
        hidden_effect = { country_event = { id = ancrel.2063 } }
    }

    option = {
        name = "ancrel.2062.b"
        hidden_effect = { country_event = { id = ancrel.2064 } }
    }

    option = {
        name = "ancrel.2062.c"
        trigger = {
            NOT = {
                has_civic = civic_machine_terminator
            }
        }
        hidden_effect = { country_event = { id = ancrel.2065 } }
    }

    option = {
        name = "ancrel.2056.spiri"
        trigger = {
            is_individual_machine = no
            is_spiritualist = yes
        }
        hidden_effect = { country_event = { id = ancrel.2064 } }
    }
}

country_event = { #Agreed to help
    id = ancrel.2063
    title = "ancrel.2063.name"
    desc = "ancrel.2063.desc"
    location = event_target:mechanocalibrator_planet

    diplomatic = yes

    is_triggered_only = yes

    picture_event_data = {
        portrait = event_target:mechanocalibrator_ai
        room = personality_hegemonic_imperialists_room
        planet_background = event_target:mechanocalibrator_planet
    }

    option = {
        name = DEAL
        event_target:mechanocalibrator_planet = {
            enable_special_project = {
                name = "FERROPHAGE_CURE"
                location = this
                owner = root.owner
            }
        }
    }
}

country_event = { #Attempt to destroy
    id = ancrel.2064
    title = "ancrel.2064.name"
    desc = "ancrel.2064.desc"
    location = event_target:mechanocalibrator_planet

    diplomatic = yes

    is_triggered_only = yes

    picture_event_data = {
        portrait = event_target:mechanocalibrator_ai
        room = personality_hegemonic_imperialists_room
        planet_background = event_target:mechanocalibrator_planet
    }

    option = {
        name = "ancrel.2064.a"
        add_resource = { influence = 100 }
        hidden_effect = { country_event = { id = ancrel.2067 } }
    }
}

country_event = { #Deserve your fate
    id = ancrel.2065
    title = "ancrel.2065.name"
    desc = "ancrel.2065.desc"
    location = event_target:mechanocalibrator_planet

    diplomatic = yes

    is_triggered_only = yes

    picture_event_data = {
        portrait = event_target:mechanocalibrator_ai
        room = personality_hegemonic_imperialists_room
        planet_background = event_target:mechanocalibrator_planet
    }

    option = {
        name = GOODBYE
        add_resource = { influence = 100 }
    }
}

country_event = { #Ferrophage Cure
    id = ancrel.2066
    title = "ancrel.2066.name"
    desc = "ancrel.2066.desc"
    location = event_target:mechanocalibrator_planet

    diplomatic = yes

    is_triggered_only = yes

    picture_event_data = {
        portrait = event_target:mechanocalibrator_ai
        room = personality_hegemonic_imperialists_room
        planet_background = event_target:mechanocalibrator_planet
    }

    option = {
        name = "ancrel.2066.a"
        if = {
            limit = {
                NOT = { has_relic = r_the_defragmentor }
            }
            add_relic = r_the_defragmentor
        }

        event_target:mechanocalibrator_planet = {
            add_modifier = { modifier = pm_planetary_mechanocalibrator }
        }
    }
}

country_event = { #Spawn Mega-Warforms
    id = ancrel.2067
    title = "ancrel.2067.name"
    desc = "ancrel.2067.desc"
    location = event_target:mechanocalibrator_planet

    diplomatic = yes

    is_triggered_only = yes

    picture_event_data = {
        portrait = event_target:mechanocalibrator_ai
        room = personality_hegemonic_imperialists_room
        planet_background = event_target:mechanocalibrator_planet
    }

    option = {
        name = "ancrel.2067.a"
        event_target:mechanocalibrator_planet = {
            hidden_effect = {
                set_owner = event_target:mechanocalibrator_country
                set_controller = event_target:mechanocalibrator_country
                create_pop_group = {
                    species = event_target:mechanocalibrator_species
                    ethos = {
                        ethic = ethic_gestalt_consciousness
                    }
                    category = complex_drone
                }
                set_carrier_flag = care_defensive_protocols_run
                event_target:mechanocalibrator_planet = {
                    set_timed_carrier_flag = {
                        flag = ignore_ai_building_limitations
                        days = 1
                    }
                    add_building = building_machine_capital
                }
            }
            event_target:mechanocalibrator_country = {
                set_faction_hostility = {
                    target = root
                    set_hostile = yes
                    set_neutral = no
                    set_friendly = no
                }
            }
            while = {
                count = 6
                create_army = {
                    name = "NAME_care_defensive_protocols"
                    owner = event_target:mechanocalibrator_country
                    species = event_target:mechanocalibrator_species
                    type = "care_defensive_protocols"
                }
            }
        }
    }
}

"""
CARE_LOC = {'ancrel.2060.name': 'The C.A.R.E Interactive Interface',
            'ancrel.2062.name': '$ancrel.2060.name$', 'ancrel.2063.name': '$ancrel.2060.name$',
            'ancrel.2062.a': "Very well. We'll see what we can do.",
            'DEAL': "It's a deal!", 'FERROPHAGE_CURE': 'Develop A Cure For The Ferrophage',
            'GOODBYE': 'Goodbye.'}


class TestCare(unittest.TestCase):
    """A choice whose rewards sit behind one-option windows: until 2026-11-29 each option of
    ancrel.2062 showed only "→ The C.A.R.E Interactive Interface"."""

    def setUp(self):
        self.oc = Outcomes(event_index(CARE), {}, CARE_LOC)
        self.oc.pop_unit = 100   # POP_BULK_UNIT_SIZE, common/defines/00_defines.txt

    def test_each_option_reaches_its_outcome(self):
        (ev,) = self.oc.follow('ancrel.2062', 0, _Ctx(choice_rows=True))
        a, b, c, spiri = (o['e'] for o in ev['o'])
        # agreed to help: the window, then the special project
        self.assertEqual(a[0]['id'], 'ancrel.2063')
        self.assertEqual(a[0]['o'][0]['e'], [{'t': 'project', 'k': 'FERROPHAGE_CURE',
                                              'name': 'Develop A Cure For The Ferrophage'}])
        # attempt to destroy: influence, then the planet goes to C.A.R.E. with six armies
        b_win = b[0]['o'][0]['e']
        self.assertEqual(b_win[0], {'t': 'res', 'r': 'influence', 'n': 100})
        hostile = b_win[1]['o'][0]['e']
        self.assertIn({'t': 'owner', 'to': 'other', 'what': 'planet',
                       'target': 'event_target:mechanocalibrator_country'}, hostile)
        # no `size`: the game's default group; C.A.R.E.'s own species
        self.assertIn({'t': 'pops', 'n': 100, 'species': 'other'}, hostile)
        self.assertIn({'t': 'army', 'mine': False, 'n': 6}, hostile)
        self.assertIn({'t': 'hostile'}, hostile)
        self.assertIn({'t': 'building', 'k': 'building_machine_capital', 'name': None}, hostile)
        # deserve your fate: influence
        self.assertEqual(c[0]['o'][0]['e'], [{'t': 'res', 'r': 'influence', 'n': 100}])
        self.assertEqual(spiri, b)


class TestNewEffects(unittest.TestCase):
    def walk(self, text, loc=None):
        return Outcomes({}, {}, loc or {}).walk(block(text), 1, _Ctx())

    def test_removed_by_name_not_the_scope_own(self):
        self.assertEqual(self.walk('x = { remove_modifier = m remove_deposit = yes remove_trait = all_negative }'),
                         [{'t': 'modifier', 'k': 'm', 'name': None, 'remove': True}])

    def test_government_civics_tradition_ethic(self):
        self.assertEqual(
            self.walk('x = { change_government = { authority = auth_imperial cooldown = no } '
                      'force_add_civic = civic_galactic_sovereign add_tradition = tr_purity_adopt '
                      'shift_ethic = ethic_fanatic_xenophobe change_government = random }',
                      {'auth_imperial': 'Imperial'}),
            [{'t': 'government', 'authority': {'k': 'auth_imperial', 'name': 'Imperial'}},
             {'t': 'civic', 'k': 'civic_galactic_sovereign', 'name': None},
             {'t': 'tradition', 'k': 'tr_purity_adopt', 'name': None},
             {'t': 'ethic', 'k': 'ethic_fanatic_xenophobe', 'name': None},
             {'t': 'government'}])

    def test_planet_changes_hands(self):
        self.assertEqual(self.walk('x = { p = { set_owner = root } random_owned_fleet = { set_owner = prev } }'),
                         [{'t': 'owner', 'to': 'us'},
                          {'t': 'owner', 'to': '?', 'what': 'ship', 'target': 'prev'}])

    def test_pops_size_and_species(self):
        self.assertEqual(self.walk('x = { create_pop_group = { species = owner_species size = 400 random = 50 } '
                                   'create_pop_group = { species = root size = local_pop_amount } }'),
                         [{'t': 'pops', 'n': 400, 'random': 50, 'species': 'ours'}, {'t': 'pops'}])

    def test_war(self):
        self.assertEqual(self.walk('x = { declare_war = { target = root } }'), [{'t': 'hostile', 'war': True}])

    def test_a_pre_ftl_world_setup_adds_no_buildings(self):
        # add_pre_ftl_buildings (common/scripted_effects/pre_ftl_scripted_effects.txt)
        oc = Outcomes({}, definition_index('add_pre_ftl_buildings = { add_building = building_primitive_farm '
                                           'add_modifier = { modifier = m } }'), {})
        self.assertEqual(oc.walk(block('x = { add_pre_ftl_buildings = yes add_building = b }'), 1, _Ctx()),
                         [{'t': 'modifier', 'k': 'm', 'name': None}, {'t': 'building', 'k': 'b', 'name': None}])

    def test_leveled_and_random_trait_names(self):
        loc = {'leader_trait_expertise_computing': 'Expertise: Computing'}
        self.assertEqual(self.walk('x = { add_trait = leader_trait_expertise_computing_2 '
                                   'add_trait = { trait = random_common } }', loc),
                         [{'t': 'trait', 'k': 'leader_trait_expertise_computing_2',
                           'name': 'Expertise: Computing II'},
                          {'t': 'trait', 'k': 'random_common', 'name': 'a random common trait'}])


class TestSpeciesTraitTags(unittest.TestCase):
    def test_tags_cost_and_no_leader_traits(self):
        from extractor.outcomes import species_trait_tags
        defs = dict((k, v) for k, _, v in parse_ordered(
            'trait_a = { cost = { base = @c } tags = { humanoid negative } } '
            'trait_b = { cost = 1 } '
            'leader_trait_c = { leader_trait = all tags = { humanoid } }'))
        self.assertEqual(species_trait_tags(defs, {'@c': -2.0}),
                         {'trait_a': (frozenset({'humanoid', 'negative'}), -2.0)})


class TestDistinctOptions(unittest.TestCase):
    def test_merged_options_keep_their_file_indices(self):
        from extractor.outcomes import _distinct_options
        a, b = {'name': 'Excellent.', 'e': []}, {'name': 'No.', 'e': []}
        self.assertEqual(_distinct_options([a, b]), [a, b])   # nothing merged: places are indices
        self.assertEqual(_distinct_options([a, a, b, a]),
                         [{**a, 'n': [0, 1, 3]}, {**b, 'n': [2]}])


class TestDelayedIds(unittest.TestCase):
    def test_only_events_fired_with_a_delay(self):
        text = ('immediate = { country_event = { id = a.1 days = 5 } ship_event = { id = "b.2" random = 30 } '
                'country_event = { id = c.3 } planet_event = { id = d.4 days = { 1 2 } } '
                'country_event = { id = e.5 scopes = { from = x } days = 1 } }')
        # e.5: a nested block before its days (action.941, anomaly_events_4.txt); d.4's days are a
        # block, not a delay we read
        self.assertEqual(delayed_ids(text), {'a.1', 'b.2', 'e.5'})
        # an event definition is not a call: its own `days` inside a block do not count
        self.assertEqual(delayed_ids('country_event = { id = f.6 option = { add_modifier = { days = 30 } } }'), set())


class TestFlags(unittest.TestCase):
    def test_country_flags_in_our_scope_once(self):
        oc = make()
        on_success = block('x = { ship_event = { id = flags.1 } }')
        tree, flags = oc.collect(lambda: oc.root(on_success, 'anomaly'))
        self.assertEqual(tree[0]['id'], 'flags.1')
        # the owner's flags, once; not the ship's, a $param$, or another country's
        self.assertEqual(flags, [{'k': 'found_thing'}, {'k': 'timed_thing'}])
        self.assertIsNone(oc.flags)

    def test_chapter_and_nothing_outside_collect(self):
        oc = make()
        _, flags = oc.collect(lambda: oc.root('flags.1', 'anomaly'), 2)
        self.assertEqual(flags[0], {'k': 'found_thing', 'ch': 2})
        oc.root('flags.1', 'anomaly')   # no collector: nothing to record into
        self.assertIsNone(oc.flags)


if __name__ == '__main__':
    unittest.main()
