"""The rating agencies: what the rest of the code may ask about each one."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "scripts")))

from analyze import agencies  # noqa: E402
from fetch.sources import SOURCES  # noqa: E402


class AgencyListTest(unittest.TestCase):
    def test_script_agencies_come_first_then_the_agent_ones_in_a_fixed_order(self):
        self.assertEqual(agencies.script_keys(), ("acuite", "infomerics"))
        self.assertEqual(agencies.agent_keys(), ("crisil", "icra", "care", "indiaratings"))
        self.assertEqual(agencies.all_keys(), agencies.script_keys() + agencies.agent_keys())

    def test_names_are_as_the_reader_and_the_agent_notes_write_them(self):
        self.assertEqual(agencies.display_name("acuite"), "Acuité")
        self.assertEqual(agencies.note_name("acuite"), "Acuite")
        self.assertEqual(agencies.display_name("care"), "CARE Ratings")
        self.assertEqual(agencies.display_name("indiaratings"), "India Ratings")

    def test_an_unknown_agency_is_shown_by_its_key(self):
        self.assertEqual(agencies.display_name("someone"), "someone")


class DomainsTest(unittest.TestCase):
    def test_domains_and_the_hosts_the_agent_may_cite(self):
        self.assertEqual(agencies.domains("crisil"), ("crisilratings.com", "crisil.com"))
        self.assertEqual(agencies.cite_hosts("acuite"), ("connect.acuite.in",))
        self.assertEqual(agencies.cite_hosts("infomerics"),
                         ("infomerics.com", "www.infomerics.com"))

    def test_only_script_agencies_have_hosts_to_cite(self):
        self.assertEqual(agencies.cite_hosts("icra"), ())

    def test_a_page_is_on_a_domain_or_its_subdomain(self):
        on = agencies.on_domains
        self.assertTrue(on("https://www.icra.in/x", ("icra.in",)))
        self.assertTrue(on("http://icra.in/x", ("icra.in",)))
        self.assertFalse(on("https://noticra.in/x", ("icra.in",)))
        self.assertFalse(on("https://icra.in.evil.com/x", ("icra.in",)))

    def test_tricks_that_open_another_host_are_refused(self):
        on = agencies.on_domains
        self.assertFalse(on("https://www.icra.in@evil.com/x", ("icra.in",)))
        self.assertFalse(on("https://evil.com\\.icra.in/x", ("icra.in",)))
        self.assertFalse(on("ftp://www.icra.in/x", ("icra.in",)))
        self.assertFalse(on("www.icra.in/x", ("icra.in",)))


class AgreementWithOtherModulesTest(unittest.TestCase):
    """fetch/ must not import analyze/, so a test keeps the two lists from drifting apart."""

    def test_the_fetch_sources_agree_on_which_agencies_a_script_reads(self):
        for key in agencies.all_keys():
            self.assertEqual(SOURCES[key].script, key in agencies.script_keys(), key)

    def test_every_host_a_script_may_fetch_is_on_the_agencys_domains(self):
        for key in agencies.script_keys():
            for host in SOURCES[key].hosts:
                self.assertTrue(agencies.on_domains("https://" + host + "/", agencies.domains(key)),
                                (key, host))

    def test_every_domain_of_a_script_agency_is_a_host_the_script_may_fetch(self):
        for key in agencies.script_keys():
            for domain in agencies.domains(key):
                self.assertIn(domain, SOURCES[key].hosts, (key, domain))

    def test_every_host_the_agent_may_cite_is_one_the_script_fetches(self):
        for key in agencies.script_keys():
            self.assertTrue(set(agencies.cite_hosts(key)) <= set(SOURCES[key].hosts), key)


if __name__ == "__main__":
    unittest.main()
