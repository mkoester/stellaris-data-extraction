#!/usr/bin/env python3
"""Unit tests for zones (district specialisations): inline expansion, planet kinds, multipliers."""
import json
import unittest

from extractor.clausewitz import Parser, tokenize
from extractor.zones import (building_sets, expand_zone, inline_param_triggers, planet_kind,
                             zone_modifiers, _script_value_cases)


def parse(text: str) -> dict:
    return Parser(tokenize(text)).parse()


SCRIPTS = {
    'zones/shared_x': '''
        included_building_sets = { industrial }
        inline_script = { script = jobs/zone_x_add AMOUNT = $AMOUNT$ }
        planet_modifier = { zone_building_slots_add = 3 }
    ''',
    'jobs/zone_x_add': '''
        triggered_district_planet_modifier = {
            potential = { exists = owner owner = { is_gestalt = no }
                planet_is_habitat_equivalent = no planet_is_ecu_equivalent = no
                planet_is_ring_world_equivalent = no }
            job_foundry_add = $AMOUNT$
        }
        triggered_district_planet_modifier = {
            potential = { exists = owner owner = { is_gestalt = no } planet_is_habitat_equivalent = yes }
            job_foundry_add = $AMOUNT$
            mult = owner.value:hab_jobs
        }
        triggered_district_planet_modifier = {
            potential = { exists = owner owner = { is_regular_empire = yes } planet_is_ring_world_equivalent = yes }
            job_foundry_add = $AMOUNT$
            mult = 5
            mult = 0.2
        }
    ''',
}
VALUES = parse('hab_jobs = { base = 1 modifier = { add = 0.5 is_void_dweller_empire = yes } }'
               'hab_jobs_mult = { base = 0 add = value:hab_jobs mult = $MULT$ }')


class TestExpandZone(unittest.TestCase):
    def test_nested_inline_scripts_with_parameters(self):
        z = parse('z = { inline_script = { script = zones/shared_x AMOUNT = @jobs } zone_sets = { urban } }')['z']
        body = expand_zone(z, SCRIPTS.get)
        self.assertEqual(body['zone_sets'], ['urban'])
        self.assertEqual(body['included_building_sets'], ['industrial'])
        blocks = body['triggered_district_planet_modifier']
        self.assertEqual(len(blocks), 3)
        self.assertEqual(blocks[0]['job_foundry_add'], '@jobs')

    def test_missing_script_is_skipped(self):
        z = parse('z = { inline_script = { script = nowhere } icon = x }')['z']
        self.assertEqual(expand_zone(z, SCRIPTS.get), {'icon': 'x'})


class TestPlanetKind(unittest.TestCase):
    def test_all_three_no_is_a_plain_planet(self):
        p = parse('p = { exists = owner owner = { is_gestalt = no } planet_is_habitat_equivalent = no '
                  'planet_is_ecu_equivalent = no planet_is_ring_world_equivalent = no }')['p']
        self.assertEqual(planet_kind(p), ('planet', {'owner': {'is_gestalt': 'no'}}))

    def test_one_yes_names_the_kind(self):
        p = parse('p = { planet_is_ecu_equivalent = yes }')['p']
        self.assertEqual(planet_kind(p), ('ecumenopolis', None))

    def test_no_check_is_any_kind(self):
        p = parse('p = { exists = owner owner = { is_nomadic = yes } }')['p']
        self.assertEqual(planet_kind(p), (None, {'owner': {'is_nomadic': 'yes'}}))


class TestScriptValueCases(unittest.TestCase):
    def test_conditional_add(self):
        default, cases = _script_value_cases('owner.value:hab_jobs', VALUES, {}, {})
        self.assertEqual(default, 1.0)
        self.assertEqual(cases, [(1.5, {'leaf': 'is_void_dweller_empire', 'value': 'yes'})])

    def test_parameter_and_value_reference(self):
        default, cases = _script_value_cases('owner.value:hab_jobs_mult|MULT|5|', VALUES, {}, {})
        self.assertEqual(default, 5.0)
        self.assertEqual([v for v, _ in cases], [7.5])

    def test_unknown_value_is_none(self):
        self.assertIsNone(_script_value_cases('modifier:mining_district_housing_add', VALUES, {}, {}))


class TestZoneModifiers(unittest.TestCase):
    def rows(self):
        z = parse('z = { inline_script = { script = zones/shared_x AMOUNT = 100 } }')['z']
        return zone_modifiers(expand_zone(z, SCRIPTS.get), {}, VALUES, {})

    def test_rows_per_planet_kind_with_multipliers(self):
        got = [(r[2], r[3], r[4]) for r in self.rows()]
        self.assertEqual(got, [('zone_building_slots_add', 3.0, None),
                               ('job_foundry_add', 100.0, 'planet'),
                               ('job_foundry_add', 100.0, 'habitat'),
                               ('job_foundry_add', 100.0, 'ring_world')])  # 5 × 0.2

    def test_condition_and_void_dweller_case(self):
        habitat = self.rows()[2]
        self.assertEqual(json.loads(habitat[5]), {'leaf': 'is_gestalt', 'value': 'no'})
        self.assertEqual(json.loads(habitat[6]),
                         [{'if': {'leaf': 'is_void_dweller_empire', 'value': 'yes'}, 'value': 150.0}])
        self.assertEqual(self.rows()[1][1], 1)  # per district level


class TestBuildingSets(unittest.TestCase):
    def test_lists_and_triggered(self):
        z = parse('z = { included_building_sets = { harvest industrial } '
                  'triggered_buildings = { trigger = { owner? = { has_active_tenet = t } } '
                  'included_building_sets = { research } } }')['z']
        self.assertEqual(building_sets(z, {}, {}), {
            'include': ['harvest', 'industrial'],
            'triggered': [{'if': {'leaf': 'has_active_tenet', 'value': 't'}, 'include': ['research']}]})

    def test_none_named(self):
        self.assertIsNone(building_sets({'icon': 'x'}, {}, {}))


class TestInlineParamTriggers(unittest.TestCase):
    IDX = parse('has_tech_or_civic = { OR = { has_technology = $TECH$ has_functional_civic = yes } }')

    def test_parameterised_trigger_is_written_out(self):
        t = parse('u = { owner = { has_tech_or_civic = { TECH = tech_a } } }')['u']
        self.assertEqual(inline_param_triggers(t, self.IDX),
                         {'owner': {'AND': {'OR': {'has_technology': 'tech_a',
                                                   'has_functional_civic': 'yes'}}}})

    def test_if_chain_survives(self):
        t = parse('u = { if = { limit = { a = yes } b = yes } else = { has_tech_or_civic = { TECH = t } } }')['u']
        out = inline_param_triggers(t, self.IDX)
        self.assertEqual(out['if'].chain[0][0], 'else')
        self.assertIn('AND', out['if'].chain[0][1])


if __name__ == '__main__':
    unittest.main()
