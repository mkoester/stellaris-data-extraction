#!/usr/bin/env python3
"""Unit tests for the pure Shroud helpers."""
import unittest

from extractor.clausewitz import Parser, tokenize
from extractor.shroud import (accord_cost, calling_tiers, effect_tooltips, fill_count, position,
                              requirement_key, rgb_hex, tier_counter)


def parse(text: str) -> dict:
    return Parser(tokenize(text)).parse()


class TestShroudHelpers(unittest.TestCase):
    def test_colour_as_hex(self):
        self.assertEqual(rgb_hex(parse('c = { 0.125 0.608 0.208 1 }')['c']), '#209b35')
        self.assertIsNone(rgb_hex('red'))

    def test_tiers_numbered_from_first_tier_with_variables(self):
        c = parse('x = { first_tier = 2 tier = { attunement = @t2 } tier = { attunement = 300 } }')['x']
        self.assertEqual(calling_tiers(c, {'@t2': 200.0}), [(2, 200.0), (3, 300.0)])

    def test_a_single_tier(self):
        c = parse('x = { tier = { attunement = 100 } }')['x']
        self.assertEqual(calling_tiers(c, {}), [(1, 100.0)])

    def test_position(self):
        self.assertEqual(position(parse('p = { position = { x = 0 y = -1 } }')['p']), (0.0, -1.0))
        self.assertEqual(position({}), (None, None))

    def test_a_tiers_counter_and_its_target(self):
        t = parse('t = { attunement = 100 counter = { po_build_army = { max = @n } } }')['t']
        self.assertEqual(tier_counter(t, {'@n': 5.0}), ('po_build_army', 5))
        self.assertEqual(tier_counter({}, {}), (None, None))

    def test_the_requirement_text_singular_or_plural_with_its_target(self):
        self.assertEqual(requirement_key('po_build_army', 1), 'po_build_army')
        self.assertEqual(requirement_key('po_build_army', 5), 'po_build_army_plural')
        self.assertEqual(fill_count('Build Armies: ($INDEX$/$MAX$)', 5), 'Build Armies: (5)')

    # shaped like 4.6.2 the_cradle_of_souls' active accords (common/patrons/patron_types.txt)
    def test_an_active_accords_tooltip_and_cost(self):
        a = parse('a = { cooldown = 3600 activation_cost = { cost = { sr_zro = 50 } } effect = {'
                  ' if = { limit = { is_gestalt = yes } custom_tooltip = X_TT_gestalt }'
                  ' else = { custom_tooltip = X_TT }'
                  ' hidden_effect = { custom_tooltip = HIDDEN } } }')['a']
        self.assertEqual(effect_tooltips(a['effect']), ['X_TT'])
        self.assertEqual(accord_cost(a, {}), {'sr_zro': 50.0})
        self.assertEqual(effect_tooltips(parse('e = { custom_tooltip = G_gestalt }')['e']),
                         ['G_gestalt'])


if __name__ == '__main__':
    unittest.main()
