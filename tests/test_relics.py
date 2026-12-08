#!/usr/bin/env python3
"""Unit tests for the `relic` tables: every relic, not only a precursor's."""
import unittest

from extractor.clausewitz import Parser, tokenize
from extractor.precursors import extract_relics


class _Writes:
    def __init__(self):
        self.rows: list[tuple[str, tuple]] = []

    def execute(self, sql, params):
        self.rows.append((sql.split()[4], params))


# r_the_defragmentor (common/relics/relics.txt, 4.6.1 beta), shortened to one passive block
RELICS = """
@triumph_duration = 3600
r_the_defragmentor = {
    activation_duration = @triumph_duration
    triggered_country_modifier = {
        potential = { is_machine_empire = no }
        modifier = { planet_pops_robotics_upkeep_mult = -0.10 }
    }
    active_effect = {
        add_modifier = { modifier = "relic_defragmentor" days = @triumph_duration }
        custom_tooltip = relic_triumph_cooldown
    }
}
"""
STATIC = {'relic_defragmentor': {'country_energy_produces_mult': '0.2'}}


class TestExtractRelics(unittest.TestCase):
    def test_a_relic_outside_the_precursors(self):
        w = _Writes()
        n = extract_relics(Parser(tokenize(RELICS)).parse(), STATIC, {}, {},
                           {'r_the_defragmentor': 'The Defragmentor'}, w)
        self.assertEqual(n, 1)
        by = {}
        for table, params in w.rows:
            by.setdefault(table, []).append(params)
        self.assertEqual(by['relic'][0][:2], ('r_the_defragmentor', 'The Defragmentor'))
        self.assertEqual(by['relic'][0][5], 3600)   # the cooldown, from the file's @variable
        self.assertEqual(by['relic_modifier'],
                         [('r_the_defragmentor', 'planet_pops_robotics_upkeep_mult', -0.1,
                           'is_machine_empire = no', 0)])
        self.assertEqual(by['relic_active_modifier'],
                         [('r_the_defragmentor', 'country_energy_produces_mult', 0.2, None, 0)])


if __name__ == '__main__':
    unittest.main()
