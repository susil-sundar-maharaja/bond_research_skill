"""Source registry. Access modes come from source.md and ADR 0001."""

import collections

# hosts: the exact hosts a script source may be fetched from.
# storage_hosts: the ones among them that only store the site's files (reached by redirect);
# they are not a site of their own, so archived copies of them are not read through Wayback.
Source = collections.namedtuple("Source", "script hosts ttl delay memory_only storage_hosts")

DAY = 24 * 60 * 60


def _script(*hosts, ttl=DAY, delay=2, memory_only=False, storage_hosts=()):
    return Source(True, hosts + storage_hosts, ttl, delay, memory_only, storage_hosts)


def _agent_only():
    return Source(False, (), 0, 0, False, ())  # never requested, so it needs no hosts


SOURCES = {
    "acuite": _script("www.acuite.in", "acuite.in", "connect.acuite.in"),
    # infomerics.com PDF links 307-redirect to Infomerics' own storage account.
    "infomerics": _script("www.infomerics.com", "infomerics.com",
                          storage_hosts=("infomericstorage.blob.core.windows.net",)),
    "sebi": _script("www.sebi.gov.in"),
    "cdsl": _script("www.cdslindia.com", memory_only=True),  # copyright policy bans storing
    "wayback": _script("web.archive.org", "archive.org", ttl=30 * DAY, delay=5),
}
SOURCES.update((name, _agent_only()) for name in (
    "crisil", "icra", "care", "indiaratings", "nse", "bse", "nsdl",
    "google_news", "business_standard", "economic_times", "reuters", "moneycontrol"))

# Sites whose archived copies may be read through Wayback: scripts may read and store them.
ARCHIVABLE_HOSTS = frozenset(
    host for name, source in SOURCES.items()
    if name != "wayback" and source.script and not source.memory_only
    for host in source.hosts if host not in source.storage_hosts)
