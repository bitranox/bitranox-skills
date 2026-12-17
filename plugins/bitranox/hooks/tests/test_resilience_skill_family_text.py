"""Text checks for the resilience skill family, which ships no scripts.

The family is a language-neutral router and one companion per language. Its text breaks silently
in six ways: front matter a YAML loader rejects, a `bitranox:<name>` cross-reference to a skill
that does not exist, a routing link lost on one side, a router that leaves a language without a
companion unanswered, a rule lost in the split (or a language's call growing back into the
router), and a must-hold rule sliding past the 20,000 characters a compaction keeps.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"
GENERIC = "coding-resilience"
PYTHON = "coding-python-resilience"
RUST = "coding-rust-resilience"
COMPANIONS = (PYTHON, RUST)
FAMILY = (GENERIC, *COMPANIONS)
REFERENCE = re.compile(r"bitranox:([a-z0-9][a-z0-9-]*[a-z0-9])")
ROUTE_HEADING = "## Route by language"
# After a compaction Claude Code keeps the first 20,000 characters of an invoked skill, the
# directory line included.
COMPACTION_KEEP = 20_000 - 300

# Rules the router keeps, by a phrase of each.
NEUTRAL_RULES = (
    "**Retry with backoff + jitter, always under a hard timeout.**",
    "**A client timeout ends the WAIT, not the work.**",
    "**A strict status read stays strict for a DECISION, not inside a bounded WAIT.**",
    "against one portable cap, 2147483 s",
    "**Health-check, evict, replace.**",
    "**Answers from untrusted peers",
    "**Circuit breaker for a repeatedly-failing dependency.**",
    "**Before automating a DISRUPTIVE remedy",
    "**Degrade gracefully.**",
    "**Before a NON-IDEMPOTENT action, a busy target means wait, then refuse.**",
    "**Guard resources.**",
    "**ISOLATE each item in a batch of INDEPENDENT tasks.**",
)
# Python calls and behaviour the split moved out of the router, by a phrase of each.
MOVED_TO_PYTHON = (
    "`@retry(stop=stop_after_attempt(n), wait=wait_exponential_jitter())`",
    "`httpx2.Client(timeout=...)`",
    "`asyncio.wait_for(coro, timeout=)`",
    "`threading.TIMEOUT_MAX`",
    "`OverflowError: timeout doesn't fit into C timeval`",
    "`float(10**400)` raises `OverflowError`",
    "`math.isfinite()`",
    "`str()` of an int over 4300 digits raises `ValueError`",
    "`shutil.disk_usage`",
    "`os.cpu_count`",
    "**A cancel of a task that is awaiting another task arrives THROUGH the awaited child.**",
    "await asyncio.wait({child})",
    "task is not None and task.cancelling()",
    "**`Server.wait_closed()` waits for every client connection",
    "server.abort_clients()",
    "writer.transport.abort()",
)
# What the Rust companion states as measured, by a phrase of each.
RUST_RULES = (
    "**`tokio::time::timeout` drops the future it wraps",
    "**`timeout` around a `JoinHandle` leaves the task running.**",
    "`handle.abort()`",
    "**A running `spawn_blocking` closure cannot be cancelled.**",
    "`AtomicBool`",
    "`Runtime::shutdown_timeout(d)`",
    "**The async and the blocking `reqwest` client have different defaults.**",
    "`read_timeout`",
)
PYTHON_ONLY = ("tenacity", "httpx2", "asyncio", "TIMEOUT_MAX", "isfinite", "shutil.", "os.cpu_count")
RUST_ONLY = ("tokio", "reqwest", "JoinHandle", "spawn_blocking")


def _text(skill):
    return (SKILLS_DIR / skill / "SKILL.md").read_text(encoding="utf-8")


def _body(skill):
    return _text(skill).split("\n---\n", 1)[1]


def _flat(text):
    return " ".join(text.split())


def _front_matter(skill):
    lines = _text(skill).split("\n")
    assert lines[0] == "---", f"{skill}: SKILL.md does not open with front matter"
    end = lines.index("---", 1)
    return yaml.safe_load("\n".join(lines[1:end]))


def _references(skill):
    return sorted(set(REFERENCE.findall(_text(skill))))


def _route_section():
    body = _body(GENERIC)
    assert f"\n{ROUTE_HEADING}\n" in body, f"{GENERIC} has no {ROUTE_HEADING!r} section"
    return body.split(f"\n{ROUTE_HEADING}\n", 1)[1].split("\n## ", 1)[0]


@pytest.mark.parametrize("skill", FAMILY)
def test_front_matter_parses_to_name_and_description_only(skill):
    meta = _front_matter(skill)
    assert sorted(meta) == ["description", "name"]
    assert meta["name"] == skill
    assert meta["description"].startswith("Use when ")
    assert len(meta["description"]) <= 1024


@pytest.mark.parametrize("skill", FAMILY)
def test_every_cross_reference_names_an_existing_skill(skill):
    refs = _references(skill)
    assert refs, f"{skill}: no bitranox: reference found, so this check examined nothing"
    missing = [ref for ref in refs if not (SKILLS_DIR / ref / "SKILL.md").is_file()]
    assert missing == [], f"{skill} points at skills that do not exist: {missing}"


@pytest.mark.parametrize("companion", COMPANIONS)
def test_the_router_routes_to_each_companion_in_body_and_description(companion):
    assert f"`bitranox:{companion}`" in _route_section(), f"{ROUTE_HEADING} lacks {companion}"
    assert companion in _front_matter(GENERIC)["description"]


@pytest.mark.parametrize("companion", COMPANIONS)
def test_each_companion_loads_the_router(companion):
    assert _front_matter(companion)["description"].endswith(f"Loads alongside bitranox:{GENERIC}.")
    head = _flat(_body(companion).split("\n# ", 1)[1].split("\n", 1)[1][:300])
    assert head.startswith(f"Invoke `bitranox:{GENERIC}` as well"), head


def test_the_router_maps_a_language_without_a_companion_by_role():
    route = _flat(_route_section())
    assert "**Any other language**" in route
    assert "map each part by its role" in route


@pytest.mark.parametrize("phrase", NEUTRAL_RULES)
def test_the_router_keeps_each_neutral_rule(phrase):
    assert _flat(phrase) in _flat(_text(GENERIC))


@pytest.mark.parametrize("phrase", MOVED_TO_PYTHON)
def test_the_python_companion_holds_each_moved_rule(phrase):
    assert _flat(phrase) in _flat(_text(PYTHON))


@pytest.mark.parametrize("phrase", RUST_RULES)
def test_the_rust_companion_holds_each_measured_rule(phrase):
    assert _flat(phrase) in _flat(_text(RUST))


def test_the_router_names_no_language_call():
    # The route table names the companion's content, so only the text around it is judged.
    rest = _body(GENERIC).replace(_route_section(), "")
    found = [token for token in PYTHON_ONLY + RUST_ONLY if token in rest]
    assert found == [], f"{GENERIC} names language calls outside its route section: {found}"


@pytest.mark.parametrize("skill", FAMILY)
def test_every_rule_survives_a_compaction(skill):
    assert len(_body(skill)) < COMPACTION_KEEP, f"{skill}: body is {len(_body(skill))} characters"


def test_the_router_sends_library_picks_to_the_library_router():
    description = _front_matter(GENERIC)["description"]
    assert "for library picks see coding-use-modern-libraries" in description


def test_the_router_says_the_cap_turns_into_a_shorter_wait_on_another_platform():
    rule = _flat(_text(GENERIC))
    assert "refused on one platform" in rule
    assert "silently turned into a much SHORTER wait on another" in rule


def test_the_python_companion_names_the_linux_wrap_and_drops_the_never_sees_it_claim():
    text = _flat(_text(PYTHON))
    assert "so Linux CI never sees it" not in text
    assert "On Linux, CPython 3.10 and 3.11 accept such a value and wrap it" in text
    assert "3.12 and 3.14 waited the full time" in text
    assert "3.12 and later" not in text


def test_the_python_companion_tests_the_cap_on_every_platform():
    text = _flat(_text(PYTHON))
    assert "on Windows pass the cap itself to a real" not in text
    assert "assert that your own check refuses the cap + 1 on every platform" in text
