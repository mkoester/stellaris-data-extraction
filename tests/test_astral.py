#!/usr/bin/env python3
"""Unit tests for astral actions and astral rift types."""
import unittest

from extractor.astral import action_costs, rift_row, scaled_cost
from extractor.clausewitz import Parser, tokenize


def parse(text: str) -> dict:
    return Parser(tokenize(text)).parse()


class TestScaledCost(unittest.TestCase):
    def test_astral_boost(self):  # 4.6.2 astral_planes_actions.txt
        self.assertEqual(
            scaled_cost('value:scaled_astral_action_cost|BASE|500|INCREASE|50|INCREASE_VARIABLE|'
                        'astral_boost_usage_count|MAX|1000|'),
            {'value': 'scaled_astral_action_cost', 'base': 500.0, 'increase': 50.0,
             'variable': 'astral_boost_usage_count', 'max': 1000.0})

    def test_lateral_artifacting_keeps_its_value_name(self):
        s = scaled_cost('value:lateral_artifacting_cost|BASE|1000|BASE_DAYS|3600|INCREASE|100|'
                        'INCREASE_VARIABLE|lateral_artifacting_usage_count|MAX|2000|')
        self.assertEqual((s['value'], s['base'], s['max'], s['base_days']),
                         ('lateral_artifacting_cost', 1000.0, 2000.0, 3600.0))

    def test_not_a_script_value(self):
        self.assertIsNone(scaled_cost(None))
        self.assertIsNone(scaled_cost('2'))


class TestActionCosts(unittest.TestCase):
    def test_two_cost_blocks_and_a_variable(self):  # Flash Forge: influence plus scaled threads
        a = parse('a = { activation_cost = { cost = { influence = 50 } cost = { astral_threads = @c '
                  'multiplier = value:scaled_astral_action_cost|BASE|500|INCREASE|50|'
                  'INCREASE_VARIABLE|x|MAX|1000| } } }')['a']
        costs = action_costs(a, {'@c': '1'}, {})
        self.assertEqual([c['resources'] for c in costs], [{'influence': 50.0}, {'astral_threads': 1.0}])
        self.assertIsNone(costs[0]['scaled'])
        self.assertEqual(costs[1]['scaled']['variable'], 'x')

    def test_conditional_costs(self):  # Astral Siphon: 700/800/900 by astral_siphon_unlocked
        a = parse('a = { activation_cost = { cost = { trigger = { check_variable = { which = s '
                  'value <= 0 } } astral_threads = 700 } cost = { trigger = { check_variable = { '
                  'which = s value = 1 } } astral_threads = 800 } } }')['a']
        costs = action_costs(a, {}, {})
        self.assertEqual([c['resources'] for c in costs], [{'astral_threads': 700.0}, {'astral_threads': 800.0}])
        self.assertEqual([c['when'] for c in costs], [{'variable': 's', 'op': '<=', 'value': 0.0},
                                                      {'variable': 's', 'op': '=', 'value': 1.0}])

    def test_other_cost_triggers_are_normalised(self):
        a = parse('a = { activation_cost = { cost = { trigger = { has_country_flag = f } '
                  'astral_threads = 700 } } }')['a']
        [c] = action_costs(a, {}, {})
        self.assertNotIn('variable', c['when'])

    def test_no_cost(self):
        self.assertEqual(action_costs({}, {}, {}), [])


class TestRiftRow(unittest.TestCase):
    def test_relic_and_settled_only(self):  # ancient_battlegrounds, 4.6.2
        r = rift_row('ancient_battlegrounds', parse(
            'r = { name = astral_rift_ancient_battlegrounds event_weight = { weight = 1 '
            'modifier = { factor = 0 is_nomadic = yes } } '
            'flags = { can_reward_relic r_daedalus_seal } event = astral_rift.200 }')['r'])
        self.assertEqual((r['relic'], r['settled_only'], r['randomized'], r['first_event']),
                         ('r_daedalus_seal', True, True, 'astral_rift.200'))

    def test_not_randomized(self):  # riftworld: the origin's own rift
        r = rift_row('riftworld', parse('r = { name = astral_rift_riftworld randomized = no '
                                        'flags = { riftworld_rift } event = astral_rift.1 }')['r'])
        self.assertEqual((r['randomized'], r['settled_only'], r['relic']), (False, False, None))


if __name__ == '__main__':
    unittest.main()
