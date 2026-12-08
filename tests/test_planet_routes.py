#!/usr/bin/env python3
"""Unit tests for how a planet class is reached (terraforming, decisions, megastructures)."""
import unittest

from extractor.clausewitz import Parser, tokenize
from extractor.planet_routes import planet_classes_made, scripted_effect_classes, terraform_energy


def parse(text: str) -> dict:
    return Parser(tokenize(text)).parse()


class TestPlanetClassesMade(unittest.TestCase):
    def test_change_pc_spawn_planet_and_scripted_effects(self):
        # 4.6.1: the Habitat Central Complex spawns its habitat through spawn_habitat_effect
        effects = scripted_effect_classes(parse(
            'spawn_habitat_effect = { spawn_planet = { class = "pc_habitat" location = x } }'
            ' wrapper_effect = { spawn_habitat_effect = { TARGET = y } }'))
        self.assertEqual(effects, {'spawn_habitat_effect': {'pc_habitat'},
                                   'wrapper_effect': {'pc_habitat'}})
        mega = parse('m = { on_build_complete = { if = { limit = { a = b } wrapper_effect = { } }'
                     ' else = { spawn_planet = { class = "pc_ringworld_habitable" } } } }')['m']
        self.assertEqual(planet_classes_made(mega, effects), {'pc_habitat', 'pc_ringworld_habitable'})
        dec = parse('d = { effect = { change_pc = pc_city } potential = { is_planet_class = pc_relic } }')['d']
        self.assertEqual(planet_classes_made(dec, effects), {'pc_city'})  # a trigger names none

    def test_terraform_energy_from_the_cost_script(self):
        link = parse('l = { resources = { category = terraforming inline_script = {'
                     ' script = terraform/triggered_costs ENERGY_COST = @gaiaCost } } }')['l']
        self.assertEqual(terraform_energy(link, {'@gaiaCost': 10000.0}), 10000.0)
        self.assertIsNone(terraform_energy({}, {}))


if __name__ == '__main__':
    unittest.main()
