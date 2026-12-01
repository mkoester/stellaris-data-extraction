#!/usr/bin/env python3
"""Unit tests for the policy and faction-demand helpers."""
import unittest

from extractor.clausewitz import Parser, tokenize
from extractor.politics import (attraction_base, attraction_rules, attraction_structured,
                                council_value, demand_condition, expand_inline,
                                owner_scope, _demands, _faction_text_keys)
from extractor.triggers import normalize_trigger

# Shaped like common/inline_scripts/pop_faction_types/demand_faction_pleased.txt.
PLEASED = """
demand = {
	title = "FACTION_PLEASED_GC"
	fulfilled_effect = -20
	trigger = { owner = { has_country_flag = $FLAG$ } }
}
"""


class TestPolitics(unittest.TestCase):
    def test_inline_script_params_are_filled_in(self):
        d = expand_inline(PLEASED, {'FLAG': 'galcom_resolution_passed_pro_imperialist'})['demand']
        self.assertEqual(d['trigger']['owner']['has_country_flag'],
                         'galcom_resolution_passed_pro_imperialist')

    def test_owner_scope_unwraps_the_owner_block(self):
        block = Parser(tokenize(
            'exists = owner owner = { has_policy_flag = unrestricted_wars }')).parse()
        self.assertEqual(owner_scope(block), {'has_policy_flag': 'unrestricted_wars'})

    def test_owner_scope_unwraps_an_owner_if_it_exists(self):
        # 4.6.0's technologist demands: `owner? = { … }`
        block = Parser(tokenize(
            'owner? = { NOT = { has_policy_flag = research_restriction_dangerous_encouraged } }')).parse()
        self.assertEqual(owner_scope(block),
                         {'NOT': {'has_policy_flag': 'research_restriction_dangerous_encouraged'}})

    def test_owner_scope_drops_a_lone_exists(self):
        self.assertIsNone(owner_scope({'exists': 'owner'}))

    def test_owner_scope_keeps_other_triggers(self):
        block = {'owner': {'is_at_war': 'yes'}, 'num_pops': '5'}
        self.assertIs(owner_scope(block), block)


class TestDemands(unittest.TestCase):
    # Shaped like 4.6's pop_faction_types/demands/*: a faction's demand script pulls in shared
    # ones in turn, and manifesti names `custodian` in the short form.
    SCRIPTS = {
        'pop_faction_types/demands/xenoist': """
            inline_script = { script = pop_faction_types/demands/global ETHIC = ethic_xenophile }
            inline_script = { script = pop_faction_types/demands/pleased FLAG = pro_xenoist }
            demand = { title = XENOIST_PASSIVE_STUDY }""",
        'pop_faction_types/demands/global': 'demand = { title = RULER_$ETHIC$ }',
        'pop_faction_types/demands/pleased': PLEASED,
        'pop_faction_types/demands/custodian': 'demand = { title = CUSTODIAN }',
        'pop_faction_types/actions/advocate_faction': 'demand = { title = NOT_A_DEMAND_SCRIPT }',
    }

    def titles(self, faction: str) -> list:
        data = Parser(tokenize(faction)).parse()
        return [d['title'] for d in _demands(data, self.SCRIPTS.get)]

    def test_nested_demand_scripts_are_followed_with_their_params(self):
        self.assertEqual(
            self.titles("""inline_script = { script = pop_faction_types/demands/xenoist }
                           inline_script = { script = pop_faction_types/actions/advocate_faction }"""),
            ['XENOIST_PASSIVE_STUDY', 'RULER_ethic_xenophile', 'FACTION_PLEASED_GC'])

    def test_the_short_form_is_followed(self):
        self.assertEqual(
            self.titles("""demand = { title = OWN }
                           inline_script = pop_faction_types/demands/custodian"""),
            ['OWN', 'CUSTODIAN'])


class TestFactionTextKeys(unittest.TestCase):
    def test_a_plain_faction_uses_its_key(self):
        self.assertEqual(_faction_text_keys('xenoist', {}), ('pft_xenoist', 'pft_xenoist_desc'))

    def test_a_secret_society_uses_its_swappable_default(self):
        # Shaped like inline_scripts/pop_faction_types/the_curtain.txt, called with ETHIC = xenophobe
        data = Parser(tokenize("""swappable_data = { default = {
            name = pft_the_curtain desc = pft_the_curtain_desc } }""")).parse()
        self.assertEqual(_faction_text_keys('the_curtain_xenophobe', data),
                         ('pft_the_curtain', 'pft_the_curtain_desc'))


class TestDemandCondition(unittest.TestCase):
    def cond(self, text):
        # inside a block, as in the game: at the top level `>=` does not parse as a comparison
        block = Parser(tokenize(f'potential = {{ {text} }}')).parse()['potential']
        return demand_condition(block, {}, {})

    def test_an_owner_block_beside_faction_conditions_is_followed(self):
        # the Cybernetic Creed demands (00_machine_age_traditionalist.txt, 4.6.0)
        self.assertEqual(
            self.cond('owner = { has_country_flag = cybernetic_creed_labor } support >= 0.1'),
            {'op': 'and', 'args': [
                {'leaf': 'has_country_flag', 'value': 'cybernetic_creed_labor'},
                {'leaf': 'support', 'cmp': '>=', 'value': '0.1'}]})

    def test_owner_blocks_inside_an_or_are_followed(self):
        self.assertEqual(
            self.cond('OR = { owner = { is_at_war = yes } owner? = { has_policy_flag = x } }'),
            {'op': 'or', 'args': [{'leaf': 'is_at_war', 'value': 'yes'},
                                  {'leaf': 'has_policy_flag', 'value': 'x'}]})

    def test_a_lone_owner_block_is_unwrapped(self):
        self.assertEqual(self.cond('exists = owner owner = { is_at_war = yes }'),
                         {'leaf': 'is_at_war', 'value': 'yes'})

    def test_other_scopes_stay_opaque(self):
        self.assertEqual(self.cond('capital_scope = { num_pops > 5 }'),
                         {'leaf': 'capital_scope', 'value': 'scope'})


class TestAttractionRules(unittest.TestCase):
    # shaped like ethic_materialist (common/ethics/00_ethics.txt, 4.5.2)
    ETHIC = """
    pop_attraction_tag = { desc = POP_ATTRACTION_ROBOT_RIGHTS_POS trigger = { has_policy_flag = ai_full_rights } }
    country_attraction = {
        base = 1
        modifier = { factor = 2 has_ethic = ethic_materialist }
        modifier = { factor = 1.5 has_federation = yes desc = FROM_FEDERATION }
        modifier = { exists = overlord mult = value:ethics_from_overlord|ETHIC|materialist| desc = FROM_OVERLORD }
    }
    """

    def test_tags_then_factors_with_their_conditions(self):
        rules = attraction_rules(Parser(tokenize(self.ETHIC)).parse())
        self.assertEqual([(r['kind'], r['desc'], r['factor']) for r in rules],
                         [('tag', 'POP_ATTRACTION_ROBOT_RIGHTS_POS', None), ('country', None, 2.0),
                          ('country', 'FROM_FEDERATION', 1.5), ('country', 'FROM_OVERLORD', None)])
        self.assertEqual(rules[1]['trigger'], {'has_ethic': 'ethic_materialist'})
        self.assertEqual(rules[3]['trigger'], {'exists': 'overlord'})
        self.assertTrue(rules[3]['factor_text'].startswith('value:ethics_from_overlord'))
        self.assertEqual([r['op'] for r in rules], [None, 'factor', 'factor', 'factor'])

    # 4.5.3 (beta 7793): the same rules as additions onto the base, the empire's block last
    ETHIC_453 = """
    country_attraction = {
        base = 1
        modifier = { add = 1 has_ethic = ethic_materialist }
        modifier = { add = -0.25 has_election_type = democratic desc = FROM_AUTHORITY }
        modifier = { exists = overlord add = value:ethics_from_overlord|ETHIC|materialist| desc = FROM_OVERLORD }
        modifier = { factor = 0 blocks_ethic_attraction = { ETHIC = materialist } desc = FROM_EMPIRE }
    }
    """

    def test_additions_and_factors_keep_their_operation(self):
        data = Parser(tokenize(self.ETHIC_453)).parse()
        rules = attraction_rules(data)
        self.assertEqual([(r['op'], r['factor'], r['factor_text'] is None) for r in rules],
                         [('add', 1.0, True), ('add', -0.25, True), ('add', None, False),
                          ('factor', 0.0, True)])
        self.assertEqual(rules[1]['trigger'], {'has_election_type': 'democratic'})
        self.assertTrue(rules[2]['factor_text'].startswith('value:ethics_from_overlord'))
        self.assertEqual(attraction_base(data), 1.0)

    # 4.5.3's count_councilors_with_ethic (common/script_values/01_script_values_paragon.txt)
    COUNCIL = """
    count_councilors_with_ethic = {
        base = 0
        complex_trigger_modifier = {
            trigger = count_owned_leader
            parameters = { limit = { OR = { is_ruler = yes is_councilor = yes } has_ethic = ethic_$ETHIC$ } }
            mult = @council_ethic_attraction
            mode = add
        }
    }
    """

    def test_the_council_value_is_a_base_and_an_amount_per_leader(self):
        block = Parser(tokenize(self.COUNCIL)).parse()['count_councilors_with_ethic']
        self.assertEqual(council_value(block, {'@council_ethic_attraction': 0.1}), (0.0, 0.1))
        self.assertIsNone(council_value(block, {}))  # the amount unknown: left a script value
        block['complex_trigger_modifier']['trigger'] = 'count_owned_pop_amount'
        self.assertIsNone(council_value(block, {'@council_ethic_attraction': 0.1}))

    def test_a_council_rule_counts_leaders_without_its_guard(self):
        rules = attraction_rules(Parser(tokenize("""
        country_attraction = {
            modifier = {
                add = value:count_councilors_with_ethic|ETHIC|egalitarian|
                check_variable_arithmetic = { which = value:count_councilors_with_ethic|ETHIC|egalitarian| value != 0 }
                desc = FROM_COUNCIL
            }
            modifier = {
                add = value:egalitarian_ethics_from_relations
                check_variable_arithmetic = { which = value:egalitarian_ethics_from_relations value != 0 }
            }
        }""")).parse(), {'count_councilors_with_ethic': (0.0, 0.1)})
        self.assertEqual({k: rules[0][k] for k in ('op', 'factor', 'factor_text', 'per', 'per_value', 'trigger')},
                         {'op': 'add', 'factor': 0.0, 'factor_text': None, 'per_value': 0.1, 'trigger': None,
                          'per': {'leaf': 'council_leader_ethic', 'value': 'ethic_egalitarian'}})
        # any other script value stays one the save cannot answer, with its condition
        self.assertEqual(rules[1]['factor_text'], 'value:egalitarian_ethics_from_relations')
        self.assertIsNone(rules[1]['per'])
        self.assertIn('check_variable_arithmetic', rules[1]['trigger'])

    def test_no_number_and_no_script_value_is_null_not_none_text(self):
        rules = attraction_rules(Parser(tokenize(
            'country_attraction = { modifier = { has_ethic = ethic_materialist } }')).parse())
        self.assertIsNone(rules[0]['factor_text'])


class TestAttractionStructured(unittest.TestCase):
    # the triggers of ethic_egalitarian's and ethic_materialist's pop_attraction_tags (4.5.2)
    def norm(self, text):
        block = Parser(tokenize(text)).parse()
        return normalize_trigger(block, {}, {}, attraction_structured({}, {}))

    def test_council_and_governor(self):
        self.assertEqual(self.norm("""owner = { any_owned_leader = { OR = { is_ruler = yes is_councilor = yes }
                                    has_ethic = ethic_egalitarian } }"""),
                         {'leaf': 'council_leader_ethic', 'value': 'ethic_egalitarian'})
        self.assertEqual(self.norm("any_owned_planet = { exists = leader leader = { has_ethic = ethic_egalitarian } }"),
                         {'leaf': 'governor_ethic', 'value': 'ethic_egalitarian'})

    def test_jobs_and_species(self):
        self.assertEqual(self.norm("num_assigned_jobs = { job = bureaucrat value > 0 }"),
                         {'leaf': 'assigned_jobs', 'value': 'bureaucrat'})
        self.assertEqual(self.norm("""any_owned_species = { OR = {
                                    has_living_standard = { type = living_standard_good country = root }
                                    has_trait = trait_decadent } }"""),
                         {'op': 'or', 'args': [
                             {'leaf': 'species_has_living_standard', 'value': 'living_standard_good'},
                             {'leaf': 'species_has_trait', 'value': 'trait_decadent'}]})

    def test_citizenship_and_slavery(self):
        self.assertEqual(self.norm("any_owned_species = { is_robotic = no NOT = { is_same_species = root } }"),
                         {'leaf': 'other_organic_species', 'value': 'yes'})
        self.assertEqual(self.norm("count_owned_species = { limit = { is_sapient = yes is_robotic = no "
                                   "NOT = { has_citizenship_type = { type = citizenship_full country = root } } } "
                                   "count = 0 }"),
                         {'leaf': 'all_organic_full_citizenship', 'value': 'yes'})
        self.assertEqual(self.norm("any_enslaved_species = { is_robotic = no }"),
                         {'leaf': 'enslaved_organic_species', 'value': 'yes'})

    def test_anything_else_stays_opaque(self):
        self.assertEqual(self.norm("any_owned_species = { is_robotic = no is_sapient = yes }"),
                         {'leaf': 'any_owned_species', 'value': 'scope'})


if __name__ == '__main__':
    unittest.main()
