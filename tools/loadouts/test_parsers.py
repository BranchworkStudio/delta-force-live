"""python3 -m unittest test_parsers  (from tools/loadouts; no network, writes nothing).

Pins own.py's pure helpers: price(), weapon_of(), credited_to(), clean_label(), iso() and the
sheet parser. A test marked expectedFailure names a bug that is still in the code."""
import json, os, unittest
import own

GUNS = json.load(open(os.path.join(own.HERE, 'guns.json')))
CODE = 'M4A1-Operations-ABCDEFGHIJKLMNOPQ'
BARE = 'AAAAAAAAAAAAAAAAAAAA'


class Price(unittest.TestCase):
    def test_the_forms_the_docstring_lists(self):
        for text, want in [('~1500k', '~1.5M'), ('$250k', '250K'), ('1.2M', '1.2M'),
                           ('300k beam', '300K'), ('580K', '580K'), ('1000k', '1M'),
                           ('2 mil', '2M'), ('10 million', '10M'), ('1,5m', '1.5M')]:
            self.assertEqual(own.price(text), want, text)

    def test_no_price_is_none(self):
        for text in ('', None, 'beam', '800kg', '5km', '1500'):
            self.assertIsNone(own.price(text), text)

    @unittest.expectedFailure
    def test_bug_a_thousands_comma_is_read_as_a_decimal_point(self):
        # BUG: '1,250k' becomes '1.25K' (one thousand times too small).
        self.assertTrue(own.price('1,250k').endswith('M'), own.price('1,250k'))

    @unittest.expectedFailure
    def test_bug_one_decimal_drops_the_second_digit(self):
        # BUG: '%.1f' turns 1.25M into '1.2M' and 2.05M into '2M', so the card shows another price.
        self.assertEqual(own.price('$1.25m'), '1.25M')


class WeaponOf(unittest.TestCase):
    def test_the_code_prefix_wins_with_or_without_class_words(self):
        self.assertEqual(own.weapon_of(GUNS, 'M4A1 Assault Rifle', 'MP5'), 'M4A1')
        self.assertEqual(own.weapon_of(GUNS, 'VSSMarksmanRifle', ''), 'VSS')
        self.assertEqual(own.weapon_of(GUNS, 'barrett', ''), 'M82')

    def test_a_label_picks_the_longest_gun_name(self):
        self.assertEqual(own.weapon_of(GUNS, '', 'M700 sniper'), 'M700')
        self.assertEqual(own.weapon_of(GUNS, '', 'MK47 budget'), 'MK47')

    def test_a_label_with_no_gun_is_none(self):
        self.assertIsNone(own.weapon_of(GUNS, '', 'budget build'))

    @unittest.expectedFailure
    def test_bug_an_alias_inside_an_ordinary_word_guesses_a_gun(self):
        # BUG: aliases match as substrings, so 'Survival' -> AS Val, 'rainbow' -> Compound Bow,
        # 'scarecrow' -> SCAR-H. A bare code with such a label is filed under the wrong gun
        # instead of being dropped.
        for label in ('Survival', 'best value', 'rainbow', 'scarecrow'):
            self.assertIsNone(own.weapon_of(GUNS, '', label), label)


class Credited(unittest.TestCase):
    def test_a_code_with_a_name_in_brackets_is_credited(self):
        self.assertEqual(own.credited_to(CODE + ' (Larry)'), 'Larry')
        self.assertEqual(own.credited_to(BARE + '(SomeKindaDog)'), 'SomeKindaDog')

    def test_the_extraction_mode_brackets_are_not_a_person(self):
        self.assertIsNone(own.credited_to('M4A1-Operations (Extraction Mode)-ABCDEFGHIJKLMNO'))
        self.assertEqual(own.CODE.match('M4A1-Operations (Extraction Mode)-ABCDEFGHIJKLMNO').group(2),
                         'Operations (Extraction Mode)')

    def test_brackets_after_something_that_is_not_a_code_are_not_a_credit(self):
        self.assertIsNone(own.credited_to('M4A1 (budget)'))


class CleanLabel(unittest.TestCase):
    def test_the_gun_and_class_words_go(self):
        self.assertEqual(own.clean_label('M4A1 ( High Tier )', 'M4A1'), 'High Tier')
        self.assertEqual(own.clean_label('AS Val AR', 'AS Val'), '')
        self.assertEqual(own.clean_label('Bow', 'Compound Bow'), '')
        self.assertEqual(own.clean_label('x' * 100, 'M4A1'), 'x' * 60)


class Iso(unittest.TestCase):
    def test_us_dates_only(self):
        self.assertEqual(own.iso('01/13/2025'), '2025-01-13')
        self.assertEqual(own.iso(' 1/2/25 '), '2025-01-02')
        self.assertIsNone(own.iso('13/01/2025'))
        self.assertIsNone(own.iso(''))


class Sheet(unittest.TestCase):
    def test_a_mode_row_sets_the_mode_for_bare_codes_and_a_full_code_keeps_its_own(self):
        txt = 'Warfare\nBest M4A1,%s\nM4A1,%s\n' % (CODE, BARE)
        rows = own.parse_sheet(txt, GUNS, {'id': 'x', 'mode': 'operations'})
        self.assertEqual([(r['code'], r['mode']) for r in rows], [(CODE, 'operations'), (BARE, 'warfare')])
        self.assertEqual(rows[0]['note'], 'Best')

    def test_a_credited_code_is_dropped_and_ends_the_label_walk(self):
        txt = 'M4A1 mine,%s (Larry),%s\n' % (BARE, CODE)
        rows = own.parse_sheet(txt, GUNS, {'id': 'x'})
        self.assertEqual(rows[0], {'drop': 'credited to Larry'})
        self.assertEqual(rows[1]['code'], CODE)
        self.assertEqual(rows[1]['tags'], [])

    def test_a_tag_on_every_build_is_removed(self):
        txt = 'M4A1 a,Meta,%s\nM4A1 b,Meta,%s\n' % (CODE, BARE)
        rows = own.parse_sheet(txt, GUNS, {'id': 'x'})
        self.assertEqual([r['tags'] for r in rows], [[], []])

    def test_headed_sheet_without_its_header_drops_everything(self):
        rows = own.parse_sheet('a,b\n1,2\n', GUNS, {'id': 'x', 'cols': {'code': 'Code', 'note': 'Build'}})
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]['drop'].startswith('header row not found'))


if __name__ == '__main__':
    unittest.main()
