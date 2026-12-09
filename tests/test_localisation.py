#!/usr/bin/env python3
"""Unit tests for localisation loading and text cleanup."""
import tempfile
import unittest
from pathlib import Path

from extractor.localisation import (_clean_loc, _dedup_adjacent, _fmt_scripted, concept_objects,
                                    concept_overrides, join_texts, ref_object, ref_tooltip,
                                    shown_alone,
                                    load_localisation, scripted_loc_jobs, set_scripted_loc,
                                    drop_empty_calls, empty_default_texts)


class TestFmtScripted(unittest.TestCase):
    def test_percent_zero_decimals(self):
        self.assertEqual(_fmt_scripted(-0.25, '%0'), '-25%')

    def test_decimal_places(self):
        self.assertEqual(_fmt_scripted(1.5, '1'), '1.5')

    def test_forced_sign(self):
        self.assertEqual(_fmt_scripted(2, '+0'), '+2')

    def test_default_two_decimals(self):
        self.assertEqual(_fmt_scripted(1.5, None), '1.50')


class TestDedupAdjacent(unittest.TestCase):
    def test_single_word_repeat(self):
        self.assertEqual(_dedup_adjacent('Official Official Capacity'),
                         'Official Capacity')

    def test_multi_word_repeat(self):
        self.assertEqual(_dedup_adjacent('Consumer Goods Consumer Goods'),
                         'Consumer Goods')

    def test_repeat_across_a_sentence_kept(self):
        # C.A.R.E. (ancrel.2062.a): "well." and "We'll" are no icon echo
        self.assertEqual(_dedup_adjacent("Very well. We'll see what we can do."),
                         "Very well. We'll see what we can do.")
        self.assertEqual(_dedup_adjacent('This... this is unforgivable.'),
                         'This... this is unforgivable.')

    def test_label_colon_still_collapses(self):
        self.assertEqual(_dedup_adjacent('Cost: Cost'), 'Cost')

    def test_no_repeat_untouched(self):
        self.assertEqual(_dedup_adjacent('Energy Credits from Jobs'),
                         'Energy Credits from Jobs')


class TestCleanLoc(unittest.TestCase):
    def test_key_expansion(self):
        self.assertEqual(_clean_loc('$greeting$ world', {'greeting': 'Hello'}),
                         'Hello world')

    def test_dotted_key_expansion(self):
        self.assertEqual(_clean_loc('$ancrel.21.name$ found', {'ancrel.21.name': 'Ruined World'}),
                         'Ruined World found')

    def test_colour_codes_stripped(self):
        self.assertEqual(_clean_loc('§YShiny§! text', {}), 'Shiny text')

    def test_command_tags_dropped(self):
        self.assertEqual(_clean_loc('[This.GetName] rules', {}), 'rules')

    def test_resource_icon_rendered(self):
        self.assertEqual(_clean_loc('£unity£ Produced per 100', {}),
                         'Unity Produced per 100')

    def test_decoration_icon_dropped(self):
        self.assertEqual(_clean_loc('£trigger_yes£ Allowed', {}), 'Allowed')

    def test_icon_name_deduped_against_label(self):
        self.assertEqual(_clean_loc('£official£ Official Capacity', {}),
                         'Official Capacity')

    def test_concept_tag_resolves_via_loc(self):
        loc = {'tech_lasers': 'Lasers'}
        self.assertEqual(_clean_loc("['technology:tech_lasers'] unlocked", loc),
                         'Lasers unlocked')

    def test_scripted_variable_formatting(self):
        out = _clean_loc('Costs $@cost|%0$', {}, variables={'@cost': -0.25})
        self.assertEqual(out, 'Costs -25%')

    def test_keep_newlines_separates_rules(self):
        out = _clean_loc('- Rule one\\n- Rule two', {}, keep_newlines=True)
        self.assertEqual(out, 'Rule one\nRule two')

    def test_a_tag_opening_a_line_is_no_indent(self):
        # 4.5.2 UNEMPLOYED_PRODUCE_UNITY (Social Welfare's tooltip): the dropped icon's space
        # used to fold the line into the one above, "Happiness., Civilians produce Unity"
        loc = {'job_civilian_plural': 'Civilians'}
        out = _clean_loc('Happiness§!.\\n\\n§Y[civilian.GetIcon]\u00a0[civilian.GetNamePlural]§! '
                         'produce Unity', loc, keep_newlines=True)
        self.assertEqual(out, 'Happiness.\nCivilians produce Unity')

    def test_a_pop_category_scope_name(self):
        # 4.6 mod_pop_cat_worker_bonus_workforce_mult: "Job Efficiency for $WORKERS_NO_ICON$",
        # [pop_cat_worker.GetNamePlural]; read as a job, it came out "Job Efficiency for"
        loc = {'WORKERS_NO_ICON': '[pop_cat_worker.GetNamePlural]',
               'pop_cat_worker_plural': 'Workers', 'pop_cat_ruler': 'Elite', 'planet': 'Planet'}
        self.assertEqual(_clean_loc('Job Efficiency for $WORKERS_NO_ICON$', loc),
                         'Job Efficiency for Workers')
        self.assertEqual(_clean_loc('[pop_cat_ruler.GetIcon] [pop_cat_ruler.GetName]', loc),
                         'Elite')
        # any other scope is the game's runtime object: never a loc key's text
        self.assertEqual(_clean_loc('On [planet.GetName]', loc), 'On')

    def test_an_icon_opening_a_line_is_no_indent(self):
        # 4.5.2 DYSTOPIAN_LIVING_STANDARDS_POP_EFFECTS: a stratum's icon (dropped) opens a line
        loc = {'WORKERS': '£pop_cat_worker£\u00a0$pop_cat_worker_plural$',
               'pop_cat_worker_plural': 'Workers'}
        out = _clean_loc('deficit.\\n\\n$WORKERS$ have §R-200%§! Happiness', loc,
                         keep_newlines=True)
        self.assertEqual(out, 'deficit.\nWorkers have -200% Happiness')

    def test_four_spaces_indent_a_sub_item(self):
        loc = {'t': '    '}
        out = _clean_loc('Starting Technologies:\\n$t$Lasers\\n$t$Shields', loc, keep_newlines=True)
        self.assertEqual(out, 'Starting Technologies: Lasers, Shields')

    def test_an_indented_line_under_no_header_is_its_own_rule(self):
        # 4.6.1 origin_tooltip_mechanists_effects: "Robot Pops: 800" then an indented trait line
        loc = {'t': '    '}
        out = _clean_loc('- Robot Pops: 800\\n$t$- Mechanical Trait: Adaptive Frames', loc,
                         keep_newlines=True)
        self.assertEqual(out, 'Robot Pops: 800\nMechanical Trait: Adaptive Frames')

    def test_a_line_without_colon_heads_its_indented_items(self):
        # 4.6.1 identity_copy: modifiers indented under "Mechanical Pops"; a sentence heads none
        loc = {'t': '    '}
        self.assertEqual(_clean_loc('Mechanical Pops\\n$t$Happiness: -5%', loc, keep_newlines=True),
                         'Mechanical Pops, Happiness: -5%')
        self.assertEqual(_clean_loc('Gain the tree.\\n$t$Requires a slot', loc, keep_newlines=True),
                         'Gain the tree.\nRequires a slot')

    def test_an_icon_in_a_concepts_name_is_dropped(self):
        loc = {'tech_powered_exoskeletons': 'Powered Exoskeletons'}
        raw = ("Techs: ['concept_powered_exoskeletons', £engineering_research£ "
               "$tech_powered_exoskeletons$] and ['concept_robots', "
               "£mod_planet_jobs_robotic_produces_mult£ Robot] Pops")
        self.assertEqual(_clean_loc(raw, loc), 'Techs: Powered Exoskeletons and Robot Pops')


class TestRefs(unittest.TestCase):
    loc = {'building_robot_assembly_plant': 'Robot Assembly Plant',
           'trait_auto_mod_robotic': 'Adaptive Frames',
           'concept_robot_assembly_plant': '$building_robot_assembly_plant$',
           'concept_robot_assembly_plant_desc': '- Jobs: §G+100§!\\n\\n§LA factory.§!',
           'trait_auto_mod_robotic_desc': 'Robots adapt.',
           'job_executive': 'Executive', 'job_executive_plural': 'Executives',
           'job_executive_effect_desc': 'Executives make §YTrade§!',
           'job_foundry_plural': 'Metallurgists'}

    def test_concepts_and_jobs_named_in_a_text_are_recorded(self):
        refs: list[tuple[str, str]] = []
        _clean_loc("Homeworld: ['concept_robot_assembly_plant', £building£ Robot Assembly Plant]"
                   "\\nTrait: ['trait:trait_auto_mod_robotic']"
                   "\\n£job_executive£ §Y$job_executive_plural$§! and [foundry.GetNamePlural]",
                   self.loc, keep_newlines=True, refs=refs)
        self.assertEqual(sorted(set(refs)), [('Adaptive Frames', 'trait:trait_auto_mod_robotic'),
                                             ('Executive', 'job:executive'),
                                             ('Executives', 'job:executive'),
                                             ('Metallurgists', 'job:foundry'),
                                             ('Robot Assembly Plant', 'concept_robot_assembly_plant')])

    def test_a_jobs_name_ref_is_recorded(self):
        # 4.6.1 civic_tooltip_hive_catalytic_processing_effects: [x.GetIcon] §Y$job_x_plural$§!
        refs: list[tuple[str, str]] = []
        _clean_loc('[alloy_drone.GetIcon] §Y$job_alloy_drone_plural$§! are replaced',
                   {'job_alloy_drone_plural': 'Alloy Drones'}, refs=refs)
        self.assertEqual(refs, [('Alloy Drones', 'job:alloy_drone')])

    def test_a_name_seen_only_inside_a_longer_one_is_not_shown_alone(self):
        labels = ['Executive', 'Executives', 'Robot', 'Robot Assembly Plant']
        text = 'Robot Pops: 800\nHomeworld: Robot Assembly Plant\nExecutives are replaced'
        self.assertFalse(shown_alone('Executive', labels, text))
        self.assertTrue(shown_alone('Executives', labels, text))
        self.assertTrue(shown_alone('Robot', labels, text))
        self.assertFalse(shown_alone('Robot', labels, 'Homeworld: Robot Assembly Plant'))

    def test_tooltip_of_a_concept_an_override_and_a_job(self):
        overrides = {'concept_adaptive_frames': 'trait:trait_auto_mod_robotic'}
        self.assertEqual(ref_tooltip('concept_robot_assembly_plant', self.loc, overrides),
                         'Jobs: +100\nA factory.')
        self.assertEqual(ref_tooltip('concept_adaptive_frames', self.loc, overrides),
                         'Robots adapt.')
        self.assertEqual(ref_tooltip('trait:trait_auto_mod_robotic', self.loc, overrides),
                         'Robots adapt.')
        self.assertEqual(ref_tooltip('job:executive', self.loc, overrides), 'Executives make Trade')
        self.assertIsNone(ref_tooltip('concept_unknown', self.loc, overrides))

    def test_job_icons_before_a_phrase_name_a_job_group(self):
        # 4.6.1 civic_tooltip_catalytic_processing_effects
        loc = {'job_foundry': 'Metallurgist', 'job_artisan': 'Artisan',
               'job_foundry_plural': 'Metallurgists', 'job_artisan_plural': 'Artisans'}
        refs: list[tuple[str, str]] = []
        _clean_loc('[foundry.GetIcon] [artisan.GetIcon] §YIndustrial Jobs§! have upkeep', loc,
                   refs=refs)
        self.assertEqual(refs, [('Industrial Jobs', 'jobs:foundry,artisan')])
        self.assertEqual(ref_tooltip('jobs:foundry,artisan', loc, {}), 'Metallurgists, Artisans')

    def test_a_buildings_name_ref_is_recorded(self):
        # 4.6.1 civic_tooltip_catalytic_processing_corporate_effects
        loc = {'building_private_shipyards': 'Private Military Industries',
               'building_private_shipyards_desc': 'Ships.'}
        refs: list[tuple[str, str]] = []
        _clean_loc('The £building£ §Y$building_private_shipyards$§! Corporate Building', loc,
                   refs=refs)
        self.assertEqual(refs, [('Private Military Industries',
                                 'building:building_private_shipyards')])

    def test_the_object_behind_a_ref(self):
        objects = concept_objects({
            'concept_robot_assembly_plant': {
                'icon': '"gfx/interface/icons/buildings/building_robot_assembly_plant.dds"'},
            'concept_powered_exoskeletons': {
                'icon': 'gfx/interface/icons/technologies/tech_powered_exoskeletons.dds'},
            'concept_roboticist': {'icon': 'gfx/interface/icons/jobs/job_roboticist.dds'},
            'concept_adaptive_frames': {'icon': 'gfx/interface/icons/traits/x.dds',
                                        'tooltip_override': 'trait:trait_auto_mod_robotic'},
            'concept_x': {'tooltip_override': 'edict:edict_x'},
            'concept_robots': {'icon': 'gfx/interface/icons/governments/robots.dds'}})
        self.assertEqual(ref_object('concept_robot_assembly_plant', objects),
                         'building:building_robot_assembly_plant')
        self.assertEqual(ref_object('concept_powered_exoskeletons', objects),
                         'technology:tech_powered_exoskeletons')
        self.assertEqual(ref_object('concept_roboticist', objects), 'job:roboticist')
        self.assertEqual(ref_object('concept_adaptive_frames', objects),
                         'trait:trait_auto_mod_robotic')
        self.assertEqual(ref_object('technology:tech_x', objects), 'technology:tech_x')
        self.assertEqual(ref_object('jobs:foundry,artisan', objects), 'jobs:foundry,artisan')
        self.assertIsNone(ref_object('concept_robots', objects))
        self.assertIsNone(ref_object('concept_x', objects))

    def test_concept_overrides_reads_tooltip_override(self):
        self.assertEqual(concept_overrides({
            'concept_a': {'icon': 'x.dds', 'tooltip_override': 'trait:trait_a'},
            'concept_b': {'icon': 'y.dds'},
            'concept_c': {'tooltip_override': '"building:building_c"'}}),
            {'concept_a': 'trait:trait_a', 'concept_c': 'building:building_c'})


class TestLoadLocalisation(unittest.TestCase):
    def write_and_load(self, content: str) -> dict[str, str]:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'test_l_english.yml').write_text(content, encoding='utf-8')
            return load_localisation(Path(d))

    def test_quotes_inside_a_value_are_text(self):
        loc = self.write_and_load('l_english:\n'
                                  ' miracle_cream: ""Ageless" Miracle Cream"\n'
                                  ' a: "So-called "Ghost Signal" here" # a "quoted" comment\n'
                                  ' b:0 "plain"\n')
        self.assertEqual(loc['miracle_cream'], '"Ageless" Miracle Cream')
        self.assertEqual(loc['a'], 'So-called "Ghost Signal" here')
        self.assertEqual(loc['b'], 'plain')

    def test_basic_entries(self):
        labels = self.write_and_load('l_english:\n key1:0 "Label One"\n key2:1 "Label Two"\n')
        self.assertEqual(labels['key1'], 'Label One')
        self.assertEqual(labels['key2'], 'Label Two')

    def test_highest_version_wins(self):
        # a mod's key:0 against the game's key:2 (Sort Those Buildings, 4.6.1): the game's text
        labels = self.write_and_load('l_english:\n key:0 "key Placeholder"\n key:2 "Real"\n')
        self.assertEqual(labels['key'], 'Real')
        labels = self.write_and_load('l_english:\n key:0 "First"\n key:0 "Second"\n')
        self.assertEqual(labels['key'], 'First')  # a tie: the first read

    def test_single_ref_resolved_one_level(self):
        labels = self.write_and_load('l_english:\n alias:0 "$target$"\n target:0 "Real Label"\n')
        self.assertEqual(labels['alias'], 'Real Label')

    def test_ref_chain_resolved_whatever_the_order(self):
        labels = self.write_and_load(
            'l_english:\n a:0 "$b$"\n b:0 "$c$"\n c:0 "Real"\n z:0 "$y$"\n y:0 "$x$"\n x:0 "End"\n')
        self.assertEqual([labels[k] for k in 'abcxyz'], ['Real', 'Real', 'Real', 'End', 'End', 'End'])

    def test_ref_to_a_dotted_key_resolved(self):
        # 4.5.4 omnirelic_site: "$ancrel.21.name$" → "Ruined World"
        labels = self.write_and_load(
            'l_english:\n omnirelic_site:0 "$ancrel.21.name$"\n ancrel.21.name:0 "Ruined World"\n')
        self.assertEqual(labels['omnirelic_site'], 'Ruined World')

    def test_ref_cycle_dropped(self):
        labels = self.write_and_load('l_english:\n a:0 "$b$"\n b:0 "$a$"\n')
        self.assertEqual(labels, {})

    def test_empty_label_kept_a_ref_to_it_dropped(self):
        labels = self.write_and_load('l_english:\n empty:0 ""\n alias:0 "$empty$"\n')
        self.assertEqual(labels, {'empty': ''})

    def test_unresolvable_ref_dropped(self):
        labels = self.write_and_load('l_english:\n alias:0 "$missing$"\n')
        self.assertNotIn('alias', labels)


class TestScriptedLocJobs(unittest.TestCase):
    def tearDown(self):
        set_scripted_loc({})

    def test_default_then_first_variant_jobs_only(self):
        texts = [
            {'name': 'GetResearcherPlural', 'text': [{'localization_key': 'job_brain_drone_plural'}],
             'default': 'job_researcher_plural'},
            {'name': 'GetMinerPlural', 'text': [{'localization_key': 'job_miner_plural'},
                                                {'localization_key': 'job_mining_drone_plural'}]},
            {'name': 'GetRulerTitle', 'default': 'ruler_title'},
        ]
        self.assertEqual(scripted_loc_jobs(texts), {'GetResearcherPlural': 'job_researcher_plural',
                                                    'GetMinerPlural': 'job_miner_plural'})

    def test_clean_loc_resolves_job_command(self):
        set_scripted_loc({'GetResearcherPluralWithIcon': 'job_researcher_plural_with_icon'})
        loc = {'job_researcher_plural_with_icon': '£job_researcher£ Researchers',
               'mod_x': 'Amenities Produced per 100 $res$', 'res': '[GetResearcherPluralWithIcon]'}
        self.assertEqual(_clean_loc('$mod_x$: +200', loc), 'Amenities Produced per 100 Researchers: +200')
        self.assertEqual(_clean_loc('[GetUnknown] left', loc), 'left')



class TestIconEcho(unittest.TestCase):
    """An icon rendered as a word is dropped when the clause repeats that word."""

    def test_icon_before_an_adjective_and_its_noun(self):
        self.assertEqual(_clean_loc('Assimilating £pop£ §HOrganic Pops§! now generates.', {}),
                         'Assimilating Organic Pops now generates.')

    def test_multi_word_gap_and_other_icons(self):
        self.assertEqual(_clean_loc('Remove £blocker£ Natural Blockers', {}),
                         'Remove Natural Blockers')
        self.assertEqual(_clean_loc('£district£ Mining Districts: +1', {}), 'Mining Districts: +1')

    def test_icon_kept_when_it_is_the_only_mention(self):
        self.assertEqual(_clean_loc('£pop£ is enslaved', {}), 'Pop is enslaved')
        self.assertEqual(_clean_loc('£unity£ Produced per 100', {}), 'Unity Produced per 100')

    def test_echo_does_not_cross_clause_punctuation(self):
        self.assertEqual(_clean_loc('£pop£ gained: 3 pops', {}), 'Pop gained: 3 pops')


class TestJoinTexts(unittest.TestCase):
    def test_a_restated_line_appears_once(self):
        # Shaped like tr_cybernetics_assimilator_modular_cybernetics_tt / _tt_2.
        first = 'Machine Points also apply to Cybernetic species.'
        self.assertEqual(join_texts([first, first + '\nSpecies Modification Cost: -50%']),
                         first + '\nSpecies Modification Cost: -50%')

    def test_empty_inputs(self):
        self.assertIsNone(join_texts([None, '']))


class TestConceptTags(unittest.TestCase):
    def test_policy_option_link_names_the_option(self):
        loc = {'trade_policy_knowledge_exchange': 'Knowledge Exchange'}
        self.assertEqual(_clean_loc("the ['policy:trade_policy:trade_policy_knowledge_exchange'] policy",
                                    loc), 'the Knowledge Exchange policy')


if __name__ == '__main__':
    unittest.main()


class TestEmptyDefaultTexts(unittest.TestCase):
    # 4.6.2, common/scripted_loc/15_scripted_loc_nomads.txt and main_2_l_english.yml
    NOMAD = {'name': 'GetNomadResearchAgreementExcavationText',
             'text': {'trigger': {'is_nomadic': 'yes'},
                      'localization_key': 'nomad_research_agreement_excavation_desc'},
             'default': 'EMPTY_STRING'}

    def test_only_empty_defaults_with_conditional_cases(self):
        texts = [self.NOMAD,
                 {'name': 'GetRulerTitle', 'text': [{'trigger': {}, 'localization_key': 'a'}],
                  'default': 'ruler_title'},
                 {'name': 'GetAlways', 'text': [{'localization_key': 'b'}], 'default': 'EMPTY_STRING'}]
        self.assertEqual(empty_default_texts(texts), {'GetNomadResearchAgreementExcavationText'})

    def test_drop_calls_scoped_and_bare(self):
        loc = {'ACTION_FORM_RESEARCH_AGREEMENT_TYPE_DESC':
               'Form a Research Agreement with this Empire.[Actor.GetNomadResearchAgreementExcavationText]'
               '[Recipient.GetNomadResearchAgreementExcavationText]',
               'other': '[Actor.GetName] keeps [GetNomadResearchAgreementExcavationText]its name'}
        n = drop_empty_calls(loc, empty_default_texts([self.NOMAD]))
        self.assertEqual(n, 2)
        self.assertEqual(loc['ACTION_FORM_RESEARCH_AGREEMENT_TYPE_DESC'],
                         'Form a Research Agreement with this Empire.')
        self.assertEqual(loc['other'], '[Actor.GetName] keeps its name')
