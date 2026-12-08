#!/usr/bin/env python3
"""Unit tests for the pure federation helpers (and unlock_keys' federation modes)."""
import unittest

from extractor.clausewitz import Parser, tokenize
from extractor.diplomacy import ai_weight_model
from extractor.federations import (FEDERATION_LEAVES, action_desc_keys, action_title_keys,
                                   block_keys, economy_rows, enact_cohesion, free_cases, scoped_text, flag, law_types,
                                   level_perks, never_available, perk_effect_keys)
from extractor.traditions import unlock_keys
from extractor.triggers import ai_trigger, normalize_trigger


def block(text: str):
    return Parser(tokenize(f"x = {{ {text} }}")).parse()['x']


IDX = {'is_militarist': block('OR = { has_ethic = ethic_militarist is_fanatic_militarist = yes }'),
       'is_fanatic_militarist': block('has_ethic = ethic_fanatic_militarist')}


class TestUnlockKeysFederation(unittest.TestCase):
    def test_ethic_scripted_trigger_expanded(self):
        b = block('OR = { custom_tooltip = { fail_text = x is_militarist = yes } '
                  'has_active_tradition = tr_unyielding_federations_finish }')
        self.assertEqual(unlock_keys(b, IDX, FEDERATION_LEAVES),
                         ['ethic_militarist', 'ethic_fanatic_militarist',
                          'tr_unyielding_federations_finish'])

    def test_default_leaves_ignore_ethics_and_civics(self):
        b = block('is_militarist = yes has_valid_civic = civic_x has_tradition = tr_a')
        self.assertEqual(unlock_keys(b, IDX), ['tr_a'])

    def test_negated_collects_only_inside_not(self):
        b = block('has_valid_civic = civic_merchant_guilds '
                  'custom_tooltip = { NOT = { has_valid_civic = civic_barbaric_despoilers } } '
                  'NOR = { has_civic = civic_a AND = { has_civic = civic_b } }')
        self.assertEqual(unlock_keys(b, IDX, FEDERATION_LEAVES), ['civic_merchant_guilds'])
        self.assertEqual(unlock_keys(b, IDX, FEDERATION_LEAVES, negated=True),
                         ['civic_barbaric_despoilers', 'civic_a', 'civic_b'])


class TestLevelPerks(unittest.TestCase):
    def test_order_xp_and_variables(self):
        levels = block('level_2 = { perks = { b c } } '
                       'level_1 = { experience = @xp perks = { a } } '
                       'not_a_level = { perks = { z } }')
        self.assertEqual(level_perks(levels, {'@xp': 1200.0}),
                         [(1, 1200.0, ['a']), (2, None, ['b', 'c'])])


class TestLawTypes(unittest.TestCase):
    def test_positive_only(self):
        self.assertEqual(law_types(block('has_federation_type = hegemony_federation'), {}),
                         ['hegemony_federation'])
        self.assertEqual(law_types(block(
            'NOT = { has_federation_type = imperial_loyalists_federation }'), {}), [])
        self.assertEqual(law_types(block('OR = { has_federation_type = a has_federation_type = b }'), {}),
                         ['a', 'b'])


class TestNeverAvailable(unittest.TestCase):
    def test_always_no(self):
        self.assertTrue(never_available(normalize_trigger(block('always = no'))))
        self.assertFalse(never_available(normalize_trigger(block('always = yes'))))
        self.assertFalse(never_available(None))


class TestPerkEffectKeys(unittest.TestCase):
    def test_tooltip_then_block_descriptions_deduplicated(self):
        d = block('custom_tooltip = tip members_modifier = { description = eff x = 1 } '
                  'leader_modifier = { description = eff y = 2 } federation_modifier = { z = 1 }')
        self.assertEqual(perk_effect_keys(d), ['tip', 'eff'])


if __name__ == '__main__':
    unittest.main()


class TestAiTrigger(unittest.TestCase):
    def test_federation_scope_opened(self):
        t = ai_trigger(block('is_federation_leader = no federation = { federation_cohesion < 90 '
                             'has_federation_law = centralization_minimal }'))
        self.assertEqual(t, {'op': 'and', 'args': [
            {'leaf': 'is_federation_leader', 'value': 'no'},
            {'op': 'and', 'args': [
                {'leaf': 'federation.federation_cohesion', 'cmp': '<', 'value': '90'},
                {'leaf': 'federation.has_federation_law', 'value': 'centralization_minimal'}]}]})

    def test_relative_power_structured(self):
        self.assertEqual(ai_trigger(block('relative_power = { who = from value >= superior }')),
                         {'leaf': 'relative_power', 'which': 'from', 'cmp': '>=',
                          'value': 'superior'})

    def test_nested_and_other_scopes(self):
        t = ai_trigger(block('from = { has_ai_personality = x } any_owned_species = { a = b }'))
        self.assertEqual(t['args'], [{'leaf': 'from.has_ai_personality', 'value': 'x'},
                                     {'leaf': 'any_owned_species', 'value': 'scope'}])


class TestLawHelpers(unittest.TestCase):
    def test_enact_cohesion(self):
        self.assertEqual(enact_cohesion(block('on_enact = { if = { limit = { a = b } } '
                                              'add_cohesion = -10 }'), {}), -10)
        self.assertIsNone(enact_cohesion(block('on_enact = { a = b }'), {}))

    def test_flag(self):
        self.assertEqual([flag('yes'), flag('no'), flag(None)], [1, 0, None])

    def test_weight_labels(self):
        b = block('ai_weight = { base = 0 modifier = { desc = d_pos add = 26 } '
                  'modifier = { add = 10 is_authoritarian = yes } }')
        m = ai_weight_model(b, {}, ai_trigger, {'d_pos': 'Generally positive'}.get)
        self.assertEqual(m['modifiers'], [
            {'factor': None, 'add': 26.0, 'trigger': None, 'label': 'Generally positive'},
            {'factor': None, 'add': 10.0, 'label': None,
             'trigger': {'leaf': 'is_authoritarian', 'value': 'yes'}}])

    def test_acceptance_block(self):
        b = block('ai_acceptance = { modifier = { add = 50 desc = k } }')
        m = ai_weight_model(b, {}, ai_trigger, lambda k: None, 'ai_acceptance')
        self.assertEqual(m['modifiers'][0]['label'], 'k')

    def test_subtract_is_negative_add(self):
        b = block('ai_acceptance = { modifier = { subtract = 1000 is_x = yes } }')
        m = ai_weight_model(b, {}, ai_trigger, None, 'ai_acceptance')
        self.assertEqual(m['modifiers'], [{'factor': None, 'add': -1000.0,
                                           'trigger': {'leaf': 'is_x', 'value': 'yes'}}])

    def test_unresolved_subtract_is_unknown(self):
        # a mod's `subtract = value:num_defensive_pacts_times_25` (Workshop 3822416286)
        b = block('ai_acceptance = { modifier = { subtract = value:x is_x = yes } }')
        m = ai_weight_model(b, {}, ai_trigger, None, 'ai_acceptance')
        self.assertIsNone(m['modifiers'][0]['add'])


class TestDiplomacyHelpers(unittest.TestCase):
    def test_action_loc_keys(self):
        self.assertEqual(action_title_keys('action_insult'), ['ACTION_INSULT_TITLE', 'action_insult'])
        self.assertEqual(action_title_keys('action_offer_federation_association_status'),
                         ['ACTION_OFFER_FEDERATION_ASSOCIATION_STATUS_TITLE',
                          'ACTION_OFFER_FEDERATION_ASSOCIATION_TITLE',
                          'action_offer_federation_association_status'])
        self.assertEqual(action_desc_keys('action_embassy'),
                         ['ACTION_EMBASSY_TYPE_DESC', 'ACTION_EMBASSY_DESC'])

    def test_scoped_text(self):
        loc = {'A': 'We will form a $P$ with the [Actor.GetName].', 'P': "['concept_x', Pact]"}
        self.assertTrue(scoped_text('$A$', loc))
        self.assertFalse(scoped_text('Form a $P$ with this Empire.', loc))

    def test_economy_rows(self):
        b = block('research_agreement = { trigger = { has_research_agreement = FROM } '
                  'resources = { category = research_agreements upkeep = { influence = @x } } } '
                  'rivalry = { trigger = { has_rival = FROM } '
                  'resources = { category = rivalries produces = { influence = 0.5 } cost = { energy = 9 } } } '
                  'rivalry = { trigger = { has_rival = FROM } resources = { produces = { unity = 1 } } }')
        rows = economy_rows('per_relation', b, {'@x': 0.25})
        self.assertEqual([(k, c, kind, r, a) for k, _, c, kind, r, a in rows],
                         [('research_agreement', 'research_agreements', 'upkeep', 'influence', 0.25),
                          ('rivalry', 'rivalries', 'produces', 'influence', 0.5),
                          ('rivalry', None, 'produces', 'unity', 1.0)])
        self.assertEqual(rows[0][1], {'has_research_agreement': 'FROM'})

    def test_free_cases(self):
        t = block('has_research_agreement = FROM NOR = { AND = { has_federation = yes '
                  'federation = { has_federation_perk = diplomacy_upkeep_1 } '
                  'federation = { any_member = { is_same_value = FROM } } } '
                  'has_free_research_pact_with = { TARGET = FROM } }')
        self.assertEqual(free_cases(t), [[['has_federation_perk', 'diplomacy_upkeep_1']],
                                         [['has_free_research_pact_with', None]]])
        idx = {'has_free_research_pact_with': block(
            'federation? = { any_member = { is_same_value = $TARGET$ } '
            'OR = { has_federation_perk = p has_federation_law = l } }')}
        self.assertEqual(free_cases(t, idx), [[['has_federation_perk', 'diplomacy_upkeep_1']],
                                              [['has_federation_perk', 'p']],
                                              [['has_federation_law', 'l']]])
        self.assertEqual(free_cases(block('has_rival = FROM')), [])

    def test_block_keys(self):
        b = block('exists = this OR = { AND = { is_nomadic = yes has_research_agreement = from.x } '
                  'from = { solar_system = { NOT = { exists = owner } } } }')
        self.assertEqual(block_keys(b), ['AND', 'NOT', 'OR', 'exists', 'from',
                                         'has_research_agreement', 'is_nomadic', 'solar_system'])
