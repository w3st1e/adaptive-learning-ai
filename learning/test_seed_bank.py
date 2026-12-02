from django.test import SimpleTestCase

from learning.management.commands.seed_linear_equations import BANK, _validate_bank


class SeedBankTests(SimpleTestCase):
    def test_bank_has_one_correct_answer_and_matching_explanation(self):
        _validate_bank()
        self.assertEqual(sum(len(skill["questions"]) for skill in BANK), 68)
