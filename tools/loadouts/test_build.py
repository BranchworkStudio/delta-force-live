"""python3 -m unittest test_build  (from tools/loadouts; no network).

Pins what the unattended morning job does to the site: pages.py, which writes and deletes folders
under docs/, and build.py's refusals. Everything runs in a temp copy of the layout; build.py runs
as a subprocess there, because importing it would run it against this checkout.
A test marked expectedFailure names a bug that is still in the code."""
import json, os, shutil, subprocess, sys, tempfile, time, unittest
import pages

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, '..', '..', 'docs', 'loadouts', 'index.html')


def code(i):
    return 'M4A1-Operations-%015d' % i


class Pages(unittest.TestCase):
    def setUp(self):
        self.docs = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.docs, 'loadouts'))
        shutil.copy(TEMPLATE, os.path.join(self.docs, 'loadouts', 'index.html'))
        self.saved = pages.DOCS, pages.TEMPLATE
        pages.DOCS, pages.TEMPLATE = self.docs, os.path.join(self.docs, 'loadouts', 'index.html')

    def tearDown(self):
        pages.DOCS, pages.TEMPLATE = self.saved
        shutil.rmtree(self.docs)

    def folder(self, name, text):
        os.makedirs(os.path.join(self.docs, name))
        open(os.path.join(self.docs, name, 'index.html'), 'w').write(text)

    def test_assign_skips_reserved_taken_and_foreign_names(self):
        self.folder('handmade', '<!doctype html>\nnot generated')
        creators = {'a': dict(name='Admin'), 'b': dict(name='Lei-ssik'), 'c': dict(name='leissik'),
                    'd': dict(name='HandMade'), 'e': dict(name='Roguemonkey Jr.', page='old/')}
        pages.assign(creators)
        self.assertEqual({k: c.get('page') for k, c in creators.items()},
                         {'a': None, 'b': 'leissik/', 'c': None, 'd': None, 'e': 'roguemonkeyjr/'})

    def test_write_makes_pages_and_a_forward_for_a_different_id(self):
        creators = pages.assign({'medow': dict(name='SammyMedows')})
        made = pages.write(creators, [dict(creator='medow', weapon='M4A1')])
        self.assertEqual(made, ['medow', 'sammymedows'])
        page = open(os.path.join(self.docs, 'sammymedows', 'index.html')).read()
        self.assertIn(pages.MARK, page[:400])
        self.assertIn('window.DF_LOADOUTS_CREATOR = "medow"', page)
        self.assertIn('url=../sammymedows/', open(os.path.join(self.docs, 'medow', 'index.html')).read())

    def test_write_deletes_only_its_own_folders(self):
        self.folder('gone', '<!doctype html>\n' + pages.MARK + '\nold creator')
        self.folder('handmade', '<!doctype html>\nnot generated')
        # Pinned: 'ours' means the marker is in the first 400 characters, so a hand-made copy of a
        # generated page that kept the marker line is deleted too.
        self.folder('copied', '<!doctype html>\n<!-- a copy -->\n' + pages.MARK)
        pages.write({}, [])
        self.assertEqual(sorted(os.listdir(self.docs)), ['handmade', 'loadouts'])

    def test_write_does_not_overwrite_a_foreign_folder(self):
        self.folder('poach', 'hand written')
        pages.write({'poach': dict(name='POACH', page='poach/')}, [])
        self.assertEqual(open(os.path.join(self.docs, 'poach', 'index.html')).read(), 'hand written')

    def test_names_are_escaped(self):
        creators = pages.assign({'x': dict(name='<b>X&Y</b>')})
        pages.write(creators, [])
        page = open(os.path.join(self.docs, 'bxyb', 'index.html')).read()
        self.assertNotIn('<b>X', page)
        self.assertIn('&lt;b&gt;X&amp;Y', page)

    @unittest.expectedFailure
    def test_bug_a_backslash_in_a_name_breaks_the_title(self):
        # BUG: page() passes the title to re.sub as a replacement string, so '\' is read as an
        # escape ('Dr\Gun' raises "bad escape \G"). The description uses a lambda and is safe.
        creators = pages.assign({'x': dict(name='Dr\\Gun')})
        pages.write(creators, [])
        self.assertIn('<title>Dr\\Gun', open(os.path.join(self.docs, 'drgun', 'index.html')).read())


class Build(unittest.TestCase):
    """build.py in a temp tree with two 'sheet' creators whose pages we write ourselves."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.tools = os.path.join(self.root, 'tools', 'loadouts')
        os.makedirs(os.path.join(self.tools, 'raw', 'own'))
        for f in ('build.py', 'own.py', 'pages.py', 'guns.json'):
            shutil.copy(os.path.join(HERE, f), self.tools)
        json.dump([dict(id=i, name=i.title(), source=i, parser='sheet', ext='csv', fetch='', page='https://example.org/' + i)
                   for i in ('alpha', 'beta')], open(os.path.join(self.tools, 'creators.json'), 'w'))
        os.makedirs(os.path.join(self.root, 'docs', 'loadouts'))
        shutil.copy(TEMPLATE, os.path.join(self.root, 'docs', 'loadouts', 'index.html'))
        self.out = os.path.join(self.root, 'docs', 'data', 'loadouts.json')
        self.meta = os.path.join(self.root, 'docs', 'data', 'loadouts-meta.json')

    def tearDown(self):
        shutil.rmtree(self.root)

    def page(self, cid, first, n):
        open(os.path.join(self.tools, 'raw', 'own', cid + '.csv'), 'w').write(
            ''.join('M4A1 build %d,%s\n' % (i, code(i)) for i in range(first, first + n)))

    def drop(self, cid):
        os.remove(os.path.join(self.tools, 'raw', 'own', cid + '.csv'))

    def run_build(self):
        return subprocess.run([sys.executable, 'build.py'], cwd=self.tools, capture_output=True, text=True)

    def status(self):
        return json.load(open(self.meta))['status']

    def builds(self):
        return json.load(open(self.out))['builds']

    def test_first_run_writes_the_file_and_the_pages(self):
        self.page('alpha', 0, 10); self.page('beta', 100, 10)
        r = self.run_build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.status(), 'written')
        self.assertEqual(len(self.builds()), 20)
        self.assertTrue(os.path.isfile(os.path.join(self.root, 'docs', 'alpha', 'index.html')))

    def test_same_pages_again_leave_the_build_file_byte_for_byte(self):
        self.page('alpha', 0, 10); self.page('beta', 100, 10)
        self.run_build()
        before = open(self.out, 'rb').read()
        r = self.run_build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.status(), 'unchanged')
        self.assertEqual(open(self.out, 'rb').read(), before)

    @unittest.expectedFailure
    def test_bug_an_unchanged_morning_still_rewrites_the_meta_file(self):
        # BUG (audit 2026-12-01 #5): write_meta stamps a new `built` on 'unchanged', so the
        # workflow commits and redeploys every day although its comment says a quiet morning
        # makes no commit.
        self.page('alpha', 0, 10); self.page('beta', 100, 10)
        self.run_build(); self.run_build()
        before = open(self.meta, 'rb').read()
        time.sleep(1.1)
        self.run_build()
        self.assertEqual(open(self.meta, 'rb').read(), before)

    def test_nothing_parsed_and_no_old_file_is_refused(self):
        r = self.run_build()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.status(), 'refused')
        self.assertFalse(os.path.exists(self.out))

    def test_losing_more_than_40_percent_is_refused_and_the_old_file_stays(self):
        self.page('alpha', 0, 10); self.page('beta', 100, 10)
        self.run_build()
        before = open(self.out, 'rb').read()
        self.page('alpha', 0, 1); self.page('beta', 100, 1)
        r = self.run_build()
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.status(), 'refused')
        self.assertEqual(open(self.out, 'rb').read(), before)

    def test_current_behaviour_every_page_down_is_a_green_unchanged(self):
        # Pinned, not a bug by design: collect() keeps a silent creator's old builds, so a morning
        # where every fetch failed ends 'unchanged' with exit 0. Only meta.skipped shows it.
        self.page('alpha', 0, 10); self.page('beta', 100, 10)
        self.run_build()
        self.drop('alpha'); self.drop('beta')
        r = self.run_build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.status(), 'unchanged')
        self.assertEqual(json.load(open(self.meta))['skipped'],
                         {'kept from the last run: alpha': 10, 'kept from the last run: beta': 10,
                          'not fetched: alpha': 1, 'not fetched: beta': 1})

    def test_current_behaviour_a_page_that_half_parses_loses_builds_under_the_guard(self):
        # Pinned: a creator whose page parses to 1 of their 10 builds drops the other 9 without a
        # refusal, because the old builds are only kept when a page gives nothing at all and the
        # 60% guard counts the whole file (21 of 30 is above it).
        self.page('alpha', 0, 10); self.page('beta', 100, 20)
        self.run_build()
        self.page('alpha', 0, 1)
        r = self.run_build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.status(), 'written')
        self.assertEqual(sum(b['creator'] == 'alpha' for b in self.builds()), 1)

    def test_a_removed_creator_loses_its_page(self):
        self.page('alpha', 0, 10); self.page('beta', 100, 10)
        self.run_build()
        json.dump([dict(id='beta', name='Beta', source='beta', parser='sheet', ext='csv', fetch='', page='https://example.org/beta')],
                  open(os.path.join(self.tools, 'creators.json'), 'w'))
        self.page('beta', 100, 15)
        r = self.run_build()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.root, 'docs', 'alpha')))
        self.assertTrue(os.path.exists(os.path.join(self.root, 'docs', 'beta')))


if __name__ == '__main__':
    unittest.main()
