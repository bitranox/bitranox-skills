"""Tests for the verbs a cutover or a host retirement needs. ASCII only.

Each verb here replaced a hand-written PHP script that a real cutover or retirement had to write:
`dns list` showing aliases, `dns alias add/rm`, `nat list`/`nat retarget`, `vip list`/`vip rm` and
`snort suppress`. They run against the fake firewall in fake_firewall.py, which recognises every
PHP body by rebuilding it with the module's own builder, so a test that passes here sent exactly
the PHP the verb sends to a real box. Addresses are RFC 5737 documentation ranges throughout.
"""
import json
import pathlib

import fake_firewall as F
import pfsense as P
import pytest

SKILL_DIR = pathlib.Path(P.__file__).resolve().parent.parent


def _run(state, tmp_path, *argv, as_json=False):
    """One CLI run against a fake holding `state`; returns (rc, fake)."""
    fake = F.FakeFirewall(state, P)
    full = ["--host", "192.0.2.1", "--snapshot-dir", str(tmp_path / "snaps"),
            *(["--json"] if as_json else []), *argv]
    return P.main(full, run=fake), fake


def _writes(fake):
    return [c["stdin"] for c in fake.calls if c["stdin"] and "write_config(" in c["stdin"]]


def _remote(fake):
    return [c["argv"][-1] for c in fake.calls if c["argv"][-1] != "php"]


def _snapshots(tmp_path):
    return sorted((tmp_path / "snaps").glob("config-*.xml")) if (tmp_path / "snaps").exists() else []


# ---- dns list shows aliases ---------------------------------------------------------------------
def test_dns_list_shows_each_alias_with_its_override_address(tmp_path, capsys):
    rc, _ = _run(F.cutover_state(), tmp_path, "dns", "list")
    out = capsys.readouterr().out
    assert rc == 0
    alias_line = next(line for line in out.splitlines() if "www.example.org" in line)
    assert "192.0.2.62" in alias_line and "alias of example.org" in alias_line
    assert "old-web.example.org" in out
    assert "(2 host overrides, 2 aliases)" in out


def test_dns_list_json_carries_the_aliases(tmp_path, capsys):
    rc, _ = _run(F.cutover_state(), tmp_path, "dns", "list", as_json=True)
    data = json.loads(capsys.readouterr().out)["data"]
    assert rc == 0
    assert data[0]["aliases"] == [{"host": "www", "domain": "example.org", "descr": ""},
                                  {"host": "old-web", "domain": "example.org",
                                   "descr": "the old host's own name"}]
    assert data[1]["aliases"] == []


def test_an_override_reply_without_its_aliases_is_refused():
    with pytest.raises(P.PfsenseError):
        P.Override.from_json({"host": "a", "domain": "example.org", "ip": "192.0.2.1", "descr": ""})


# ---- dns alias add / rm -------------------------------------------------------------------------
def test_dns_alias_add_dry_run_writes_nothing(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "dns", "alias", "add", "--name", "web.example.org",
                    "--alias", "shop.example.org")
    assert rc == 0
    assert _writes(fake) == [] and _snapshots(tmp_path) == []
    assert "DRY RUN" in capsys.readouterr().out


def test_dns_alias_add_snapshots_writes_and_resolves_the_alias(tmp_path):
    state = F.cutover_state()
    rc, fake = _run(state, tmp_path, "--apply", "dns", "alias", "add", "--name", "web.example.org",
                    "--alias", "Shop.Example.org")
    assert rc == 0
    assert len(_snapshots(tmp_path)) == 1 and len(_writes(fake)) == 1
    assert state.hosts[1]["aliases"] == [{"host": "shop", "domain": "example.org",
                                          "description": "added by pfsense.py"}]
    assert _remote(fake)[-2:] == [P.UNBOUND_RESTART, "host shop.example.org 127.0.0.1"]


@pytest.mark.parametrize("taken", ["web.example.org", "www.example.org", "example.org"])
def test_dns_alias_add_refuses_a_name_an_override_or_an_alias_already_answers(taken, tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "dns", "alias", "add",
                    "--name", "web.example.org", "--alias", taken)
    assert rc == 2
    assert _writes(fake) == [] and _snapshots(tmp_path) == []
    assert "already" in capsys.readouterr().err


def test_dns_alias_rm_dry_run_names_the_alias_and_its_override(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "dns", "alias", "rm", "--alias", "old-web.example.org")
    out = capsys.readouterr().out
    assert rc == 0 and _writes(fake) == []
    assert "old-web.example.org" in out and "example.org" in out


def test_dns_alias_rm_removes_it_and_resolves_the_override_that_held_it(tmp_path, capsys):
    state = F.cutover_state()
    rc, fake = _run(state, tmp_path, "--apply", "dns", "alias", "rm", "--alias", "old-web.example.org")
    out = capsys.readouterr().out
    assert rc == 0
    assert [a["host"] for a in state.hosts[0]["aliases"]] == ["www"]
    assert _remote(fake)[-2:] == [P.UNBOUND_RESTART, "host example.org 127.0.0.1"]
    # A removed alias may be another host's own name, which then needs an override of its own.
    assert "own override" in out


def test_dns_alias_rm_of_a_name_no_override_carries_is_exit_2(tmp_path):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "dns", "alias", "rm", "--alias",
                    "web.example.org")
    assert rc == 2 and _writes(fake) == []


# ---- nat list / nat retarget --------------------------------------------------------------------
def test_nat_list_shows_every_forward_with_its_target(tmp_path, capsys):
    rc, _ = _run(F.cutover_state(), tmp_path, "nat", "list")
    out = capsys.readouterr().out
    assert rc == 0
    assert "203.0.113.154:443" in out and "192.0.2.20:443" in out and "web https" in out
    assert "(disabled)" in out
    assert "(3 port forwards)" in out


def test_nat_retarget_dry_run_names_what_it_would_change_and_writes_nothing(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "nat", "retarget", "--descr", "web https",
                    "--to", "192.0.2.62")
    out = capsys.readouterr().out
    assert rc == 0 and _writes(fake) == [] and _snapshots(tmp_path) == []
    assert "DRY RUN" in out and "192.0.2.20 -> 192.0.2.62" in out


def test_nat_retarget_needs_a_selector(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "nat", "retarget", "--to", "192.0.2.62")
    assert rc == 2 and fake.calls == []
    assert "--descr" in capsys.readouterr().err


@pytest.mark.parametrize(("selector", "found"), [
    (["--dest", "203.0.113.154"], 2),          # two forwards on the address, --expect defaults to 1
    (["--descr", "nothing like it"], 0),
])
def test_nat_retarget_refuses_a_selection_whose_count_is_not_the_expected_one(selector, found, tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "nat", "retarget", *selector, "--to", "192.0.2.62")
    assert rc == 2 and _writes(fake) == [] and _snapshots(tmp_path) == []
    assert f"matches {found} port forward" in capsys.readouterr().err


def test_nat_retarget_moves_every_expected_forward_and_its_linked_rule_then_reloads(tmp_path):
    state = F.cutover_state()
    rc, fake = _run(state, tmp_path, "--apply", "nat", "retarget", "--dest", "203.0.113.154",
                    "--expect", "2", "--to", "192.0.2.62")
    assert rc == 0
    assert len(_snapshots(tmp_path)) == 1 and len(_writes(fake)) == 1
    assert [r["target"] for r in state.nat[:2]] == ["192.0.2.62", "192.0.2.62"]
    assert state.nat[2]["target"] == "192.0.2.25"
    assert state.filter[0]["destination"]["address"] == "192.0.2.62"       # linked: follows the forward
    assert state.filter[1]["destination"]["address"] == "192.0.2.20"       # separate: left alone
    assert _remote(fake)[-2:] == ["/etc/rc.filter_configure_sync", "pfctl -sn"]


def test_nat_retarget_reports_the_separate_pass_rules_for_the_old_and_the_new_target(tmp_path, capsys):
    rc, _ = _run(F.cutover_state(), tmp_path, "--apply", "--json", "nat", "retarget", "--descr", "web https",
                 "--to", "192.0.2.62")
    data = json.loads(capsys.readouterr().out)["data"]
    assert rc == 0
    assert [r["descr"] for r in data["pass_rules"]["old_target"]] == ["web https"]
    assert [r["descr"] for r in data["pass_rules"]["new_target"]] == ["proxy https"]


def test_nat_retarget_warns_when_no_pass_rule_names_the_new_target(tmp_path, capsys):
    rc, _ = _run(F.cutover_state(), tmp_path, "--apply", "nat", "retarget", "--descr", "web https",
                 "--to", "192.0.2.99")
    assert rc == 0
    assert "no enabled pass rule" in capsys.readouterr().out


def test_nat_retarget_whose_rdr_is_missing_after_the_reload_is_exit_2(tmp_path, capsys):
    state = F.cutover_state()
    fake = F.FakeFirewall(state, P)

    def stale_reload(argv, *, stdin_text=None, timeout=30):
        if argv[-1] == "/etc/rc.filter_configure_sync":
            return 0, "", ""                      # the reload ran, but pf kept the old rules
        return fake(argv, stdin_text=stdin_text, timeout=timeout)

    rc = P.main(["--host", "192.0.2.1", "--snapshot-dir", str(tmp_path / "s"), "--apply", "nat", "retarget",
                 "--descr", "web https", "--to", "192.0.2.62"], run=stale_reload)
    err = capsys.readouterr().err
    assert rc == 2
    assert "written to config.xml" in err and "192.0.2.62" in err


# ---- vip list / vip rm --------------------------------------------------------------------------
def test_vip_list_reads_the_proxyarp_vips_from_the_config(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "vip", "list")
    out = capsys.readouterr().out
    assert rc == 0
    assert "proxyarp" in out and "203.0.113.153/32" in out and "lan alias" in out
    assert not any(cmd.startswith("ifconfig") for cmd in _remote(fake))


def test_vip_rm_dry_run_sends_no_write_and_takes_no_snapshot(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "vip", "rm", "--address", "203.0.113.153")
    assert rc == 0 and _writes(fake) == [] and _snapshots(tmp_path) == []
    assert "DRY RUN" in capsys.readouterr().out


def test_vip_rm_refuses_while_a_port_forward_names_the_address(tmp_path, capsys):
    state = F.cutover_state()
    rc, fake = _run(state, tmp_path, "--apply", "vip", "rm", "--address", "203.0.113.154")
    assert rc == 2 and _writes(fake) == [] and _snapshots(tmp_path) == []
    assert len(state.vips) == 4
    assert "port forward" in capsys.readouterr().err


def test_vip_rm_of_a_proxyarp_vip_restarts_choparp_detached_and_reloads_the_filter(tmp_path):
    state = F.cutover_state()
    rc, fake = _run(state, tmp_path, "--apply", "vip", "rm", "--address", "203.0.113.153")
    assert rc == 0
    assert [v["subnet"] for v in state.vips] == ["203.0.113.154", "203.0.113.155", "192.0.2.250"]
    assert state.choparp["igb0"] == ["203.0.113.154/32", "203.0.113.155/32"]
    reconfigure = next(c for c in fake.calls if c["argv"][-1].startswith(P.PROXYARP_RECONFIGURE_PREFIX))
    assert "daemon -f" in reconfigure["argv"][-1]
    assert "interface_proxyarp_configure(" in reconfigure["stdin"]
    assert _remote(fake)[-1] == "/etc/rc.filter_configure_sync"


def test_vip_rm_whose_choparp_still_holds_the_address_is_exit_2(tmp_path, capsys):
    state = F.cutover_state()
    fake = F.FakeFirewall(state, P)

    def stale_choparp(argv, *, stdin_text=None, timeout=30):
        if argv[-1].startswith(P.PROXYARP_RECONFIGURE_PREFIX):
            return 0, ("/usr/local/sbin/choparp -p /var/run/choparp_igb0.pid igb0 auto 203.0.113.153/32 "
                       "203.0.113.154/32 203.0.113.155/32\n"), ""
        return fake(argv, stdin_text=stdin_text, timeout=timeout)

    rc = P.main(["--host", "192.0.2.1", "--snapshot-dir", str(tmp_path / "s"), "--apply", "vip", "rm",
                 "--address", "203.0.113.153"], run=stale_choparp)
    err = capsys.readouterr().err
    assert rc == 2
    assert "removed from config.xml" in err and "choparp" in err


def test_vip_rm_whose_choparp_lost_another_address_is_exit_2(tmp_path, capsys):
    state = F.cutover_state()
    fake = F.FakeFirewall(state, P)

    def lossy_choparp(argv, *, stdin_text=None, timeout=30):
        if argv[-1].startswith(P.PROXYARP_RECONFIGURE_PREFIX):
            return 0, "/usr/local/sbin/choparp -p /var/run/choparp_igb0.pid igb0 auto 203.0.113.154/32\n", ""
        return fake(argv, stdin_text=stdin_text, timeout=timeout)

    rc = P.main(["--host", "192.0.2.1", "--snapshot-dir", str(tmp_path / "s"), "--apply", "vip", "rm",
                 "--address", "203.0.113.153"], run=lossy_choparp)
    assert rc == 2
    assert "203.0.113.155" in capsys.readouterr().err


def test_vip_rm_of_an_ip_alias_checks_the_interface_lost_it(tmp_path):
    state = F.cutover_state()
    rc, fake = _run(state, tmp_path, "--apply", "vip", "rm", "--address", "192.0.2.250")
    assert rc == 0
    assert state.if_addrs["igb1"] == ["192.0.2.1"]
    assert not any(c["argv"][-1].startswith(P.PROXYARP_RECONFIGURE_PREFIX) for c in fake.calls)
    assert "ifconfig igb1" in _remote(fake)


def test_vip_rm_of_an_address_no_vip_holds_is_exit_2(tmp_path):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "vip", "rm", "--address", "203.0.113.200")
    assert rc == 2 and _writes(fake) == []


def test_the_proxyarp_reconfigure_names_a_validated_interface_only():
    with pytest.raises(P.PfsenseError):
        P.proxyarp_reconfigure_command("wan; reboot")
    assert P.PROXYARP_IFACE_RX.search(P.proxyarp_reconfigure_command("opt1")).group(1) == "opt1"


def test_the_choparp_reading_takes_only_the_line_for_the_interface():
    text = ("/usr/local/sbin/choparp -p /var/run/choparp_igb0.pid igb0 auto 203.0.113.153/32\n"
            "/usr/local/sbin/choparp -p /var/run/choparp_igb2.pid igb2 auto 198.51.100.9/32\n")
    assert P.choparp_networks(text, "igb2") == {P.ipaddress.ip_network("198.51.100.9/32")}
    assert P.choparp_networks("", "igb0") == set()


# ---- snort suppress -----------------------------------------------------------------------------
def test_snort_suppress_refuses_a_bare_sid(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "snort", "suppress", "--sid", "2018383")
    assert rc == 2 and fake.calls == []
    assert "snort why" in capsys.readouterr().err


def test_snort_suppress_dry_run_shows_the_line_and_the_list(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "snort", "suppress", "--sid", "1:2018383",
                    "--list", "suppress_wan")
    out = capsys.readouterr().out
    assert rc == 0 and _writes(fake) == [] and _snapshots(tmp_path) == []
    assert "suppress gen_id 1, sig_id 2018383" in out and "suppress_wan" in out


def test_snort_suppress_writes_the_line_reloads_and_checks_the_live_instance(tmp_path):
    state = F.cutover_state()
    rc, fake = _run(state, tmp_path, "--apply", "snort", "suppress", "--sid", "1:2018383",
                    "--list", "suppress_wan")
    assert rc == 0
    assert len(_snapshots(tmp_path)) == 1 and len(_writes(fake)) == 1
    assert "suppress gen_id 1, sig_id 2018383\n" in state.snort_lists[0]["text"]
    body = _writes(fake)[0]
    assert "sync_snort_package_config();" in body and "snort_reload_config($r);" in body
    assert any(cmd.startswith("cat ") and "/supp" in cmd for cmd in _remote(fake))


def test_snort_suppress_with_an_ip_range_writes_the_scoped_pair(tmp_path):
    state = F.cutover_state()
    rc, _ = _run(state, tmp_path, "--apply", "snort", "suppress", "--sid", "1:2018383",
                 "--ip", "198.51.100.7/24", "--list", "suppress_wan")
    text = state.snort_lists[0]["text"]
    assert rc == 0
    assert "suppress gen_id 1, sig_id 2018383, track by_src, ip 198.51.100.0/24" in text
    assert "suppress gen_id 1, sig_id 2018383, track by_dst, ip 198.51.100.0/24" in text


def test_snort_suppress_of_a_line_already_present_writes_nothing(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "snort", "suppress", "--sid", "1:2000",
                    "--list", "suppress_wan")
    assert rc == 0 and _writes(fake) == [] and _snapshots(tmp_path) == []
    assert "already" in capsys.readouterr().out


def test_snort_suppress_refuses_a_list_no_enabled_interface_uses(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "snort", "suppress", "--sid", "1:2018383",
                    "--list", "unused")
    assert rc == 2 and _writes(fake) == []
    assert "no enabled Snort interface" in capsys.readouterr().err


def test_snort_suppress_without_list_refuses_when_several_lists_exist(tmp_path, capsys):
    rc, fake = _run(F.cutover_state(), tmp_path, "--apply", "snort", "suppress", "--sid", "1:2018383")
    assert rc == 2 and _writes(fake) == []
    err = capsys.readouterr().err
    assert "--list" in err and "suppress_wan" in err and "unused" in err


def test_snort_suppress_whose_live_instance_lacks_the_line_is_exit_2(tmp_path, capsys):
    state = F.cutover_state()
    fake = F.FakeFirewall(state, P)

    def stale_supp(argv, *, stdin_text=None, timeout=30):
        result = fake(argv, stdin_text=stdin_text, timeout=timeout)
        if argv[-1].startswith("cat ") and "/supp" in argv[-1]:
            return 0, "suppress gen_id 1, sig_id 2000\n", ""
        return result

    rc = P.main(["--host", "192.0.2.1", "--snapshot-dir", str(tmp_path / "s"), "--apply", "snort",
                 "suppress", "--sid", "1:2018383", "--list", "suppress_wan"], run=stale_supp)
    err = capsys.readouterr().err
    assert rc == 2
    assert "written to config.xml" in err


# ---- the invocation-order traps the skill states ------------------------------------------------
def test_a_connection_option_after_the_verb_is_refused():
    """--fw, --host and the like are global: argparse refuses them after the verb (exit 2)."""
    with pytest.raises(SystemExit) as exc:
        P.build_parser().parse_args(["dns", "list", "--fw", "home"])
    assert exc.value.code == 2


def test_snapshot_dir_after_the_snapshot_verb_is_refused_but_after_a_mutating_verb_is_accepted():
    with pytest.raises(SystemExit):
        P.build_parser().parse_args(["snapshot", "--snapshot-dir", "/x"])
    parsed = P.build_parser().parse_args(["dns", "rm", "--name", "a.example.com", "--snapshot-dir", "/x"])
    assert parsed.snapshot_dir == "/x"


def test_skill_md_states_both_invocation_order_traps():
    skill = " ".join((SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").split())
    assert "php /tmp/x.php --apply" in skill and "php -f /tmp/x.php --apply" in skill
    assert "pfsense.py --fw home --snapshot-dir" in skill


def test_the_retiring_a_host_inventory_names_vips_and_the_live_holder_rule():
    pages = [SKILL_DIR / "SKILL.md", *SKILL_DIR.glob("references/*.md")]
    text = " ".join(" ".join(p.read_text(encoding="utf-8").split()) for p in pages)   # prose wraps anywhere
    assert "virtualip/vip" in text and "choparp" in text
    assert "only when its name or description also names the retiree" in text
    assert "dns list is no complete name inventory" not in text      # dns list now shows aliases
