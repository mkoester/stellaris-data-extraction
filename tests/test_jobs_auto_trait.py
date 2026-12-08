#!/usr/bin/env python3
"""Unit tests for a job's auto_trait_prio (auto-modding traits)."""
import unittest

from extractor.clausewitz import Parser, tokenize
from extractor.jobs import auto_trait_prio


def parse(text: str) -> dict:
    return Parser(tokenize(text)).parse()


class TestAutoTraitPrio(unittest.TestCase):
    def test_follows_the_jobs_inline_scripts(self):
        # 4.6.1: jobs/automodding_priority_trade, called from the job's own block
        scripts = {'jobs/automodding_priority_trade': parse(
            'auto_trait_prio = { trait_thrifty trait_robot_trading_algorithms }')}
        jdef = parse('job = { category = specialist inline_script = "jobs/automodding_priority_trade" }')['job']
        self.assertEqual(auto_trait_prio(jdef, lambda n: scripts.get(n, {})),
                         ['trait_thrifty', 'trait_robot_trading_algorithms'])

    def test_a_job_without_one_has_none(self):
        jdef = parse('job = { category = worker }')['job']
        self.assertEqual(auto_trait_prio(jdef, lambda n: {}), [])


if __name__ == '__main__':
    unittest.main()
