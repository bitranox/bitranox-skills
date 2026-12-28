"""Tests for check_links.py: pages go in as files, the network is a table of replies."""

import contextlib
import datetime as dt
import gc
import http.client
import http.server
import io
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import check_links as cl
import pytest

CODECOV = """<svg xmlns="http://www.w3.org/2000/svg"><linearGradient id="b" x2="0" y2="100%">
<stop offset="0"/></linearGradient><g><text y="15">codecov</text><text>codecov</text>
<text>{value}</text><text>{value}</text></g></svg>"""
WEEK = dt.timedelta(days=7)
SITE = "https://example.com"
API_REPO = "https://codecov.io/api/v2/github/o/repos/r/"
API_UPLOAD = API_REPO + "commits/?branch=main&page_size=1"
GH_REPO = "https://api.github.com/repos/o/r"
GH_COMMIT = GH_REPO + "/commits?sha=main&per_page=1"
BADGE = "https://codecov.io/gh/o/r/graph/badge.svg"
BADGE_MAIN = "https://codecov.io/gh/o/r/branch/main/graph/badge.svg"
PAGE_MAIN = "https://app.codecov.io/gh/o/r/tree/main"


def titled(text):
    return f'<svg y2="100%"><title>{text}</title></svg>'


def codecov_table(stored="main", upload="2026-01-10T00:00:00Z", pushed="2026-01-10T00:00:00Z"):
    return {
        API_REPO: '{"branch": "%s"}' % stored,
        API_UPLOAD: '{"results": [{"timestamp": "%s"}]}' % upload,
        GH_REPO: '{"default_branch": "main"}',
        GH_COMMIT: '[{"commit": {"committer": {"date": "%s"}}}]' % pushed,
    }


def fetcher(table):
    def fetch(url):
        reply = table.get(url, cl.Reply(404, ""))
        return cl.Reply(200, reply) if isinstance(reply, str) else reply
    return fetch


def judge(tmp_path, text, table=None, name="page.md"):
    page = tmp_path / name
    page.write_text(text, encoding="utf-8")
    found = cl.check(cl.find_links(page, text), fetcher(table or {}), WEEK)
    return [(f.result, f.detail) for f in found]


def results(*args, **kwargs):
    return [result for result, _ in judge(*args, **kwargs)]


def urls(text):
    return [link.url for link in cl.find_links(Path("p.md"), text)]


@pytest.mark.parametrize("text, expected", [
    ("[![CI](a.svg)](b)", ["a.svg", "b"]),
    ("![pic](a.png) and [x](b.md)", ["a.png", "b.md"]),
    ('[x](b.md "a title") [y](<c.md>)', ["b.md", "c.md"]),
    ("[ref]: https://example.com/x", ["https://example.com/x"]),
    ('<a href="b"><img alt="z" src="a"></a>', ["b", "a"]),
    ("[`code` label](b.md)", ["b.md"]),
    ("`[x](no.md)` [y](yes.md)", ["yes.md"]),
    ("[^1]: a footnote", []),
    ("[x](a?b=1&amp;c=2)", ["a?b=1&c=2"]),
    ("```inline``` text\n[x](b.md)", ["b.md"]),
    ("[x](https://example.com/a_(b)) end", ["https://example.com/a_(b)"]),
    ("[x [y] z](b.md)", ["b.md"]),
    ("<a href=b.md>x</a>", ["b.md"]),
    ("[a label\nover two lines](b.md)", ["b.md"]),
    ("<https://example.com/x>", ["https://example.com/x"]),
    ("See https://example.com/x, or (https://example.com/y).",
     ["https://example.com/x", "https://example.com/y"]),
])
def test_find_links_reads_each_form(text, expected):
    assert urls(text) == expected


def test_fenced_code_is_skipped_and_the_text_after_it_is_not():
    text = "````md\n[a](1)\n```\n[b](2)\n````\n[c](3)\n~~~\n[d](4)\n~~~\n[e](5)"
    assert urls(text) == ["3", "5"]


def test_gradient_percentage_is_not_the_badge_text():
    assert cl.badge_text(CODECOV.format(value="unknown")) == "codecov codecov unknown unknown"
    assert cl.badge_text(titled("license: MIT")) == "license: MIT"


@pytest.mark.parametrize("svg", [
    CODECOV.format(value="unknown"), titled("CI - no status"), titled("pypi: not found"),
    titled("pypi: package not found or invalid"),
])
def test_badge_text_without_data_is_broken(tmp_path, svg):
    assert results(tmp_path, f"![b]({SITE}/b.svg)", {SITE + "/b.svg": svg}) == [cl.Result.BROKEN]


@pytest.mark.parametrize("svg", [
    CODECOV.format(value="93%"), titled("CI - passing"), titled("unknown-tool: v1.2"),
])
def test_badge_with_data_is_ok(tmp_path, svg):
    assert results(tmp_path, f"![b]({SITE}/b.svg)", {SITE + "/b.svg": svg}) == [cl.Result.OK]


def test_red_build_is_failing(tmp_path):
    table = {SITE + "/b.svg": titled("CI - failing")}
    assert results(tmp_path, f"![b]({SITE}/b.svg)", table) == [cl.Result.FAILING]


@pytest.mark.parametrize("reply", [
    cl.Reply(403, ""), cl.Reply(429, ""), cl.Reply(503, ""), cl.Reply(0, "timed out"),
    titled("downloads: rate limited by upstream service"),
])
def test_refusal_is_unchecked_not_broken(tmp_path, reply):
    assert results(tmp_path, f"![b]({SITE}/b)", {SITE + "/b": reply}) == [cl.Result.UNCHECKED]


@pytest.mark.parametrize("status", [404, 410])
def test_missing_page_is_broken(tmp_path, status):
    table = {SITE + "/x": cl.Reply(status, "")}
    assert results(tmp_path, f"[x]({SITE}/x)", table) == [cl.Result.BROKEN]


def test_page_text_is_not_judged_like_a_badge(tmp_path):
    table = {SITE + "/x": "<html><svg/>unknown error</html>"}
    assert results(tmp_path, f"[x]({SITE}/x)", table) == [cl.Result.OK]


def test_local_links(tmp_path):
    (tmp_path / "my docs").mkdir()
    text = "# Here\n[a](my%20docs#part) [b](gone.md) [c](#here) [d](mailto:a@example.com)"
    ok, broken = cl.Result.OK, cl.Result.BROKEN
    assert results(tmp_path, text) == [ok, broken, ok, ok]


PAGE = """Set *up*
===
## Use `--dry-run` & [more](x.md)
## Twice
## Twice ##
<a name="Old"></a>
```
# comment in code
```
"""


def test_sections_follow_github_naming():
    assert cl.sections(PAGE) == {"set-up", "use---dry-run--more", "twice", "twice-1", "old"}


@pytest.mark.parametrize("url, expected", [
    ("other.md#twice-1", cl.Result.OK),
    ("other.md#Twice", cl.Result.OK),
    ("other.md#comment-in-code", cl.Result.BROKEN),
    ("#gone", cl.Result.BROKEN),
    ("code.py#L3", cl.Result.OK),
])
def test_missing_section_is_broken(tmp_path, url, expected):
    (tmp_path / "other.md").write_text(PAGE, encoding="utf-8")
    (tmp_path / "code.py").touch()
    assert results(tmp_path, f"[l]({url})") == [expected]


@pytest.mark.parametrize("url, expected", [
    ("https://github.com/o/r/blob/main/docs/a.md#twice", cl.Result.OK),
    ("https://github.com/o/r/blob/main/docs/a.md#gone", cl.Result.BROKEN),
    ("https://github.com/O/R#gone", cl.Result.BROKEN),
    ("https://github.com/o/r#readme-title", cl.Result.OK),
    ("https://github.com/other/r/blob/main/docs/a.md#gone", cl.Result.OK),
    ("https://example.com/docs/a.md#gone", cl.Result.OK),
])
def test_section_of_an_absolute_link_into_this_repo(tmp_path, url, expected):
    for command in (["init", "-q"], ["remote", "add", "origin", "git@github.com:o/r.git"]):
        subprocess.run(["git", "-C", str(tmp_path), *command], check=True)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text(PAGE, encoding="utf-8")
    text = f"# Readme title\n[l]({url})"
    assert results(tmp_path, text, {url: "<html/>"}, name="README.md") == [expected]


def test_root_link_starts_at_the_repository(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    (tmp_path / "LICENSE").touch()
    assert results(tmp_path, "[l](/LICENSE)", name="docs/a.md") == [cl.Result.OK]


def test_relative_link_is_reported_only_in_the_page_pypi_shows(tmp_path):
    (tmp_path / "LICENSE").touch()
    assert results(tmp_path, "[l](LICENSE)", name="README.md") == [cl.Result.OK]
    (tmp_path / "pyproject.toml").touch()
    assert results(tmp_path, "[l](LICENSE)", name="README.md") == [cl.Result.RELATIVE]
    assert results(tmp_path, "[l](LICENSE)", name="INSTALL.md") == [cl.Result.OK]


def test_codecov_without_branch_is_broken_when_default_branches_differ(tmp_path):
    table = {**codecov_table(stored="master"), BADGE: CODECOV.format(value="93%"),
             "https://codecov.io/gh/o/r": "<html/>"}
    found = judge(tmp_path, f"[![c]({BADGE})](https://codecov.io/gh/o/r)", table)
    assert [r for r, _ in found] == [cl.Result.BROKEN, cl.Result.BROKEN]
    assert "'master'" in found[0][1] and "'main'" in found[0][1]


@pytest.mark.parametrize("linked", [False, True])
def test_repo_root_skips_an_empty_git_folder(tmp_path, linked):
    page_dir = tmp_path / "docs"
    (page_dir / ".git").mkdir(parents=True)
    if linked:
        (tmp_path / ".git").write_text("gitdir: /elsewhere/.git/worktrees/x\n", encoding="utf-8")
    else:
        (tmp_path / ".git").mkdir()
        (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    assert cl._repo_root(page_dir) == tmp_path.resolve()


def test_spent_anonymous_github_limit_names_the_token(tmp_path):
    table = {**codecov_table(), GH_REPO: cl.Reply(403, ""), BADGE_MAIN: CODECOV.format(value="93%")}
    [(result, detail)] = judge(tmp_path, f"![c]({BADGE_MAIN})", table)
    assert result is cl.Result.UNCHECKED
    assert "GITHUB_TOKEN" in detail


def test_codecov_naming_the_branch_is_ok(tmp_path):
    table = {**codecov_table(stored="master"), BADGE_MAIN: CODECOV.format(value="93%"),
             PAGE_MAIN: "<html/>"}
    assert results(tmp_path, f"[![c]({BADGE_MAIN})]({PAGE_MAIN})", table) == [cl.Result.OK] * 2


@pytest.mark.parametrize("pushed, expected", [
    ("2026-01-17T00:00:00Z", cl.Result.OK), ("2026-01-17T00:00:01Z", cl.Result.STALE),
])
def test_coverage_older_than_the_code_is_stale(tmp_path, pushed, expected):
    table = {**codecov_table(pushed=pushed), BADGE_MAIN: CODECOV.format(value="93%")}
    assert results(tmp_path, f"![c]({BADGE_MAIN})", table) == [expected]


@pytest.mark.parametrize("missing", [API_REPO, API_UPLOAD, GH_REPO, GH_COMMIT])
@pytest.mark.parametrize("reply", [cl.Reply(403, ""), "not json", "[]", "{}"])
def test_codecov_lookup_without_an_answer_is_unchecked(tmp_path, missing, reply):
    table = {**codecov_table(), BADGE_MAIN: CODECOV.format(value="93%"), missing: reply}
    assert results(tmp_path, f"![c]({BADGE_MAIN})", table) == [cl.Result.UNCHECKED]


def test_unknown_badge_stays_broken_when_the_lookup_fails(tmp_path):
    table = {BADGE_MAIN: CODECOV.format(value="unknown")}
    assert results(tmp_path, f"![c]({BADGE_MAIN})", table) == [cl.Result.BROKEN]


def test_each_url_is_fetched_once(tmp_path):
    seen = []

    def fetch(url):
        seen.append(url)
        return cl.Reply(200, "")
    cl.check(cl.find_links(tmp_path, f"[a]({SITE}/x) [b]({SITE}/x)"), fetch, WEEK)
    assert seen == [SITE + "/x"]


def test_main_reports_problems_and_the_count(tmp_path, capsys):
    page = tmp_path / "a.md"
    page.write_text(f"\n[a]({SITE}/x) [b]({SITE}/y)", encoding="utf-8")
    assert cl.main([str(page)], fetcher({SITE + "/x": ""})) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("broken ") and f"{page}:2 link [b]" in lines[0]
    assert lines[1:] == ["examined 2 links: 1 ok, 1 broken"]
    assert cl.main([str(page)], fetcher({SITE + "/x": "", SITE + "/y": ""})) == 0


def test_a_link_that_could_not_be_checked_keeps_the_exit_code_at_one(tmp_path):
    page = tmp_path / "a.md"
    page.write_text(f"[a]({SITE}/x)", encoding="utf-8")
    assert cl.main([str(page)], fetcher({SITE + "/x": cl.Reply(429, "")})) == 1


def test_no_links_is_an_error(tmp_path, capsys):
    page = tmp_path / "a.md"
    page.write_text("only text", encoding="utf-8")
    assert cl.main([str(page)], fetcher({})) == 2
    assert "nothing was checked" in capsys.readouterr().err


def test_unreadable_page_is_an_error(tmp_path, capsys):
    assert cl.main([str(tmp_path / "gone.md")], fetcher({})) == 2
    assert "cannot read" in capsys.readouterr().err


@pytest.mark.parametrize("option", [
    ["--max-age-days", "-1"], ["--max-age-days", "99999999999"], ["--timeout", "0"],
    ["--timeout", "nan"],
])
def test_bad_option_is_refused(option):
    with pytest.raises(SystemExit) as stop:
        cl.main([*option, "a.md"], fetcher({}))
    assert stop.value.code == 2


class Handler(http.server.BaseHTTPRequestHandler):
    """Answers by path; ``seen`` records each path."""

    seen: list = []

    def do_GET(self):
        Handler.seen.append(self.path)
        name, _, rest = self.path.partition("?")
        moved = {"/to": rest, "/endless": "/x"}.get(name)
        self.send_response(302 if moved else 404 if name == "/gone" else 200)
        if moved:
            self.send_header("Location", moved)
        self.end_headers()
        try:
            for _ in range(100 if name in ("/slow", "/endless") else 0):
                self.wfile.write(b"x")
                time.sleep(0.1)
            self.wfile.write((self.headers.get("Authorization") or "none").encode())
        except OSError:
            pass  # The client hung up, which is what these two paths are for.

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    Handler.seen.clear()
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.daemon_threads = True
    httpd.block_on_close = False
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def get(url, timeout=25.0):
    return cl.http_fetch(url, timeout, private=True)


def test_http_fetch_returns_errors_as_replies(server):
    assert get(server + "/gone").status == 404
    assert get("http://host.invalid/").status == 0


def test_http_fetch_reads_no_more_than_the_cap(server, monkeypatch):
    monkeypatch.setattr(cl, "MAX_BODY", 2)
    assert get(server + "/x") == cl.Reply(200, "no")


def test_a_slow_answer_ends_at_the_timeout(server):
    start = time.monotonic()
    assert get(server + "/slow", 0.5).status == 0
    assert time.monotonic() - start < 5


def test_url_with_other_letters_is_fetched(server):
    letter = chr(0xE9)
    assert get(f"{server}/{letter}?q={letter}").status == 200
    assert Handler.seen == ["/%C3%A9?q=%C3%A9"]


def test_host_with_other_letters_goes_out_in_idna_form():
    host = "m" + chr(0xFC) + "nchen.example"
    assert cl._ascii_url(f"https://{host}/a") == "https://xn--mnchen-3ya.example/a"


def test_redirect_is_followed(server):
    assert get(server + "/to?/x") == cl.Reply(200, "none")
    assert get(server + "/to?/gone").status == 404


def test_redirect_loop_ends(server, monkeypatch):
    monkeypatch.setattr(cl, "MAX_REDIRECTS", 2)
    assert get(server + "/to?/to?/to?/x") == cl.Reply(0, "more than 2 redirects")


def test_redirect_body_is_not_read(server):
    start = time.monotonic()
    assert get(server + "/endless") == cl.Reply(200, "none")
    assert time.monotonic() - start < 5


@pytest.mark.parametrize("target", ["ftp://127.0.0.1:1/x", "file:///etc/hosts"])
def test_redirect_to_another_scheme(server, target):
    refused = "redirects to an address that is not http(s)"
    assert get(server + "/to?" + target) == cl.Reply(0, refused)


def test_private_address_is_not_contacted(server, monkeypatch):
    refused = cl.Reply(0, "not a public address: not contacted")
    assert cl.http_fetch(server + "/x") == refused
    assert Handler.seen == []
    monkeypatch.setattr(cl, "_is_public_address", lambda address: address == "127.0.0.1")
    assert cl.http_fetch(server + "/to?http://192.0.2.1/x", 2.0) == refused


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_name_that_turns_private_is_not_contacted(server, monkeypatch, scheme):
    port = int(server.rpartition(":")[2])
    answers = ["1.1.1.1", "127.0.0.1"]
    connected = []

    def lookup(host, *_, **__):
        address = answers.pop(0) if host == "rebind.example" else host
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]
    monkeypatch.setattr(socket, "getaddrinfo", lookup)

    def connect(address, *_, **__):
        connected.append(address)
        raise OSError("not in a test")
    monkeypatch.setattr(socket, "create_connection", connect)
    no_proxy = urllib.request.ProxyHandler({})
    opener = urllib.request.build_opener(no_proxy, cl._NoRedirect, cl._Http, cl._Https)
    monkeypatch.setattr(cl, "_OPENER", opener)
    reply = cl.http_fetch(f"{scheme}://rebind.example:{port}/x", 2.0)
    assert (reply, answers, connected) == (cl.Reply(0, cl.NOT_PUBLIC), [], [])


def test_checked_address_is_the_one_connected_to(server, monkeypatch):
    monkeypatch.setattr(cl, "_is_public_address", lambda address: address == "127.0.0.1")
    port = server.rpartition(":")[2]
    real, looked_up = socket.getaddrinfo, []

    def lookup(host, *args, **kwargs):
        looked_up.append(host)
        return real("127.0.0.1" if host == "name.example" else host, *args, **kwargs)
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    assert cl.http_fetch(f"http://name.example:{port}/x", 5.0).status == 200
    assert Handler.seen == ["/x"]
    assert looked_up.count("name.example") == 2  # The check, then the connection; never a third.


def test_private_proxy_is_used(server, monkeypatch):
    monkeypatch.setattr(cl, "_is_private", lambda host: False)
    opener = cl.urllib.request.build_opener(
        cl.urllib.request.ProxyHandler({"http": server}), cl._NoRedirect, cl._Http, cl._Https)
    monkeypatch.setattr(cl, "_OPENER", opener)
    cl.http_fetch("http://behind-the-proxy.example/x", 5.0)
    assert Handler.seen == ["http://behind-the-proxy.example/x"]


@pytest.mark.parametrize("host, private", [
    ("127.0.0.1", True), ("10.1.2.3", True), ("169.254.169.254", True), ("::1", True),
    ("::ffff:10.1.2.3", True), ("1.1.1.1", False), ("host.invalid", False),
])
def test_which_addresses_are_private(host, private):
    assert cl._is_private(host) is private


def test_token_goes_to_the_github_api_only(server, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    assert get(server + "/x") == cl.Reply(200, "none")


@pytest.mark.parametrize("url, sent", [
    ("https://api.github.com/repos/o/r", ["Bearer secret", None]),
    ("http://api.github.com/repos/o/r", [None, None]),
    ("https://api.github.com.example.com/x", [None, None]),
])
def test_token_is_not_carried_along_a_redirect(monkeypatch, url, sent):
    seen = []

    class Opener:
        def open(self, request, timeout):
            seen.append(request.get_header("Authorization"))
            if len(seen) == 2:
                raise OSError("stop here")
            headers = http.client.HTTPMessage()
            headers["Location"] = "https://api.github.com/elsewhere"
            raise urllib.error.HTTPError(request.full_url, 302, "Found", headers, io.BytesIO())
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    monkeypatch.setattr(cl, "_OPENER", Opener())
    get(url)
    assert seen == sent


@pytest.mark.parametrize("token, used", [("ghp_x\n", "ghp_x"), ("ghp\nx", ""), ("a b", "")])
def test_token_that_fits_no_header_is_not_used(monkeypatch, token, used):
    # http.client would quote such a header, token included, in its error text.
    monkeypatch.setenv("GITHUB_TOKEN", token)
    assert cl._github_token() == used


# ---- pages as GitHub reads them ----------------------------------------------------------------


@pytest.mark.parametrize("text, expected", [
    ("[https://example.com](https://example.com)", ["https://example.com"]),
    ("- ```sh\n  x\n  ```\n\n[a](b)", ["b"]),
    ("1. ```\n   x\n   ```\n2. [a](b)", ["b"]),
    ("> ```\n> x\n\n[a](b)", ["b"]),
    ("[^1]: https://a.example more https://b.example", ["https://a.example", "https://b.example"]),
    ("[^1]: [a](b.md)", ["b.md"]),
    ("[^1]: word", []),
    ("text\n\n    https://example.com", []),
    ("<pre>https://example.com</pre>", []),
    ("a <code>https://example.com</code> <https://b.example>", ["https://b.example"]),
    ("<!-- https://example.com [a](b) -->", []),
    ("<!-- <a href='b'> -->", []),
    ("<a href='first' href='second'>x</a>", ["first"]),
    ("[a](https://example.com/\u00e4%zz)", ["https://example.com/\u00e4%zz"]),
    ("| h | i | j |\n|---|---|---|\n| ` | [a](b) | ` |", ["b"]),
    ("[unused]: a\n\n[x](b)", ["a", "b"]),
    ("[a](https://example.com/?a=1&section=2&copy=3)", ["https://example.com/?a=1&section=2&copy=3"]),
    ("https://example.com/?a=1&region=2", ["https://example.com/?a=1&region=2"]),
    (r"[a](docs/my\_file.md)", ["docs/my_file.md"]),
    ('<img src="a.png" srcset="b.png 1x,c.png 2x">', ["a.png", "b.png", "c.png"]),
    ('<source srcset="b.png, c.png 640w">', ["b.png", "c.png"]),
    ("| a |\n|---|\n| https://example.com |", ["https://example.com"]),
])
def test_find_links_follows_commonmark(text, expected):
    assert urls(text) == expected


def test_reference_badge_is_judged_as_an_image():
    text = "[![CI][badge]][page]\n\n[badge]: a.svg\n[page]: b\n[unused]: c"
    found = [(link.line, link.kind, link.label, link.url) for link in cl.find_links(Path("p"), text)]
    assert found == [(1, cl.Kind.IMAGE, "CI", "a.svg"), (1, cl.Kind.LINK, "CI", "b"),
                     (5, cl.Kind.LINK, "UNUSED", "c")]


def test_line_numbers():
    text = "# [a](1)\n\none\n[b](2)  \n[c](3)\n\n| h |\n|---|\n| x |\n| [d](4) |\n\n<p>\n<a href=5>\n</p>"
    assert [(link.line, link.url) for link in cl.find_links(Path("p"), text)] == [
        (1, "1"), (4, "2"), (5, "3"), (10, "4"), (13, "5")]


@pytest.mark.parametrize("heading, name", [
    ("## `<name>` option", "name-option"), ("## _foo_ bar", "foo-bar"), ("> ## In a quote", "in-a-quote"),
    ("- ## In a list", "in-a-list"), ("<h1 align='center'>My <b>Tool</b></h1>", "my-tool"),
    ("## snake_case_name", "snake_case_name"), ("## A ![logo](x.png) b", "a--b"),
])
def test_section_name_of_each_heading_form(heading, name):
    assert cl.sections(heading) == {name}


@pytest.mark.parametrize("url", ["other.md#L10", "other.md?plain=1#L10-L12"])
def test_line_number_is_no_section(tmp_path, url):
    (tmp_path / "other.md").write_text(PAGE, encoding="utf-8")
    assert results(tmp_path, f"[l]({url})") == [cl.Result.OK]


@pytest.fixture
def own_repo(tmp_path):
    root = tmp_path / "repo"
    for command in (["init", "-q"], ["remote", "add", "origin", "https://github.com/o/r"]):
        root.mkdir(exist_ok=True)
        subprocess.run(["git", "-C", str(root), *command], check=True)
    return root


@pytest.mark.parametrize("path, expected", [
    ("main/%5C%5Chost%5Cshare%5Cx.md", "not a path of a web page in this checkout"),
    ("main/..%2Fout.md", "points outside the repository in this checkout"),
    ("main//out.md", "no such file in this checkout"),
])
def test_absolute_link_into_this_repo_stays_inside_it(tmp_path, own_repo, path, expected):
    (tmp_path / "out.md").write_text("# s", encoding="utf-8")
    url = f"https://github.com/o/r/blob/{path}#s"
    assert judge(own_repo, f"[a]({url})", {url: ""}) == [(cl.Result.BROKEN, expected)]


@pytest.mark.parametrize("head, ref, expected", [
    ("", "v1.0", cl.Result.OK), ("", "main", cl.Result.BROKEN), ("", "HEAD", cl.Result.BROKEN),
    ("trunk", "trunk", cl.Result.BROKEN), ("trunk", "main", cl.Result.OK),
])
def test_section_is_checked_on_the_default_branch_only(own_repo, head, ref, expected):
    if head:
        subprocess.run(["git", "-C", str(own_repo), "symbolic-ref", "refs/remotes/origin/HEAD",
                        f"refs/remotes/origin/{head}"], check=True)
    url = f"https://github.com/o/r/blob/{ref}/page.md#gone"
    assert results(own_repo, f"[a]({url})", {url: ""}) == [expected]


@pytest.mark.parametrize("host", ["%31%32%37.0.0.1", "localhos%74", "x%40127.0.0.1", chr(0xFF05) + "31"])
@pytest.mark.parametrize("private", [False, True])
def test_encoded_host_is_never_contacted(server, host, private):
    port = server.rpartition(":")[2]
    refused = cl.Reply(0, "leads to a malformed address")
    assert cl.http_fetch(f"http://{host}:{port}/x", 2.0, private) == refused
    if private and host.isascii():
        assert get(f"{server}/to?http://{host}:{port}/x") == refused
    assert "/x" not in Handler.seen


def test_wide_digits_are_judged_as_the_address_they_become(server):
    host = "".join(chr(ord(char) + 0xFEE0) if char.isdigit() else char for char in "127.0.0.1")
    url = server.replace("127.0.0.1", host) + "/x"
    assert cl.http_fetch(url) == cl.Reply(0, "not a public address: not contacted")


def test_space_in_a_url_is_quoted(server):
    assert get(server + "/a b").status == 200
    assert Handler.seen == ["/a%20b"]


def test_without_the_markdown_package_it_says_how_to_start(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cl, "MarkdownIt", None)
    assert cl.main([str(tmp_path / "a.md")], fetcher({})) == 2
    assert "uv run --script" in capsys.readouterr().err


def test_the_script_can_be_imported_without_its_package():
    code = "import sys; sys.modules['markdown_it'] = None; import check_links; sys.exit(check_links.main([]))"
    done = subprocess.run([sys.executable, "-c", code], cwd=Path(cl.__file__).parent,
                          capture_output=True, encoding="utf-8", check=False)
    assert (done.returncode, "uv run --script" in done.stderr) == (2, True)


# ---- hostile pages -----------------------------------------------------------------------------


@contextlib.contextmanager
def _one_core():
    """Keep this process on one core while it is timed: fast and slow cores differ up to 3x."""
    if not hasattr(os, "sched_setaffinity"):
        yield
        return
    allowed = os.sched_getaffinity(0)
    # Chosen by process id: parallel test workers all on one core would only queue up there.
    os.sched_setaffinity(0, {sorted(allowed)[os.getpid() % len(allowed)]})
    try:
        yield
    finally:
        os.sched_setaffinity(0, allowed)


_GROWTH = 8  # the large text is this many times the small one


def _seconds(work, text, calls=1):
    """CPU seconds of `calls` calls, without Python's garbage collector.

    The collector also walks the objects the rest of the test run keeps alive, and the large text
    triggers it more often than the small one: with a million objects in memory a linear scan
    measured 12 to 19 times the time for 8 times the text, and 8 to 10 times without it."""
    was_enabled = gc.isenabled()
    gc.collect()
    gc.disable()
    try:
        start = time.process_time()
        for _ in range(calls):
            work(text)
        return time.process_time() - start
    finally:
        if was_enabled:
            gc.enable()


def _arm_times(work, small, large):
    """CPU seconds for the same amount of text in both arms, from the round with the middle ratio.

    The small text is scanned _GROWTH times per round, so a linear scan takes equally long in both
    arms. A single small scan ends within one tick of a coarse clock (15.6 ms on Windows) and then
    reads as 0 seconds, which no large arm stays under.

    The arms take turns: a machine that changes speed once spoils one round of three, while the
    best time of each arm on its own would pair a fast small arm with a slow large one."""
    with _one_core():
        rounds = [(_seconds(work, small, _GROWTH), _seconds(work, large)) for _ in range(3)]
    rounds.sort(key=lambda arms: arms[1] / arms[0] if arms[0] > 0 else float("inf"))
    return rounds[1]


def _links(text):
    cl.find_links(Path("p.md"), text)


@pytest.mark.parametrize("work, head, unit, tail", [
    (_links, "", unit, "") for unit in (
        "[![", "![", "[](", "[](<", "<img ", "<a ", "`a``b", "[a]", "](a", "https://", "[x](y)",
        "[x](y)\n", "https://e.com/)", "[](a (", "[a]: b", "<a href=", "[",
        "<!--", "<div><a ", "<div>&", "> ", "- ", "&amp;", "*a_", "|a", "<img srcset='a,")
] + [
    (cl.sections, "", "<a ", ""), (cl.sections, "", "# a\n", ""), (cl.sections, "# a", " ", "b"),
    (cl.sections, "# a", "#", "b"), (cl.sections, "# ", "[", ""), (cl.sections, "# ", "<", ""),
    (cl.badge_text, "", "<title", ""), (cl.badge_text, "", "<", ""),
    (cl.badge_text, "", "<title>", ""),
])
def test_time_grows_linearly(work, head, unit, tail):
    small, large = _arm_times(work, *(head + unit * count + tail for count in (4000, 4000 * _GROWTH)))
    assert large < 0.05 or large < 3 * small


def test_the_growth_check_sees_a_quadratic_scan():
    # Sized to take several times the 0.05 s floor on a fast core: a scan that ends near the floor
    # fails here on speed alone.
    def scan(text):
        return [sum(1 for _ in text) for _ in range(len(text) // 40)]

    small, large = _arm_times(scan, "a" * 4000, "a" * 4000 * _GROWTH)
    assert large >= 0.05 and large >= 3 * small


@pytest.mark.parametrize("url", ["http://[bad/x", "//[x", "http:///x", "http://h:99999/"])
def test_malformed_url_is_broken(tmp_path, url):
    assert results(tmp_path, f"[a](<{url}>)") == [cl.Result.BROKEN]


def test_link_without_a_target_is_broken(tmp_path):
    assert judge(tmp_path, "[a]()") == [(cl.Result.BROKEN, "names no target")]


def test_file_name_too_long_is_broken(tmp_path):
    assert results(tmp_path, f"[a]({'x' * 300}.md)") == [cl.Result.BROKEN]


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs file modes")
def test_unreadable_target_is_unchecked(tmp_path):
    other = tmp_path / "other.md"
    other.write_text("# x", encoding="utf-8")
    other.chmod(0)
    assert results(tmp_path, "[a](other.md#x)") == [cl.Result.UNCHECKED]


@pytest.mark.parametrize("url", [r"\\host.invalid\share\a.md", "%5C%5Chost.invalid%5Ca.md"])
def test_backslash_path_is_broken(tmp_path, url):
    assert judge(tmp_path, f"[a]({url})") == [(cl.Result.BROKEN, "not a path of a web page")]


def test_path_outside_the_repository_is_broken(tmp_path):
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    (root / ".git" / "HEAD").write_text("ref: refs/heads/main", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("x", encoding="utf-8")
    assert judge(root, "[a](../secret.txt)") == [
        (cl.Result.BROKEN, "points outside the repository")]


def test_badge_text_is_judged_whole(tmp_path):
    table = {SITE + "/b.svg": titled("x" * 90 + ": unknown")}
    assert results(tmp_path, f"![b]({SITE}/b.svg)", table) == [cl.Result.BROKEN]


@pytest.mark.parametrize("url, expected", [
    ("mailto:a@example.com", cl.Result.OK), ("TEL:123", cl.Result.OK),
    ("htps://example.com", cl.Result.UNCHECKED), ("ftp://example.com/x", cl.Result.UNCHECKED),
    ("file:///nope", cl.Result.UNCHECKED),
])
def test_schemes(tmp_path, url, expected):
    assert results(tmp_path, f"[a]({url})") == [expected]


def test_output_is_escaped():
    link = cl.Link(Path("p.md"), 1, cl.Kind.LINK, chr(0x9B) + chr(0x202E), chr(27) + "[2J")
    line = cl.report([cl.Finding(link, cl.Result.BROKEN, chr(7) + chr(0xE9))])[0]
    assert line.isprintable()
    assert r"\x1b[2J" in line and r"\x9b" + "\\" + "u202e" in line and chr(0xE9) in line


def test_without_a_file_every_page_of_the_repository_is_checked(tmp_path, monkeypatch, capsys):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("no.md\n", encoding="utf-8")
    for name in ("--help y.md", "NEW.MD", "no.md"):
        (tmp_path / name).write_text(f"[x]({SITE}/x)", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "--", "--help y.md"], check=True)
    monkeypatch.chdir(tmp_path)
    assert cl.main([], fetcher({SITE + "/x": ""})) == 0
    assert "examined 2 links" in capsys.readouterr().out
