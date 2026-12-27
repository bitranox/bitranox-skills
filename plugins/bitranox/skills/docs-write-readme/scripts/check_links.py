#!/usr/bin/env python3
# /// script
# requires-python = ">=3.14"
# dependencies = ["markdown-it-py>=4.3,<5"]
# ///
"""Check every badge and link of a repository's Markdown pages, by what they show.

Usage: uv run --script check_links.py [--max-age-days N] [--timeout SECONDS] [FILE.md ...]

Without a file it checks every Markdown page of the repository it is started in, new pages
included, ignored ones not.

Prints one line per link that needs attention, then a summary with the number examined.
Exit codes: 0 no problem found, 1 at least one line to handle, 2 the check could not run
(unreadable file, bad argument) or found no link at all.

Decisions:
  - A badge is judged by the text it shows, not by its HTTP status: Codecov answers 200 for a badge
    that reads "unknown". Test: test_badge_text_without_data_is_broken.
  - The text comes from <title>, else from the SVG with every tag removed: a gradient holds "100%",
    so a search over the raw SVG finds a percentage in every badge.
    Test: test_gradient_percentage_is_not_the_badge_text.
  - "The server refused me" (401, 403, 429, 5xx, a timeout, a rate-limited badge) is its own result
    and not a dead link; it still makes the exit code 1, because the link is not proven good.
    Test: test_refusal_is_unchecked_not_broken.
  - A red build is reported as `failing`: that badge works. Test: test_red_build_is_failing.
  - Codecov answers for ITS stored default branch when a URL names none, so such a badge or page is
    broken as soon as that branch differs from the repository's.
    Test: test_codecov_without_branch_is_broken_when_default_branches_differ.
  - Finding zero links exits 2: a wrong path or glob must not read as a clean result.
    Test: test_no_links_is_an_error.
  - GITHUB_TOKEN is optional and is sent to api.github.com only, over https, and never along a
    redirect. Tests: test_token_goes_to_the_github_api_only,
    test_token_is_not_carried_along_a_redirect.
  - A `#section` is checked against the headings of the file in the working tree, also for an
    absolute GitHub link into this repository: moving a section to another page breaks such links,
    and the server answers 200 for a missing section. Sections of other sites, and of another
    branch or a tag of this one, are not checked. Tests: test_missing_section_is_broken,
    test_section_of_an_absolute_link_into_this_repo,
    test_section_is_checked_on_the_default_branch_only.
  - markdown-it-py reads the pages. A hand-written reader missed links without a word: everything
    after a fence opened in a list item, footnotes, images in <source>. There is no fallback
    without the package, because it would miss them again. Known limits: after inline code that
    spans lines the line numbers of that paragraph are too small, and the indented second
    paragraph of a footnote counts as code. Tests: test_find_links_follows_commonmark,
    test_without_the_markdown_package_it_says_how_to_start.
  - A link written by reference is judged where it is used, as image or link, and its definition
    only when nothing uses it. Test: test_reference_badge_is_judged_as_an_image.
  - The pages can come from somebody else's repository, so page text and fetched text are hostile
    input: the time to read them must not grow faster than their length.
    That sets the floor of markdown-it-py too: for 8 times the input, 4.0.0 takes 31 times
    as long on a run of `*a_` and 4.2.0 up to 26 times on `<a href=`; 4.3.0 takes about 8.
    Test: test_time_grows_linearly.
  - Redirects are followed here and not by urllib, which reads a redirect's whole body and also
    follows to ftp. Tests: test_redirect_body_is_not_read, test_redirect_to_another_scheme.
  - A host whose address is not public is not contacted, also not after a redirect: a link in a
    page must not switch a device in the reader's network. The check reads the host in the form it
    is sent, and refuses a percent sign in it, which urllib decodes only when it connects. The
    connection looks the name up itself, checks those addresses and connects to one of them, so a
    name server that changes its answer in between gains nothing. A proxy from the environment is
    exempt: it may be private, and it looks the name up on its own. Tests:
    test_private_address_is_not_contacted, test_encoded_host_is_never_contacted,
    test_name_that_turns_private_is_not_contacted, test_private_proxy_is_used.
  - Only `mailto:` and `tel:` pass unchecked as good; any other scheme is `unchecked`, since a
    mistyped `htps:` would otherwise read as fine. Test: test_schemes.
  - Control and direction characters are printed as escapes. Test: test_output_is_escaped.
"""

from __future__ import annotations

import argparse
import datetime as dt
import functools
import html
import http.client
import ipaddress
import json
import os
import re
import socket
import string
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from enum import Enum
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, NamedTuple, Optional, Sequence

try:
    from markdown_it import MarkdownIt
    from markdown_it.rules_block import StateBlock, reference
    from markdown_it.token import Token
except ModuleNotFoundError:  # Imported or started without its package: main() says how to start it.
    MarkdownIt = None  # type: ignore[assignment,misc]

MAX_BODY = 1024 * 1024
USER_AGENT = "Mozilla/5.0 (docs link check)"
WORKERS = 12
NOT_PUBLIC = "not a public address: not contacted"
MAX_REDIRECTS = 10
REDIRECTS = (301, 302, 303, 307, 308)
NOT_WEB = ("mailto", "tel")
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
CODECOV_HOSTS = ("codecov.io", "app.codecov.io", "www.codecov.io")
GITHUB_API = "https://api.github.com/repos"
CODECOV_API = "https://codecov.io/api/v2/github"

_AUTOLINK = re.compile(r"https?://[^\s<>\"'|]{1,2048}", re.IGNORECASE)
_CODE_TAG = re.compile(r"<(/?)(?:code|pre)\b", re.IGNORECASE)
_SRCSET = re.compile(r"([^\s,]\S*?)(?:,(?=\s)|,?$|\s[^,]*(?:,|$))")
_TITLE_START = re.compile(r"<title\b", re.IGNORECASE)
_TITLE_END = re.compile(r"</title", re.IGNORECASE)
_TAG = re.compile(r"<[^<>]*>")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_NO_DATA = re.compile(r"\b(unknown|not found|invalid|no status|no releases|404)\b", re.IGNORECASE)
_REFUSED = re.compile(r"\b(rate limit\w*|inaccessible|unresponsive|timed out)\b", re.IGNORECASE)
_RED = re.compile(r"\b(fail\w*|error\w*)\b", re.IGNORECASE)
_NOT_IN_SLUG = re.compile(r"[^\w\- ]")
_LINE_NUMBER = re.compile(r"l[0-9]+(?:c[0-9]+)?(?:-l[0-9]+(?:c[0-9]+)?)?")
_GITHUB_REMOTE = re.compile(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$", re.IGNORECASE)
_GITHUB_PAGE = re.compile(
    r"^https?://github\.com/([^/#?]+/[^/#?]+?)/?(?:/(?:blob|tree)/([^/#?]+)/?([^#?]*))?(?:\?[^#]*)?#",
    re.IGNORECASE)
_CODECOV_PATH = re.compile(r"^/(?:gh|github)/([^/]+)/([^/]+)(/.*)?$")


class Result(str, Enum):
    """What the check found out about one link."""

    OK = "ok"
    BROKEN = "broken"
    RELATIVE = "relative"
    FAILING = "failing"
    STALE = "stale"
    UNCHECKED = "unchecked"


class Kind(str, Enum):
    """How a page uses a URL."""

    IMAGE = "image"
    LINK = "link"


class Link(NamedTuple):
    """One URL on one line of one page."""

    page: Path
    line: int
    kind: Kind
    label: str
    url: str


class Reply(NamedTuple):
    """An HTTP answer; status 0 means no answer, with the reason in ``text``."""

    status: int
    text: str


class Finding(NamedTuple):
    """The verdict on one link."""

    link: Link
    result: Result
    detail: str


class CodecovRepo(NamedTuple):
    """A repository as Codecov names it, and whether the URL names a branch."""

    owner: str
    name: str
    has_branch: bool


Fetch = Callable[[str], Reply]


# ---- reading the pages -------------------------------------------------------------------------


def _not_a_footnote(state: StateBlock, start: int, end: int, silent: bool) -> bool:
    """Read a link definition, but leave a footnote (``[^1]: ...``) to be read as a paragraph."""
    if state.src.startswith("[^", state.bMarks[start] + state.tShift[start]):
        return False
    return reference(state, start, end, silent)


@functools.lru_cache(maxsize=1)
def _markdown() -> MarkdownIt:
    """Return the Markdown reader; it hands every target over as written, to be judged here."""
    reader = MarkdownIt("commonmark", {"maxNesting": 100}).enable("table")
    reader.block.ruler.at("reference", _not_a_footnote)
    # The library drops file: and javascript: targets and rewrites the others.
    setattr(reader, "validateLink", lambda url: True)
    setattr(reader, "normalizeLink", lambda url: url)
    return reader


class _Html(HTMLParser):
    """Collects the tags of a piece of HTML, with their line, and the text of its headings."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.tags: list[tuple[int, str, dict[str, str]]] = []
        self.titles: list[str] = []
        self._title: Optional[list[str]] = None
        self.feed(text)
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        found = {name: value or "" for name, value in reversed(attrs)}
        self.tags.append((self.getpos()[0] - 1, tag, found))
        if tag in HEADINGS:
            self._title = []

    def handle_endtag(self, tag: str) -> None:
        if tag in HEADINGS and self._title is not None:
            self.titles.append("".join(self._title))
            self._title = None

    def handle_data(self, data: str) -> None:
        if self._title is not None:
            self._title.append(data)


def _html_links(text: str) -> Iterator[tuple[int, Kind, str, str]]:
    """Yield line offset, kind, label and target of each link and image in a piece of HTML."""
    for line, tag, attributes in _Html(text).tags:
        if tag == "a" and attributes.get("href"):
            yield line, Kind.LINK, "a", attributes["href"]
        if tag == "img" and attributes.get("src"):
            yield line, Kind.IMAGE, "img", attributes["src"]
        if tag in ("img", "source"):
            for url in _SRCSET.findall(attributes.get("srcset", "")):
                yield line, Kind.IMAGE, "srcset", url


def _plain_url(url: str) -> str:
    """Return a URL written without brackets, minus the punctuation of the sentence around it."""
    while url and (url[-1] in "?!.,:;*_~" or (url[-1] == ")" and url.count(")") > url.count("("))):
        url = url[:-1]
    return url


def _inline_links(children: Sequence[Token], line: int) -> Iterator[tuple[int, Kind, str, str]]:
    """Yield line, kind, label and target of each link in one paragraph, heading or table cell."""
    target: Optional[str] = None
    label: list[str] = []
    in_code = False
    for child in children:
        if child.type == "link_open":
            target, label = str(child.attrGet("href") or ""), []
        elif child.type == "link_close":
            yield line, Kind.LINK, _label("".join(label)), target or ""
            target = None
        elif child.type == "image":
            yield line, Kind.IMAGE, _label(child.content), str(child.attrGet("src") or "")
        elif child.type == "html_inline":
            code = _CODE_TAG.match(child.content)
            in_code = not code[1] if code else in_code
            for _, kind, name, url in _html_links(child.content):
                yield line, kind, name, url
        elif child.type == "text" and target is None and not in_code:
            for plain in _AUTOLINK.finditer(child.content):
                yield line, Kind.LINK, "url", _plain_url(plain[0])
        label.append(child.content or " ")
        line += child.content.count("\n") + (child.type in ("softbreak", "hardbreak"))


def _label(text: str) -> str:
    return " ".join(text[:200].split())


def find_links(page: Path, text: str) -> list[Link]:
    """Return every image and link target of a Markdown page, in the order of the lines."""
    definitions: dict[str, Any] = {}
    found: list[tuple[int, Kind, str, str]] = []
    for token in _markdown().parse(text, definitions):
        first = token.map[0] + 1 if token.map else 0
        if token.type == "html_block":
            found += [(first + line, *rest) for line, *rest in _html_links(token.content)]
        found += _inline_links(token.children or [], first)
    used = {url for _, _, _, url in found}
    for label, definition in definitions.get("references", {}).items():
        if definition["href"] not in used:
            found.append((definition["map"][0] + 1, Kind.LINK, _label(label), definition["href"]))
    return [Link(page, *link) for link in sorted(found, key=lambda link: link[0])]


def sections(text: str) -> set[str]:
    """Return the section names GitHub gives a Markdown page, in lower case."""
    names: set[str] = set()
    titles: list[str] = []
    in_heading = False
    for token in _markdown().parse(text, {}):
        children = token.children or []
        for part in (token, *children):
            if part.type in ("html_block", "html_inline"):
                read = _Html(part.content)
                titles += read.titles
                names.update(attributes[key].lower() for _, _, attributes in read.tags
                             for key in ("id", "name") if attributes.get(key))
        if in_heading:
            titles.append("".join(
                " " if child.type == "softbreak" else child.content for child in children
                if child.type in ("text", "code_inline", "softbreak")))
        in_heading = token.type == "heading_open"
    repeats: dict[str, int] = {}
    for title in titles:
        slug = name = _NOT_IN_SLUG.sub("", title.strip().lower()).replace(" ", "-")
        repeat = repeats.get(slug, 0)
        while name in names:
            repeat += 1
            name = f"{slug}-{repeat}"
        repeats[slug] = repeat
        names.add(name)
    return names


# ---- judging one link --------------------------------------------------------------------------


def badge_text(svg: str) -> str:
    """Return the words a badge shows."""
    start = _TITLE_START.search(svg)
    opened = svg.find(">", start.end()) if start else -1
    end = _TITLE_END.search(svg, opened) if opened >= 0 else None
    title = svg[opened + 1:end.start()] if end else ""
    text = title if title.strip() else _TAG.sub(" ", svg)
    return " ".join(html.unescape(text).split())


def judge_status(reply: Reply) -> tuple[Result, str]:
    """Judge an HTTP status: dead, refused or fine."""
    if 200 <= reply.status < 300:
        return Result.OK, ""
    if reply.status in (404, 410):
        return Result.BROKEN, f"HTTP {reply.status}"
    detail = f"HTTP {reply.status}" if reply.status else f"no answer: {reply.text[:120]}"
    return Result.UNCHECKED, detail


def judge_image(reply: Reply) -> tuple[Result, str]:
    """Judge an image; a badge (an SVG) is also judged by the text it shows."""
    result, detail = judge_status(reply)
    if result is not Result.OK or "<svg" not in reply.text[:2000].lower():
        return result, detail
    shown = badge_text(reply.text)
    value = re.split(r": | - ", shown)[-1]
    shown = shown[:80]
    if _REFUSED.search(value):
        return Result.UNCHECKED, f'shows "{shown}"'
    if _NO_DATA.search(value):
        return Result.BROKEN, f'shows "{shown}"'
    if _RED.search(value):
        return Result.FAILING, f'shows "{shown}"'
    return Result.OK, shown


def is_pypi_page(page: Path) -> bool:
    """Tell whether PyPI shows this page: a README beside a pyproject.toml."""
    return page.name.lower() == "readme.md" and (page.parent / "pyproject.toml").is_file()


def _local_file(folder: Path, path: str) -> tuple[Optional[Path], str]:
    """Return the file a path of a page leads to, or None with the reason why there is none."""
    if "\\" in path or "\0" in path:
        # Windows would read \\host\share as another machine and contact it.
        return None, "not a path of a web page"
    root = _repo_root(folder)
    base = root if path.startswith("/") else folder
    try:
        target = (base / path.lstrip("/")).resolve()
        if _is_repo_root(root) and root not in (target, *target.parents):
            return None, "points outside the repository"
        return (target, "") if target.exists() else (None, "no such file")
    except (OSError, RuntimeError, ValueError):
        return None, "no such file"


def judge_local(link: Link) -> tuple[Result, str]:
    """Judge a link to a file of the repository."""
    if not link.url:
        return Result.BROKEN, "names no target"
    path = urllib.parse.unquote(link.url.split("#", 1)[0].split("?", 1)[0])
    if not path:
        return judge_section(link.page, link.url) or (Result.OK, "section of this page")
    target, problem = _local_file(link.page.parent, path)
    if target is None:
        return Result.BROKEN, problem
    missing = judge_section(target, link.url)
    if missing:
        return missing
    if is_pypi_page(link.page):
        return Result.RELATIVE, "relative link: dead on the PyPI page"
    return Result.OK, ""


@functools.lru_cache(maxsize=256)
def _sections_of(page: Path) -> set[str]:
    return sections(page.read_text(encoding="utf-8-sig", errors="replace"))


def judge_section(target: Path, url: str) -> Optional[tuple[Result, str]]:
    """Return a verdict when the URL names a section that the Markdown file does not have."""
    name = urllib.parse.unquote(url.partition("#")[2]).lower()
    if not name or target.suffix.lower() != ".md" or _LINE_NUMBER.fullmatch(name):
        return None
    try:
        if not target.is_file() or name in _sections_of(target):
            return None
    except (OSError, ValueError) as error:
        return Result.UNCHECKED, f"cannot read {target.name}: {type(error).__name__}"
    return Result.BROKEN, f"no section #{name} in {target.name}"


def judge_own_section(link: Link, url: str) -> Optional[tuple[Result, str]]:
    """Judge the section of an absolute GitHub link by the file in this working tree."""
    page = _GITHUB_PAGE.match(url)
    root = _repo_root(link.page.parent)
    if not page or page[1].lower() != _github_name(root):
        return None
    if page[2] and page[2] not in _default_branches(root):
        return None  # Another branch or a tag holds another text than this working tree.
    path = urllib.parse.unquote(page[3] or "") or "README.md"
    target, problem = _local_file(root, "/" + path)
    return judge_section(target, url) if target else (Result.BROKEN, f"{problem} in this checkout")


def _git(root: Path, *arguments: str) -> str:
    """Return what a git command prints, or an empty string when it fails."""

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    try:
        return subprocess.run(["git", "-C", str(root), *arguments], capture_output=True,
                              encoding="utf-8", errors="replace", timeout=10,
                              check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


@functools.lru_cache(maxsize=None)
def _github_name(root: Path) -> str:
    """Return owner/name of the repository's origin in lower case, or an empty string."""
    name = _GITHUB_REMOTE.search(_git(root, "remote", "get-url", "origin"))
    return name[1].lower() if name else ""


@functools.lru_cache(maxsize=None)
def _default_branches(root: Path) -> tuple[str, ...]:
    """Return the names under which a link can mean the default branch."""
    head = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return ("HEAD", head.partition("/")[2]) if head else ("HEAD", "main", "master")


def _is_repo_root(folder: Path) -> bool:
    # An empty .git folder is no repository to git, so its existence alone proves nothing.
    marker = folder / ".git"
    try:
        return marker.read_text("utf-8", "replace").startswith("gitdir: ") if marker.is_file() \
            else (marker / "HEAD").is_file()
    except OSError:
        return False


def _repo_root(start: Path) -> Path:
    resolved = start.resolve()
    for folder in (resolved, *resolved.parents):
        if _is_repo_root(folder):
            return folder
    return resolved


# ---- Codecov -----------------------------------------------------------------------------------


def codecov_repo(url: str) -> Optional[CodecovRepo]:
    """Return the repository a Codecov badge or page URL is about, else None."""
    parts = urllib.parse.urlsplit(url)
    match = _CODECOV_PATH.match(parts.path) if parts.hostname in CODECOV_HOSTS else None
    if not match:
        return None
    rest = match[3] or ""
    named = "/branch/" in rest or "/tree/" in rest or "/commit" in rest or "/pull" in rest
    return CodecovRepo(match[1], match[2], named)


def _json(reply: Reply) -> object:
    try:
        return json.loads(reply.text) if reply.status == 200 else None
    except ValueError:
        return None


def _field(data: object, *keys: str) -> Optional[str]:
    for key in keys:
        if isinstance(data, list):
            data = data[0] if data else None
        data = data.get(key) if isinstance(data, dict) else None
    return data if isinstance(data, str) else None


def _when(text: Optional[str]) -> Optional[dt.datetime]:
    try:
        # Python 3.10 does not read the trailing Z.
        moment = dt.datetime.fromisoformat((text or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=dt.timezone.utc)


class CodecovState(NamedTuple):
    """What Codecov and GitHub say about one repository."""

    result: Result
    detail: str
    branch: Optional[str]
    stored_branch: Optional[str]


NO_GITHUB_BRANCH = (
    "GitHub API gave no branch (60 requests an hour without a token: set GITHUB_TOKEN)"
)


def codecov_state(owner: str, name: str, fetch: Fetch, max_age: dt.timedelta) -> CodecovState:
    """Compare Codecov's branch and newest figure with the repository on GitHub."""
    stored = _field(_json(fetch(f"{CODECOV_API}/{owner}/repos/{name}/")), "branch")
    branch = _field(_json(fetch(f"{GITHUB_API}/{owner}/{name}")), "default_branch")
    if not stored or not branch:
        detail = "Codecov API gave no branch" if not stored else NO_GITHUB_BRANCH
        return CodecovState(Result.UNCHECKED, detail, branch, stored)
    quoted = urllib.parse.quote(branch, safe="")
    commits = fetch(f"{CODECOV_API}/{owner}/repos/{name}/commits/?branch={quoted}&page_size=1")
    upload = _when(_field(_json(commits), "results", "timestamp"))
    head = _json(fetch(f"{GITHUB_API}/{owner}/{name}/commits?sha={quoted}&per_page=1"))
    pushed = _when(_field(head, "commit", "committer", "date"))
    if not upload or not pushed:
        side = "Codecov" if not upload else "GitHub"
        return CodecovState(Result.UNCHECKED, f"{side} API gave no commit date", branch, stored)
    if pushed - upload > max_age:
        detail = f"coverage is from {upload:%Y-%m-%d}, the code from {pushed:%Y-%m-%d}"
        return CodecovState(Result.STALE, detail, branch, stored)
    return CodecovState(Result.OK, "", branch, stored)


def judge_codecov(repo: CodecovRepo, state: CodecovState) -> tuple[Result, str]:
    """Judge a Codecov URL whose target answered."""
    both = state.branch and state.stored_branch
    if both and not repo.has_branch and state.branch != state.stored_branch:
        detail = (f"names no branch: Codecov answers for '{state.stored_branch}', "
                  f"the repository uses '{state.branch}'")
        return Result.BROKEN, detail
    return state.result, state.detail


# ---- the run -----------------------------------------------------------------------------------


Verdict = tuple[Result, str]


def check(links: Iterable[Link], fetch: Fetch, max_age: dt.timedelta) -> list[Finding]:
    """Judge every link; each URL is fetched once and its text is dropped after judging."""

    import concurrent.futures  # noqa: PLC0415 - slow to import, so loaded where it is used

    _sections_of.cache_clear()
    links = list(links)
    urls = sorted({_absolute(link.url) for link in links if _is_web(link.url)})
    urls = [url for url in urls if _host(url)]
    repos = sorted({repo[:2] for repo in map(codecov_repo, urls) if repo})

    def verdicts(url: str) -> dict[Kind, Verdict]:
        reply = fetch(url)
        return {Kind.IMAGE: judge_image(reply), Kind.LINK: judge_status(reply)}

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        judged = dict(zip(urls, pool.map(verdicts, urls)))
        states = dict(zip(repos, pool.map(lambda r: codecov_state(*r, fetch, max_age), repos)))
    return [Finding(link, *_judge(link, judged, states)) for link in links]


def _is_web(url: str) -> bool:
    return url.lower().startswith(("http://", "https://", "//"))


def _absolute(url: str) -> str:
    return "https:" + url if url.startswith("//") else url


def _host(url: str) -> str:
    """Return the host of a web URL, or an empty string when the URL is malformed."""
    try:
        parts = urllib.parse.urlsplit(url)
        # urllib decodes %31 in a host only when it connects, so such a host is never what it seems.
        valid = parts.port != 0 and "%" not in parts.netloc
        return (parts.hostname or "") if valid else ""
    except ValueError:
        return ""


def _judge(link: Link, judged: dict[str, dict[Kind, Verdict]],
           states: dict[tuple[str, str], CodecovState]) -> Verdict:
    url = _absolute(link.url)
    if _is_web(url) and url not in judged:
        return Result.BROKEN, "not a valid URL"
    if url not in judged:
        scheme = _SCHEME.match(url)
        if not scheme:
            return judge_local(link)
        known = scheme[0][:-1].lower() in NOT_WEB
        return (Result.OK, "") if known else (Result.UNCHECKED, f"cannot check {scheme[0]} links")
    result, detail = judged[url][link.kind]
    missing = judge_own_section(link, url) if result == Result.OK else None
    if missing:
        return missing
    repo = codecov_repo(url)
    if repo is None or result == Result.UNCHECKED:
        return result, detail
    codecov_result, codecov_detail = judge_codecov(repo, states[repo[:2]])
    if codecov_result == Result.BROKEN or result == Result.OK:
        return codecov_result, codecov_detail
    return result, detail


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Hand every redirect back as an error reply, with its body unread."""

    def redirect_request(self, *_: object) -> None:  # type: ignore[override]
        return None


class _NotPublicError(OSError):
    """The name leads to an address that is not public."""


class _Request(urllib.request.Request):
    """A request that knows which host must be public; urllib puts a proxy's host in `host`."""

    public_host = ""


def _is_public_address(address: str) -> bool:
    """Tell whether an address is public."""
    parsed = ipaddress.ip_address(address)
    # Older patch releases of Python call an IPv4 address in IPv6 form global.
    return (getattr(parsed, "ipv4_mapped", None) or parsed).is_global


def _connect_public(address: tuple[str, int], timeout: float, *_: object) -> socket.socket:
    """Connect to the addresses that were checked, not to the name."""
    found = [str(info[4][0]) for info in socket.getaddrinfo(*address, type=socket.SOCK_STREAM)]
    if not all(map(_is_public_address, found)):
        raise _NotPublicError(NOT_PUBLIC)
    failure = OSError("the name has no address")
    for numeric in found:
        try:
            return socket.create_connection((numeric, address[1]), timeout)
        except OSError as error:
            failure = error
    raise failure


def _open(kind: type[http.client.HTTPConnection], request: urllib.request.Request,
          handler: urllib.request.AbstractHTTPHandler) -> http.client.HTTPResponse:
    """Send the request; without a proxy in between, only to an address that was checked."""
    def connection(host: str, **options: Any) -> http.client.HTTPConnection:
        made = kind(host, **options)
        if getattr(request, "public_host", "") == host:
            # The hook http.client opens its socket with; the host name stays for TLS.
            setattr(made, "_create_connection", _connect_public)
        return made
    return handler.do_open(connection, request)  # type: ignore[arg-type]


class _Http(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return _open(http.client.HTTPConnection, req, self)


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return _open(http.client.HTTPSConnection, req, self)


_OPENER = urllib.request.build_opener(_NoRedirect, _Http, _Https)


def _github_token() -> str:
    """Return the token, or nothing when it cannot stand in a header."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    return token if re.fullmatch(r"[!-~]+", token) else ""


def _ascii_url(url: str) -> str:
    """Return the URL as it goes over the wire: host in IDNA form, spaces and other letters quoted."""
    parts = urllib.parse.urlsplit(url)
    host = parts.netloc if parts.netloc.isascii() else parts.netloc.encode("idna").decode("ascii")
    rest = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
    quoted = re.sub(r"[^!-~]+", lambda match: urllib.parse.quote(match[0]), rest)
    return f"{parts.scheme}://{host}{quoted}"


def _is_private(host: str) -> bool:
    """Tell whether a name leads to an address that is not public."""
    try:
        found = {str(info[4][0]) for info in socket.getaddrinfo(host, None)}
    except (OSError, UnicodeError):
        return False  # The request itself reports a name nobody knows, or a proxy resolves it.
    return not all(map(_is_public_address, found))


def _read_text(response: http.client.HTTPResponse, deadline: float) -> str:
    """Read at most MAX_BODY bytes, and stop with an error at the deadline."""
    parts: list[bytes] = []
    left = MAX_BODY
    while left > 0:
        part = response.read1(min(left, 65536))
        if not part:
            break
        parts.append(part)
        left -= len(part)
        if time.monotonic() > deadline:
            raise TimeoutError("timed out while the answer was still arriving")
    return b"".join(parts).decode("utf-8", "replace")


def http_fetch(url: str, timeout: float = 25.0, private: bool = False) -> Reply:
    """GET a URL; an HTTP error is a reply, a failed connection is status 0."""
    token = _github_token()
    deadline = time.monotonic() + timeout
    try:
        for _ in range(MAX_REDIRECTS + 1):
            if not url.lower().startswith(("http://", "https://")):
                return Reply(0, "redirects to an address that is not http(s)")
            wire = _ascii_url(url)
            host = _host(wire)
            if not host:
                return Reply(0, "leads to a malformed address")
            if not private and _is_private(host):
                return Reply(0, NOT_PUBLIC)
            request = _Request(wire, headers={"User-Agent": USER_AGENT})
            request.public_host = "" if private else request.host
            if token and request.type == "https" and request.host == "api.github.com":
                request.add_unredirected_header("Authorization", f"Bearer {token}")
            token = ""  # For the first request only: a redirect never carries it.
            try:
                with _OPENER.open(request, timeout=timeout) as response:
                    return Reply(response.status, _read_text(response, deadline))
            except urllib.error.HTTPError as error:
                with error:
                    location = error.headers.get("Location")
                    if error.code not in REDIRECTS or not location:
                        return Reply(error.code, "")
            if time.monotonic() > deadline:
                return Reply(0, "timed out while following redirects")
            quoted = urllib.parse.quote(location, encoding="latin-1", safe=string.punctuation)
            url = urllib.parse.urljoin(url, quoted)
        return Reply(0, f"more than {MAX_REDIRECTS} redirects")
    except (OSError, ValueError, http.client.HTTPException) as error:
        if isinstance(getattr(error, "reason", None), _NotPublicError):
            return Reply(0, NOT_PUBLIC)
        return Reply(0, str(error) or type(error).__name__)


def _visible(text: str) -> str:
    """Return the text with control and direction characters written as escapes."""
    return "".join(char if char.isprintable() else ascii(char)[1:-1] for char in text)


def report(findings: list[Finding]) -> list[str]:
    """Return the lines to print: one per problem, then the count per result."""
    lines = [
        _visible(f"{f.result.value:9} {f.link.page}:{f.link.line} {f.link.kind.value} "
                 f"[{f.link.label}] {f.link.url} - {f.detail}")
        for f in findings if f.result != Result.OK
    ]
    counts = [(r.value, sum(f.result == r for f in findings)) for r in Result]
    shown = ", ".join(f"{count} {name}" for name, count in counts if count)
    return [*lines, f"examined {len(findings)} links: {shown}"]


def _arguments(argv: Optional[list[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check the badges and links of Markdown pages by what they show.",
        epilog="Exit 0: no problem found. 1: at least one to handle. 2: could not run.")
    parser.add_argument("pages", nargs="*", type=Path, metavar="FILE.md",
                        help="default: every Markdown page of this repository")
    parser.add_argument("--max-age-days", type=int, default=7, metavar="N",
                        help="coverage older than the newest commit by more than N days is stale "
                             "(default: %(default)s)")
    parser.add_argument("--timeout", type=float, default=25.0, metavar="SECONDS",
                        help="longest wait for a server to send something, and for the body of its "
                             "answer; a server that sends its headers in drips can take longer "
                             "(default: %(default)s)")
    options = parser.parse_args(argv)
    if not 0 <= options.max_age_days <= 36500:
        parser.error("--max-age-days must be between 0 and 36500")
    if not 0 < options.timeout <= 600:
        parser.error("--timeout must be above 0 and at most 600")
    return options


def repository_pages() -> list[Path]:
    """Return the Markdown pages of the repository around the current folder, new ones too."""

    import subprocess  # noqa: PLC0415 - slow to import, so loaded where it is used

    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
               ":(icase)*.md"]
    try:
        listed = subprocess.run(command, capture_output=True, timeout=60, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    pages = [Path(os.fsdecode(name)) for name in dict.fromkeys(listed.split(b"\0")) if name]
    return [page for page in pages if page.is_file()]


def main(argv: Optional[list[str]] = None, fetch: Optional[Fetch] = None) -> int:
    """Run the check and return the exit code."""
    options = _arguments(argv)
    if MarkdownIt is None:
        print("needs the package markdown-it-py: start it with "
              "`uv run --script check_links.py`, which brings it", file=sys.stderr)
        return 2
    links: list[Link] = []
    for page in options.pages or repository_pages():
        try:
            links += find_links(page, page.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError) as error:
            print(_visible(f"cannot read {page}: {error}"), file=sys.stderr)
            return 2
    if not links:
        print("no links found: nothing was checked", file=sys.stderr)
        return 2
    get = fetch or (lambda url: http_fetch(url, options.timeout))
    findings = check(links, get, dt.timedelta(days=options.max_age_days))
    print("\n".join(report(findings)))
    return int(any(f.result != Result.OK for f in findings))


if __name__ == "__main__":
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure:
        reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
