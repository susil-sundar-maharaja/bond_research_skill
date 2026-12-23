"""downloads.py gathers the public documents a browser saved for one ISIN (ticket 20)."""

import contextlib
import datetime
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                                       "scripts"))
sys.path.insert(0, SCRIPTS)

import downloads  # noqa: E402
import run  # noqa: E402
from tests.fakeweb import make_fetcher  # noqa: E402

FOUND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "risk",
                     "INE081A08314.json")

ISIN = "INE296A07RS9"


class DownloadsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.home = os.path.join(self.root, "my home")
        os.mkdir(self.home)
        env = mock.patch.dict(os.environ, {"HOME": self.home, "USERPROFILE": self.home})
        env.start()
        self.addCleanup(env.stop)
        self.source = downloads.browser_downloads()
        os.makedirs(self.source)
        self.reports = os.path.join(self.root, "reports")
        self.folder = os.path.join(self.reports, "downloads", ISIN)

    def save(self, name, text="x", folder=None):
        path = os.path.join(folder or self.source, name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = downloads.main(list(args) + ["--report-dir", self.reports])
        return code, out.getvalue(), err.getvalue()

    def test_the_folder_is_in_the_home_folder(self):
        self.assertEqual(self.source, os.path.join(
            self.home, ".cache", "indian-bond-analyzer", "downloads"))

    def test_finished_files_are_moved_and_printed(self):
        self.save("b.pdf")
        self.save("a.pdf")
        code, out, _ = self.run_cli(ISIN)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [os.path.join(self.folder, "a.pdf"),
                                            os.path.join(self.folder, "b.pdf")])
        self.assertEqual(os.listdir(self.source), [])

    def test_a_named_file_from_elsewhere_is_copied_and_the_original_stays(self):
        other = self.save("c.pdf", "reader bytes", folder=self.root)
        code, out, err = self.run_cli(ISIN, other)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), os.path.join(self.folder, "c.pdf"))
        with open(other) as f:
            self.assertEqual(f.read(), "reader bytes")
        with open(os.path.join(self.folder, "c.pdf")) as f:
            self.assertEqual(f.read(), "reader bytes")
        self.assertIn("Copied; the original is still at {}".format(other), err)

    def test_a_named_file_with_the_same_bytes_already_there_is_not_copied_again_or_deleted(self):
        other = self.save("c.pdf", "same", folder=self.root)
        self.run_cli(ISIN, other)
        code, out, err = self.run_cli(ISIN, other)
        self.assertEqual(code, 0)
        self.assertEqual(os.listdir(self.folder), ["c.pdf"])
        self.assertTrue(os.path.isfile(other))
        self.assertNotIn("Copied;", err)  # nothing new was copied
        self.assertIn("Already copied; the original is still at {}".format(other), err)

    def test_the_same_file_named_twice_is_collected_once(self):
        other = self.save("c.pdf", folder=self.root)
        code, out, err = self.run_cli(ISIN, other, other)
        self.assertEqual(code, 0, err)
        self.assertEqual(os.listdir(self.folder), ["c.pdf"])
        self.assertEqual(len(out.splitlines()), 1)
        self.assertTrue(os.path.isfile(other))

    def test_a_file_named_that_is_in_the_skills_own_folder_is_collected_once(self):
        mine = self.save("a.pdf")
        code, out, err = self.run_cli(ISIN, mine, mine)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip(), os.path.join(self.folder, "a.pdf"))
        self.assertEqual(os.listdir(self.source), [])

    def test_a_missing_file_named_in_the_skills_own_folder_is_one_line_and_exit_1(self):
        mine = self.save("a.pdf")
        typo = os.path.join(self.source, "typo.pdf")
        code, out, err = self.run_cli(ISIN, typo)
        self.assertEqual(code, 1)
        self.assertEqual(err.strip(), "Not a file, so not copied: {}".format(typo))
        self.assertEqual(out.strip(), os.path.join(self.folder, "a.pdf"))
        self.assertFalse(os.path.exists(mine))

    def test_an_old_file_named_from_the_skills_own_folder_is_cleaned_not_collected(self):
        mine = self.save("a.pdf")
        self.age(mine, hours=3)
        code, out, _ = self.run_cli(ISIN, mine)
        self.assertEqual((code, out), (0, ""))  # old leftovers are cleaned, not collected

    def test_a_file_that_cannot_be_moved_is_one_line_and_the_others_still_are(self):
        self.save("a.pdf", "1")
        self.save("b.pdf", "2")
        real = downloads._move

        def flaky(source, folder, copy=False):
            if source.endswith("a.pdf"):
                raise OSError(13, "denied")
            return real(source, folder, copy)

        with mock.patch.object(downloads, "_move", flaky):
            code, out, err = self.run_cli(ISIN)
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), os.path.join(self.folder, "b.pdf"))
        self.assertEqual(len([l for l in err.splitlines() if "a.pdf" in l]), 1)
        self.assertNotIn("Traceback", err)

    def test_an_old_leftover_that_cannot_be_deleted_is_one_line_and_exit_1(self):
        self.age(self.save("old.pdf"), hours=3)
        self.save("b.pdf")
        with mock.patch.object(os, "remove", side_effect=OSError(13, "denied")):
            code, out, err = self.run_cli(ISIN)
        self.assertEqual(code, 1)
        self.assertIn("old.pdf", err)
        self.assertEqual(out.strip(), os.path.join(self.folder, "b.pdf"))

    def test_a_linked_browser_folder_is_left_alone(self):
        real = os.path.join(self.root, "real")
        os.mkdir(real)
        keep = self.save("a.pdf", folder=real)
        old = self.save("old.pdf", folder=real)
        self.age(old, hours=3)
        os.rmdir(self.source)
        os.symlink(real, self.source)
        code, out, _ = self.run_cli(ISIN)
        self.assertEqual((code, out), (0, ""))
        self.assertTrue(os.path.isfile(keep))
        self.assertTrue(os.path.isfile(old))

    def test_a_file_exactly_two_hours_old_is_kept(self):
        path = self.save("a.pdf")
        now = os.path.getmtime(path) + 2 * 3600
        with mock.patch.object(downloads.time, "time", return_value=now):
            code, out, _ = self.run_cli(ISIN)
        self.assertEqual((code, out.strip()), (0, os.path.join(self.folder, "a.pdf")))

    def test_a_file_named_again_when_it_is_already_there_is_kept(self):
        self.save("a.pdf")
        self.run_cli(ISIN)
        path = os.path.join(self.folder, "a.pdf")
        code, out, _ = self.run_cli(ISIN, path)
        self.assertEqual((code, out.strip()), (0, path))
        self.assertTrue(os.path.isfile(path))

    def test_an_older_file_of_the_reader_is_never_taken(self):
        # What is moved here is deleted after the report, so only files of this run may be.
        old = self.save("my tax papers.pdf", folder=self.root)
        self.age(old, hours=3)
        code, out, err = self.run_cli(ISIN, old)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("my tax papers.pdf", err)
        self.assertTrue(os.path.isfile(old))

    def age(self, path, hours):
        then = os.path.getmtime(path) - hours * 3600
        os.utime(path, (then, then))

    def test_only_a_pdf_or_a_zip_is_taken_from_elsewhere(self):
        photo, pdf = self.save("photo.jpg", folder=self.root), self.save("A.PDF", folder=self.root)
        code, out, err = self.run_cli(ISIN, photo, pdf)
        self.assertEqual((code, out.strip()), (1, os.path.join(self.folder, "A.PDF")))
        self.assertIn("photo.jpg", err)
        self.assertTrue(os.path.isfile(photo))

    def test_what_an_earlier_run_left_behind_is_not_taken_for_this_isins_document(self):
        self.age(self.save("other issuer.pdf"), hours=3)
        self.save("mine.pdf")
        code, out, _ = self.run_cli(ISIN)
        self.assertEqual((code, out.strip()), (0, os.path.join(self.folder, "mine.pdf")))
        self.assertEqual(os.listdir(self.source), [])  # the skill's own folder does not fill up

    def test_a_missing_file_fails_but_the_others_still_move(self):
        self.save("a.pdf")
        code, out, err = self.run_cli(ISIN, os.path.join(self.root, "nope.pdf"), self.root)
        self.assertEqual(code, 1)
        self.assertIn("nope.pdf", err)
        self.assertEqual(out.strip(), os.path.join(self.folder, "a.pdf"))

    def test_unfinished_hidden_directory_and_link_files_stay(self):
        self.save("a.pdf.crdownload")
        self.save("b.TMP")
        self.save("c.part")
        self.save(".hidden.pdf")
        os.mkdir(os.path.join(self.source, "sub"))
        target = self.save("t.pdf", folder=self.root)
        os.symlink(target, os.path.join(self.source, "link.pdf"))
        code, out, err = self.run_cli(ISIN)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertEqual(len(os.listdir(self.source)), 6)
        for name in ("a.pdf.crdownload", "b.TMP", "c.part"):
            self.assertIn(name, err)
        self.assertIn("Still being saved", err)

    def test_the_same_bytes_are_kept_once_and_other_bytes_are_kept_both(self):
        self.save("a.pdf", "one")
        self.run_cli(ISIN)
        self.save("a.pdf", "one")
        self.run_cli(ISIN)
        self.assertEqual(os.listdir(self.folder), ["a.pdf"])
        self.assertEqual(os.listdir(self.source), [])
        self.save("a.pdf", "two")
        self.save("a.pdf", "three", folder=self.root)
        code, out, _ = self.run_cli(ISIN, os.path.join(self.root, "a.pdf"))
        self.assertEqual(sorted(os.listdir(self.folder)), ["a (2).pdf", "a (3).pdf", "a.pdf"])
        self.assertEqual(len(out.splitlines()), 3)

    def test_a_bad_isin_is_a_usage_error_and_touches_nothing(self):
        self.save("a.pdf")
        for bad in ("../x", "INE296A07RS", "INE296A07RS99", "INE296A07R S", "INE296A07RS\n"):
            code, out, err = self.run_cli(bad)
            self.assertEqual(code, 2, bad)
            self.assertEqual(out, "")
        self.assertEqual(os.listdir(self.source), ["a.pdf"])
        self.assertFalse(os.path.exists(self.reports))

    def test_a_lower_case_isin_is_upper_cased(self):
        self.save("a.pdf")
        code, out, _ = self.run_cli(ISIN.lower())
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith(self.folder))

    def test_no_browser_folder_gives_an_empty_list(self):
        os.rmdir(self.source)
        code, out, _ = self.run_cli(ISIN)
        self.assertEqual((code, out), (0, ""))

    def test_moving_works_across_file_systems(self):
        self.save("a.pdf", "x")
        with mock.patch.object(os, "rename", side_effect=OSError(18, "cross-device")), \
                mock.patch.object(os, "replace", side_effect=OSError(18, "cross-device")):
            code, out, _ = self.run_cli(ISIN)
        self.assertEqual(code, 0)
        self.assertEqual(os.listdir(self.folder), ["a.pdf"])
        self.assertEqual(os.listdir(self.source), [])


class ClearTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.reports = os.path.join(tmp.name, "reports")
        self.root = tmp.name

    def make(self, isin, name="a.pdf"):
        folder = os.path.join(self.reports, "downloads", isin)
        os.makedirs(folder)
        open(os.path.join(folder, name), "w").close()
        return folder

    def test_only_that_isin_is_deleted_and_an_empty_downloads_folder_goes(self):
        mine, other = self.make(ISIN), self.make("INE000000000")
        self.assertIsNone(downloads.clear(self.reports, ISIN))
        self.assertFalse(os.path.exists(mine))
        self.assertTrue(os.path.isdir(other))
        self.assertIsNone(downloads.clear(self.reports, "INE000000000"))
        self.assertFalse(os.path.exists(os.path.join(self.reports, "downloads")))
        self.assertTrue(os.path.isdir(self.reports))

    def test_other_things_in_downloads_stay(self):
        self.make(ISIN)
        keep = os.path.join(self.reports, "downloads", "notes.txt")
        open(keep, "w").close()
        self.assertIsNone(downloads.clear(self.reports, ISIN))
        self.assertTrue(os.path.exists(keep))

    def test_nothing_to_delete_is_fine(self):
        self.assertIsNone(downloads.clear(self.reports, ISIN))

    def test_a_link_is_never_followed(self):
        real = os.path.join(self.root, "real")
        os.makedirs(os.path.join(real, ISIN))
        os.makedirs(self.reports)
        os.symlink(real, os.path.join(self.reports, "downloads"))
        self.assertIn("link", downloads.clear(self.reports, ISIN))
        self.assertTrue(os.path.isdir(os.path.join(real, ISIN)))
        os.unlink(os.path.join(self.reports, "downloads"))
        os.makedirs(os.path.join(self.reports, "downloads"))
        os.symlink(real, os.path.join(self.reports, "downloads", ISIN))
        self.assertIn("link", downloads.clear(self.reports, ISIN))
        self.assertTrue(os.path.isdir(os.path.join(real, ISIN)))

    def test_a_bad_isin_deletes_nothing(self):
        folder = self.make(ISIN)
        self.assertIsNotNone(downloads.clear(self.reports, "../downloads"))
        self.assertTrue(os.path.isdir(folder))


class RunClearsTest(unittest.TestCase):
    """run.py deletes the saved documents only after a report was saved from a facts file."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.reports = os.path.join(self.dir, "reports")
        self.mine = os.path.join(self.reports, "downloads", "INE081A08314")
        self.other = os.path.join(self.reports, "downloads", "INE000000000")
        for folder in (self.mine, self.other):
            os.makedirs(folder)
        self.req = os.path.join(self.dir, "requirements.txt")
        open(self.req, "w").close()

    def call(self, argv):
        fetcher, _ = make_fetcher({}, os.path.join(self.dir, "cache"))
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = run.main(["INE081A08314", "--out", os.path.join(self.dir, "b.json"),
                             "--report-dir", self.reports] + argv, fetcher=fetcher,
                            requirements_path=self.req, today=datetime.date(2026, 12, 17))
        return code, err.getvalue()

    def test_a_saved_report_from_a_facts_file_deletes_only_this_isins_documents(self):
        code, err = self.call(["--found", FOUND])
        self.assertEqual(code, 0, err)
        self.assertFalse(os.path.exists(self.mine))
        self.assertTrue(os.path.isdir(self.other))

    def test_a_first_pass_without_a_facts_file_keeps_them(self):
        code, err = self.call([])
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.isdir(self.mine))

    def test_a_run_that_makes_no_report_keeps_them(self):
        code, _ = self.call(["--found", os.path.join(self.dir, "missing.json")])
        self.assertEqual(code, 1)
        self.assertTrue(os.path.isdir(self.mine))

    def test_a_failed_delete_is_one_line_and_the_exit_code_stays_0(self):
        with mock.patch.object(downloads, "clear", return_value="could not delete"):
            code, err = self.call(["--found", FOUND])
        self.assertEqual(code, 0)
        self.assertIn("could not delete", err)


if __name__ == "__main__":
    unittest.main()
