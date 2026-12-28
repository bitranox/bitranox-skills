"""Tests for secret_patterns: the one credential vocabulary shared by redaction and detection.

Redaction guards what leaves the machine (the classifier's egress), so each test plants a
realistic secret and requires that its VALUE is gone from the output, not merely that a marker
appeared somewhere.
"""

import inspect
import math
import mmap
import os
import sys
import time

import pytest

import secret_patterns as sp

if sys.platform == "win32":
    # No resource module here; os.times() reads the user half of GetProcessTimes.
    def _user_cpu_time():
        return os.times().user

else:
    import resource

    # Per thread where the OS offers it (Linux). macOS has no RUSAGE_THREAD, so it is the whole
    # process there; the arms span equal windows, so another thread's work lands on both alike.
    _RUSAGE_WHO = getattr(resource, "RUSAGE_THREAD", resource.RUSAGE_SELF)

    def _user_cpu_time():
        return resource.getrusage(_RUSAGE_WHO).ru_utime


# Assembled at runtime so this file never holds a literal that a secret scanner flags.
GHP = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
SK_ANT = "sk-ant-" + "api03-" + "x" * 30
AKIA = "AKIA" + "ABCDEFGHIJKLMNOP"
PEM_BODY = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7" * 3
PEM = "-----BEGIN RSA PRIVATE KEY-----\n" + PEM_BODY + "\n-----END RSA PRIVATE KEY-----"


def test_a_token_is_replaced_and_its_value_is_gone():
    text, n = sp.redact("push failed, token was %s, retry" % GHP)
    assert GHP not in text
    assert "[REDACTED]" in text
    assert n == 1
    assert text.startswith("push failed, token was ")


def test_every_known_token_shape_is_redacted():
    for secret in (GHP, SK_ANT, AKIA, "xoxb-" + "1234567890-abcdef"):
        text, n = sp.redact("value: " + secret)
        assert secret not in text, secret
        assert n >= 1


def test_a_private_key_block_is_redacted_whole():
    text, n = sp.redact("cat id_rsa\n" + PEM + "\nok")
    assert PEM_BODY[:40] not in text
    assert "BEGIN RSA PRIVATE KEY" not in text
    assert text.startswith("cat id_rsa\n") and text.endswith("\nok")
    assert n == 1


def test_an_env_line_keeps_its_name_and_loses_its_value():
    text, _ = sp.redact("GITHUB_TOKEN=s3cr3tvalue123\nPATH=/usr/bin\nexport DB_PASSWORD='hunter2'")
    assert "s3cr3tvalue123" not in text and "hunter2" not in text
    assert "GITHUB_TOKEN=" in text and "DB_PASSWORD=" in text
    assert "PATH=/usr/bin" in text  # not a secret-bearing name


def test_a_labelled_value_loses_its_value():
    text, _ = sp.redact("Password: Tr0ub4dor&3 for the admin")
    assert "Tr0ub4dor&3" not in text
    assert text.startswith("Password: ")


def test_url_userinfo_password_is_redacted_but_the_host_stays():
    text, _ = sp.redact("clone https://bob:pa55word@git.example.com/repo.git")
    assert "pa55word" not in text
    assert "git.example.com/repo.git" in text


def test_a_bearer_header_value_is_redacted():
    text, _ = sp.redact('curl -H "Authorization: Bearer abcDEF123456789xyz" https://x')
    assert "abcDEF123456789xyz" not in text


@pytest.mark.parametrize("token", [
    "a1bcdefg",                 # short, but carries a digit
    "k" * 20,                   # no digit, but token-length
    "pyMoVxMBLqHnWwon/YfEowWVjpHJ",
])
def test_a_bearer_value_with_a_digit_or_token_length_is_still_redacted(token):
    # Prose after "bearer" is a short all-letter word; a token has a digit or is long. Both
    # token shapes must keep being redacted once the prose shape is not.
    text, n = sp.redact("Authorization: Bearer " + token)
    assert token not in text and n == 1


def test_extra_literals_are_redacted_even_without_a_known_shape():
    # The classifier's own API key has no public format; it is passed as a literal.
    key = "q" * 108
    text, n = sp.redact("the key is %s ok" % key, extra_literals=[key])
    assert key not in text and n == 1


def test_prose_that_only_mentions_secrets_is_untouched():
    prose = "Never commit a password or a token; load the api key from a keyfile instead."
    assert sp.redact(prose) == (prose, 0)


def test_a_non_secret_env_line_is_untouched():
    assert sp.redact("HOME=/home/x\nLANG=C.UTF-8") == ("HOME=/home/x\nLANG=C.UTF-8", 0)


def test_holds_a_credential_agrees_with_redaction():
    assert sp.holds_a_credential("x " + GHP)
    assert sp.holds_a_credential("Password: hunter2")
    assert not sp.holds_a_credential("never commit a password")


def test_find_secrets_labels_each_known_shape():
    labels = {label for label in sp.find_secret_labels("a %s b %s" % (GHP, AKIA))}
    assert labels == {"GitHub token", "AWS access key id"}


# --- token formats ------------------------------------------------------------------------------

ALNUM = "Ab3dE5fG7h" * 20
PGP = ("-----BEGIN PGP PRIVATE KEY BLOCK-----\n\n" + PEM_BODY
       + "\n-----END PGP PRIVATE KEY BLOCK-----")
ELIDED_PEM = "-----BEGIN RSA PRIVATE KEY-----\n...\n-----END RSA PRIVATE KEY-----"
# A BEGIN line and two key lines, as `head -3 id_rsa` or a capped tool output shows it.
TRUNCATED = "-----BEGIN RSA PRIVATE KEY-----\n" + PEM_BODY[:64] + "\n" + PEM_BODY[64:128]


@pytest.mark.parametrize("secret", [
    "sk-" + "proj-" + ALNUM[:30] + "_-" + ALNUM[:60],   # current OpenAI project key
    "sk-" + "svcacct-" + ALNUM[:30] + "-" + ALNUM[:40],  # service-account key
    "gh" + "o_" + ALNUM[:36],                             # GitHub OAuth token
    "gh" + "u_" + ALNUM[:36],                             # GitHub user-to-server token
    "gh" + "r_" + ALNUM[:36],                             # GitHub refresh token
    "glpat-" + ALNUM[:26],                                # GitLab token longer than 20
    "sk-" + "proj-" + ALNUM[:80],                         # project key, alphanumeric body
])
def test_current_token_formats_are_found_and_redacted(secret):
    assert sp.find_secret_labels("x " + secret + " y"), secret
    text, n = sp.redact("x " + secret + " y")
    assert secret not in text and n == 1, text


def test_a_legacy_openai_key_is_labelled_once():
    assert sp.find_secret_labels("sk-" + ALNUM[:48]) == ["OpenAI-style key"]


def test_an_anthropic_key_is_labelled_once_not_also_as_openai():
    assert sp.find_secret_labels(SK_ANT + "x" * 20) == ["Anthropic API key"]


def test_a_long_kebab_identifier_starting_sk_is_not_a_key():
    ident = "sk-" + "-".join(["learn"] * 12)
    assert sp.find_secret_labels(ident) == []


# --- private key blocks --------------------------------------------------------------------------


def test_a_pgp_private_key_block_is_found_and_redacted():
    assert len(list(sp.real_private_key_blocks(PGP))) == 1
    assert sp.holds_a_credential(PGP)
    text, n = sp.redact("gpg --export-secret-keys\n" + PGP + "\ndone")
    assert PEM_BODY[:40] not in text and n == 1
    assert text.endswith("\ndone")


def test_an_elided_example_before_a_real_key_does_not_hide_the_real_key():
    both = ELIDED_PEM + "\nthe real one:\n" + PEM
    assert len(list(sp.real_private_key_blocks(both))) == 1
    assert sp.holds_a_credential(both)


def test_an_elided_example_alone_is_not_a_real_key():
    assert list(sp.real_private_key_blocks(ELIDED_PEM)) == []
    assert not sp.holds_a_credential(ELIDED_PEM)


def test_a_key_body_longer_than_8000_chars_is_still_a_key():
    big = "-----BEGIN RSA PRIVATE KEY-----\n" + "A" * 9000 + "\n-----END RSA PRIVATE KEY-----"
    assert len(list(sp.real_private_key_blocks(big))) == 1
    text, _ = sp.redact(big)
    assert "A" * 100 not in text


def test_a_truncated_key_with_no_end_line_is_redacted():
    text, n = sp.redact("head -3 id_rsa\n" + TRUNCATED + "\n")
    assert PEM_BODY[:40] not in text and PEM_BODY[64:100] not in text
    assert text.startswith("head -3 id_rsa\n") and n == 1
    assert sp.holds_a_credential(TRUNCATED)
    assert len(list(sp.real_private_key_blocks(TRUNCATED))) == 1


def test_a_truncated_encrypted_key_is_redacted_past_its_armour_headers():
    head = ("-----BEGIN RSA PRIVATE KEY-----\nProc-Type: 4,ENCRYPTED\n"
            "DEK-Info: AES-128-CBC,0123456789ABCDEF\n\n" + PEM_BODY[:64])
    text, n = sp.redact(head)
    assert PEM_BODY[:40] not in text and n == 1


def test_a_truncated_key_inside_a_json_string_is_redacted():
    line = '{"private_key": "-----BEGIN PRIVATE KEY-----\\n' + PEM_BODY[:64] + "\\n" + PEM_BODY[64:100]
    text, n = sp.redact(line)
    assert PEM_BODY[:40] not in text and PEM_BODY[64:100] not in text, text
    assert n >= 1


def test_a_bare_begin_line_in_prose_is_neither_redacted_nor_a_key():
    prose = "A key file starts with -----BEGIN RSA PRIVATE KEY----- and nothing else here."
    assert sp.redact(prose) == (prose, 0)
    assert list(sp.real_private_key_blocks(prose)) == []


def test_a_truncated_key_with_too_little_material_is_not_a_committed_key():
    # Redaction takes any key line; the commit gate wants real material, as for a complete block.
    short = "-----BEGIN RSA PRIVATE KEY-----\n" + PEM_BODY[:40]
    assert list(sp.real_private_key_blocks(short)) == []
    assert sp.redact(short) == ("[REDACTED]", 1)


def test_a_complete_block_is_not_reported_twice_by_the_truncation_rule():
    assert len(list(sp.real_private_key_blocks(PEM))) == 1
    assert sp.redact(PEM)[1] == 1


def test_a_truncated_key_before_a_complete_one_counts_both():
    assert len(list(sp.real_private_key_blocks(TRUNCATED + "\n" + PEM))) == 2


def test_an_elided_body_long_enough_to_pass_is_still_an_example():
    # The "..." marker alone decides it: the body carries well over the minimum of base64.
    elided = ("-----BEGIN RSA PRIVATE KEY-----\n" + PEM_BODY[:80] + "\n...\n" + PEM_BODY[:80]
              + "\n-----END RSA PRIVATE KEY-----")
    assert list(sp.real_private_key_blocks(elided)) == []


# --- labelled values ------------------------------------------------------------------------------


@pytest.mark.parametrize("line, value", [
    ('{"password": "hunter2xyz"}', "hunter2xyz"),
    ("{'password': 'hunter2xyz'}", "hunter2xyz"),
    ('"SecretAccessKey": "wJalrXUtnFEMIK7MDENG"', "wJalrXUtnFEMIK7MDENG"),
    ("  POSTGRES_PASSWORD: hunter2xyz", "hunter2xyz"),
    ("docker run -e DB_PASSWORD=hunter2xyz img", "hunter2xyz"),
    ("PASSWD=hunter2xyz", "hunter2xyz"),
    ("PRIVATE_KEY=abcdef123456", "abcdef123456"),
    ("PGPASSWORD=hunter2xyz psql", "hunter2xyz"),
    ("SMTPPASS=hunter2xyz", "hunter2xyz"),
    # The secret word need not be the last one.
    ("SECRET_KEY_BASE=abc123def", "abc123def"),
    ("DB_PASSWORD_PROD=hunter2xyz", "hunter2xyz"),
    ("GITHUB_TOKEN_2=hunter2xyz", "hunter2xyz"),
    ("client_secret_value: hunter2xyz", "hunter2xyz"),
    ("NPMTOKEN=hunter2xyz", "hunter2xyz"),
    ("DBPWD=hunter2xyz", "hunter2xyz"),
    ("GOOGLECREDENTIALS=hunter2xyz", "hunter2xyz"),
    ("spring.datasource.password=hunter2xyz", "hunter2xyz"),
    ("X-Api-Key: hunter2xyz", "hunter2xyz"),
    ("api key = hunter2xyz", "hunter2xyz"),
    ("GET /v1/items?token=hunter2xyz HTTP/1.1", "hunter2xyz"),
    ('password: "two words"', "two words"),
    ('"password": "cut off here', "cut off here"),
])
def test_structured_and_mid_line_secret_values_are_redacted(line, value):
    text, n = sp.redact(line)
    assert value not in text and n >= 1, text
    assert sp.holds_a_credential(line), line


def test_a_quoted_value_keeps_its_quotes_and_the_name():
    assert sp.redact('{"password": "hunter2xyz", "user": "bob"}') == (
        '{"password": "[REDACTED]", "user": "bob"}', 1)


@pytest.mark.parametrize("line", [
    '"input_tokens": 1234',
    "max_tokens: 800",
    "MAX_TOKENS=800",
    "token_count: 800",
    "max_token: 800",
    "password_policy: strict",
    "git -c credential.helper='!gh auth git-credential' push",
    "user ALL=(ALL) NOPASSWD: ALL",
    # A memory slug followed by its hook line: a sentence, not a variable.
    "feedback-masking-a-secret-with-var-fallback-leaks-its-value: When masking",
    "semdex-mcp-server-surface-and-where-its-token-usage-lives: When running",
    "chunker-semantic-no-max-token-enforcement: When using",
    # A secret word followed by a tail naming something ABOUT the secret.
    "API_KEY_ID=AKIDEXAMPLE123",
    "PASSWORD_FILE=/run/secrets/x",
    "TREE_DENSITY_TOKENS=3",
    "_BYPASS_ENV=1",
    "credential.helper=store",
    "token_type: bearer",
    "IOCTL_ATA_PASS_THROUGH_DIRECT = 0x4D02C",
    "TREE_DENSITY_TOKENS = (1, 2)",
    "_BYPASS_ENV = 'X'",
    "CHOICE_BYPASS = 3",
    "compass: north",
    "PWD=/home/x",
    "OLDPWD=/tmp",
    "export PWD=/home/x",
    "the password policy is strict",
    "bypass=1",
    '"passed": 12',
    "tokenizer: cl100k",
    "sort_key: name",
    '"password": ""',
    "if password == other:",
    "let t = Token::new(1);",
    # The two prose shapes the bearer rule matched in the transcript corpus.
    "the API expects bearer authentication",
    "Bearer Authentication is configured per route",
    "bearer ntfy-priority-flat",
])
def test_counts_working_dirs_and_prose_are_not_secrets(line):
    assert sp.redact(line) == (line, 0), line
    assert not sp.holds_a_credential(line), line


def test_a_token_name_with_a_non_numeric_value_is_still_a_secret():
    # The count exemption is for numbers only; the same name with a token-like value is redacted.
    assert sp.redact("max_token: abc123def")[1] == 1


@pytest.mark.parametrize("line", [
    'PGPASSWORD="$(sudo cat /etc/pg/root.pw)" psql',
    "export DB_PASSWORD=$VAULT_DB_PASSWORD",
    "token=${GH_TOKEN:-unset}",
    "GH_TOKEN=<invalid>",
    "while `DB_PASSWORD=<value>` is the secret itself",
])
def test_a_value_that_only_points_at_a_secret_is_not_one(line):
    assert sp.redact(line) == (line, 0), line
    assert not sp.holds_a_credential(line), line


def test_a_literal_password_that_starts_with_a_dollar_is_still_redacted():
    text, n = sp.redact("password=$ecret1x")
    assert "$ecret1x" not in text and n == 1


@pytest.mark.parametrize("line", [
    # A function word after a prose label: "pass" the noun, not a password. Measured: 5 of the 20
    # memory facts recall withheld were exactly this shape.
    "they share one pass: the loop is HaliHaltSystem",
    "give that bucket its OWN pass: a list built by iterating",
    "indistinguishable from a clean pass: it is the",
    "run on the next pass: one that reads the new state",
    # A value a tool already masked, or a one-character placeholder.
    '"authToken": "[scrubbed]"',
    "password: ***",
    "DB_PASSWORD=********",
    '{"password": "***REDACTED***"}',
    '{"auth": {"token": "T"}}',
    # A type annotation names the field's type, not its value.
    "a pydantic `password: str` field",
    "token: Optional[str] = None",
    "smtp_password: SecretStr",
    # A dotted reference whose attribute names the secret it passes along.
    "ConfMail(smtp_password=self.smtp_password)",
    "client(token=args.token)",
    "api_key=settings.OPENAI_API_KEY",
    # A label inside one string literal whose "value quote" is that literal's own closing quote.
    'print("PASS: " if ok else "FAIL: ")',
    "x = 'token: ' + name",
])
def test_values_that_cannot_be_a_secret_are_left_alone(line):
    assert sp.redact(line) == (line, 0), line
    assert not sp.holds_a_credential(line), line


@pytest.mark.parametrize("line, value", [
    # Controls for each exemption above: the nearest REAL secret keeps being caught.
    ("user bob pass: hunter2", "hunter2"),
    ("Pass: the2nd", "the2nd"),
    ('{"token": "Tx9"}', "Tx9"),
    ("DB_PASSWORD=x1*x2*x3", "x1*x2*x3"),
    ("password: string4u", "string4u"),
    ("password=hunter.two", "hunter.two"),
    ("password=self.hunter2", "self.hunter2"),
    ('x = "token: abc123def"', "abc123def"),
    ('{"password": "hunter2xyz"}', "hunter2xyz"),
    ("print('DB_PASSWORD=\"hunter2xyz\"')", "hunter2xyz"),
])
def test_the_nearest_real_secret_to_each_exemption_is_still_redacted(line, value):
    text, n = sp.redact(line)
    assert value not in text and n >= 1, text
    assert sp.holds_a_credential(line), line


@pytest.mark.parametrize("line, value", [
    ("Authorization: Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpwYXNzd29yZA=="),
    ("curl -H 'Authorization: Basic YWRtaW46aHVudGVyMg==' https://x", "YWRtaW46aHVudGVyMg=="),
    ('{"Authorization": "Basic dXNlcjpwYXNz"}', "dXNlcjpwYXNz"),
    ("authorization: basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
])
def test_a_basic_auth_credential_is_redacted_and_detected(line, value):
    # base64 of "user:password" is the password itself, one decode away.
    text, n = sp.redact(line)
    assert value not in text and n == 1, text
    assert "Basic" in text or "basic" in text          # the scheme stays as context
    assert sp.holds_a_credential(line), line


@pytest.mark.parametrize("line", [
    "basic functionality works",
    "Basic setup of the proxy",
    "we use basic auth here",
    "Basic dGVzdHRlc3Q=",             # base64 of "testtest": no user:password colon
    "the basic ABCDEFGHIJKL keys",    # base64-ish, decodes to binary
])
def test_the_word_basic_before_anything_else_is_not_a_credential(line):
    assert sp.redact(line) == (line, 0), line
    assert not sp.holds_a_credential(line), line


# --- detection and redaction agree ----------------------------------------------------------------


def test_a_bearer_value_is_a_credential_for_detection_too():
    line = 'curl -H "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9abc" https://x'
    assert sp.redact(line)[1] == 1
    assert sp.holds_a_credential(line)


def test_every_redaction_pattern_is_also_a_detection_pattern():
    # One shared list, so a pattern added to redaction cannot be missing from detection.
    for line in ('"password": "x1y2z3"', "DB_TOKEN=abc123", "https://u:pw@h/x",
                 "Authorization: Bearer abcdefgh12345", "PWD=/home/x", "max_tokens: 800"):
        assert (sp.redact(line)[1] > 0) == sp.holds_a_credential(line), line


def test_a_value_redacted_by_an_earlier_pass_is_counted_once():
    assert sp.redact("API_TOKEN=" + GHP) == ("API_TOKEN=[REDACTED]", 1)


def test_a_long_run_of_name_characters_is_scanned_in_linear_time():
    start = time.monotonic()
    for text in ("key" * 50000, "x_token" * 20000 + ":", "PASSWORD" * 20000):
        sp.redact(text)
        sp.holds_a_credential(text)
    assert time.monotonic() - start < 5


# --- review findings: leaks and over-matches ---------------------------------------------------

V = "hunter2Xq9"
UUID = "3f1c9a7e-2b44-4d1e-9a51-0c6b8e2f7d11"
B64_RUN = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7"


@pytest.mark.parametrize("line, value", [
    # Any *_PWD name holds a password; only the WHOLE names PWD and OLDPWD are the shell's paths.
    ("DB_PWD=" + V, V),
    ("MYSQL_PWD=" + V, V),
    ("export MYSQL_PWD='" + V + "'", V),
    ("ROOT_PWD=" + V, V),
    ("docker run -e MYSQL_PWD=" + V + " img", V),
    # A dollar sign followed by a capital is a variable only when the WHOLE value is the reference.
    ("DB_PASSWORD=$P@ssw0rd99", "$P@ssw0rd99"),
    ("password: $X!" + V, "$X!" + V),
    ("PASSWORD=$ABC#123def", "$ABC#123def"),
    # Vault's AppRole secret_id is the credential, not an identifier of one.
    ("VAULT_SECRET_ID=" + UUID, UUID),
    ("vault write auth/approle/login role_id=abc secret_id=" + UUID, UUID),
    # A long run of digits is a token, not a count.
    ("GITHUB_TOKEN=" + "1234567890" * 2 + "123456", "1234567890" * 2 + "123456"),
    ("API_TOKEN=982734982374982374", "982734982374982374"),
    # An upper-case environment name is a variable however many words it has.
    ("GOOGLE_OAUTH_CLIENT_SECRET_PROD_EU=" + V, V),
    ("COMPANY_PROD_DB_ADMIN_PASSWORD_OVERRIDE=" + V, V),
    # JSON escaped inside a string (curl -d, a log line), and a quote escaped inside a value.
    ('curl -d "{\\"password\\": \\"' + V + '\\"}"', V),
    ('"{\\"password\\":\\"' + V + '\\"}"', V),
    ('{"password": "ab\\"cd-' + V + '"}', "cd-" + V),
    ('"{\\"password\\":\\"ab\\\\\\"cd-' + V + '\\"}"', "cd-" + V),
    # Keys named by what they do.
    ("ENCRYPTION_KEY=" + V + "abcdef", V),
    ("SIGNING_KEY=" + V, V),
    ("MASTER_KEY=" + V, V),
    ("SSH_KEY=" + V, V),
    ("DEPLOY_KEY=" + V, V),
    ("JWT_KEY=" + V, V),
    ("HMAC_KEY=" + V, V),
    ("jwt_signing_key: " + V, V),
    ("AZURE_STORAGE_ACCOUNT_KEY=" + V, V),
    # A password passed as a separate command-line argument.
    ("mysqldump --password " + V + " db", V),
    ("app --api-key " + V + " run", V),
    ("sshpass -p " + V + " ssh admin@host", V),
    ("sshpass -p" + V + " ssh admin@host", V),
    ("mysql -u root -p" + V + " appdb", V),
    # GitHub's `token` Authorization scheme, and a session cookie.
    ("Authorization: token " + V + "abcdef", V),
    ('curl -H "Authorization: token ' + V + 'abcdef" https://api.github.com', V),
    ("Cookie: session=" + V, V),
    ("Cookie: theme=dark; session=" + V, V),
    ("Set-Cookie: sid=" + V + "; Path=/; HttpOnly", V),
    # A dotted value is an attribute reference only behind a code receiver.
    ("DB_PASSWORD=super.secret", "super.secret"),
    ("export SECRET_KEY=django.secret", "django.secret"),
    ("POSTGRES_PASSWORD: my.secret", "my.secret"),
    ("password: s3cr3t.token", "s3cr3t.token"),
    ("api_key=prod.apikey", "prod.apikey"),
    # The kebab-case slug exemption covers only a qualified `key`, never a real secret word.
    ('"db-admin-password-prod": "' + V + '"', V),
    # A reference followed by anything but a path is not a reference.
    ("DB_PASSWORD=$ABC!" + V, "$ABC!" + V),
])
def test_review_findings_secret_values_are_redacted(line, value):
    text, n = sp.redact(line)
    assert value not in text and n >= 1, text
    assert sp.holds_a_credential(line), line


def test_a_flattened_truncated_key_on_one_line_is_redacted():
    line = "PRIVATE_KEY=-----BEGIN RSA PRIVATE KEY----- " + B64_RUN + " " + B64_RUN
    text, n = sp.redact(line)
    assert B64_RUN[:20] not in text and n >= 1, text
    bare = "-----BEGIN RSA PRIVATE KEY----- " + B64_RUN + " " + B64_RUN[:30]
    text, n = sp.redact("see " + bare + " end")
    assert B64_RUN[:20] not in text and n == 1, text
    assert len(list(sp.real_private_key_blocks(bare))) == 1


def test_an_openai_none_key_is_found_and_redacted():
    key = "sk-" + "None-" + "Ab1_" * 12
    assert sp.find_secret_labels("x " + key) == ["OpenAI-style key"]
    text, n = sp.redact("x " + key + " y")
    assert key not in text and n == 1


@pytest.mark.parametrize("line", [
    "passwd:         files systemd",
    "shadow: files",
    "PASS_MAX_DAYS=99999",
    "PASS_WARN_AGE=7",
    "password_changed_at: 2024-01-02",
    "token_expires_at: 2024-01-02T00:00",
    "TOKEN_LIFETIME=3600s",
    "token_refresh_interval: 5m",
    "token_endpoint: https://login.example.com/oauth2/token",
    "TOKEN_AUDIENCE=api://default",
    "credential_process = /usr/bin/aws-vault",
    "use_token_auth: true",
    "SECRET_KEY_ROTATION: enabled",
    "secret_scanning: enabled",
    "TokenCredential: DefaultAzureCredential",
    "GIT_ASKPASS=/usr/bin/true git fetch",
    "PASSWORD_HASHERS=django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "GITHUB_TOKEN_PATH=/home/u/.tok",
    "MAX_TOKEN_COUNT=4096",
    "PASS_THROUGH=1",
    "max_tokens: 100000",
    "SECRET_KEY_ID=abc123",
    "TOKEN_ID=abc123",
    # A secret-named flag that takes no value, or a value that is not the secret.
    "echo x | docker login --username u --password-stdin registry.example.com",
    "tool --token-file /run/tok",
    "ansible-playbook --ask-pass site.yml",
    "pg_dump --no-password db1",
    # -p is a port, a parent flag or a publish flag everywhere but sshpass and mysql.
    "ssh -p 2222 admin@host",
    "mkdir -p " + V,
    "docker run -p 8080:80 img",
    "psql -h db -p 5432 -U app",
    "mysql -u root -p appdb",
    # The word token in prose is not the Authorization scheme.
    "the token abcdefghijklmnop was rotated",
    # Found by replaying real transcripts: a wait flag takes a duration, a cookie header in a
    # prose code span holds a placeholder and ends at its backtick.
    "launch detached with `--wait-for-token 43200`.",
    "carries the wait behind `--wait-for-token SECONDS`, defaulting to 0",
    "`Cookie: session=<x>` and `Cookie: session=...` are missed; only `--password=x` works",
    "a count of `access_token_expires_in: 3600`.",
    "run --log-dir $R/logs --credentials $R/fixtures/creds.json",
    '"proxmox-install-ssh-key-pmxcfs": "When installing an SSH key on a node, write it whole"',
    "API-Token auf der Maschine, nur den SSH-Key: den legt das Skript an",
    "SSH_ASKPASS=/tmp/ap.sh SSH_ASKPASS_REQUIRE=force ssh host",
    # A reference is still a reference, braces and trailing punctuation included.
    "export DB_PASSWORD=$VAULT_DB_PASSWORD;",
    "TOKEN=${A}${B}",
])
def test_review_findings_non_secrets_are_left_alone(line):
    assert sp.redact(line) == (line, 0), line
    assert not sp.holds_a_credential(line), line


# Each case is (prefix, repeated unit, suffix): the unit is the part whose repeat count drives
# the input size, so the same shape can be built at two sizes and compared for GROWTH rather than
# timed once against a fixed ceiling - a shared CI runner is not a fixed clock, and a flat 0.5s
# wall-clock budget failed on ubuntu-latest/windows-latest at 0.51s for a run that took 0.11s
# locally, with nothing quadratic in the code.
_ADVERSARIAL_CASE_SHAPES = {
    "escaped_json_backslash_run": ('\\"password\\": \\"', "\\\\", ""),
    "long_password_flag_run": ("", "--password ", ""),
    "long_sshpass_run": ("", "sshpass ", ""),
    "long_mysql_dash_p_run": ("", "mysql -p", ""),
    "flattened_pem_run": ("-----BEGIN RSA PRIVATE KEY----- ", B64_RUN + " ", ""),
    # The consistently slowest shape in profiling (cProfile: linear, ~660k calls for 60k pairs):
    # each pair runs its own exemption checks (a placeholder, a cookie attribute, "cannot be a
    # secret"), which is the real cost of getting every pair right, not a regex backtracking on
    # this text - no cheaper equivalent pattern redacts the same spans.
    "many_cookie_pairs": ("Cookie: ", "a=b; ", ""),
    "long_authorization_token_run": ("", "Authorization: token ", ""),
    "long_password_dollar_run": ("password=$", "A", ""),
    "long_password_quote_backslash_run": ('password: "', "\\", ""),
    # A long hyphenated run: the pre-7.23.2 scheme regex started at every \b, so it rescanned the
    # rest of the run from each hyphen - quadratic in the run's length (see CHANGELOG 7.23.2).
    "long_hyphenated_scheme_run": ("", "a-", "://x"),
    "long_api_key_dashes_run": ("", "--api-key-", " x"),
}


def _sized_case(prefix, unit, suffix, target_len):
    """Build `prefix + unit * n + suffix` with `n` chosen so the text is about `target_len` long."""
    count = max(1, target_len // len(unit))
    return prefix + unit * count + suffix


def _scan(text):
    sp.redact(text)
    sp.holds_a_credential(text)


def _timed(text, scan, clock, count=1):
    """The cost of one scan of `text`, averaged over `count` back-to-back scans."""
    start = clock()
    for _ in range(count):
        scan(text)
    return (clock() - start) / count


# The large arm is this many times the small one. A linear scan then costs ~16x and a quadratic
# one ~256x, and the bound sits at their geometric middle (exponent 1.5, i.e. 64x). The factor is
# what buys the margin: a per-char cost that steps up between the two sizes by a bounded factor c
# lands in the ratio ONCE whatever the size factor, so a linear scan reads 16c. At a factor of 4
# the bound was 8 and a linear scan read 4c, failing from c = 2 - and flattened_pem_run read
# c = 1.8 through thread_time at load ~25 (128 ns/char at 400k chars against 231 at 800k), most
# of it the large arm's page faults, which the user-time clock below leaves out. At 16 the bound
# tolerates c up to 4. An interleaved A/B at load ~25-28 (12 runs over the three
# slowest shapes) read factor 4 at up to 86% of its bound and factor 16 at up to 45% of its own.
_GROWTH_FACTOR = 16
_MAX_GROWTH_EXPONENT = 1.5
# The small arm must run long enough that scheduler noise is a small share of it; the size
# doubles until it takes this long. With the margin the growth factor buys, a few ms of jitter
# on a 20 ms arm moves a linear ratio far less than the distance to the bound.
_SMALL_ARM_FLOOR_S = 0.02
_START_LEN = 50_000
_MIN_SMALL_LEN = 1_000
_MAX_SMALL_LEN = 1_600_000
# On ANY runner the large arm must never crawl, quadratic or not.
_BACKSTOP_S = 10.0
# Each arm keeps its fastest pass, so a transient stall must hit every pass of the SAME arm to
# survive into the ratio. Three passes did that for the A/B above with every reading under half
# the bound.
_REPEATS = 3
# A timing can be off by one tick either way, so a small arm N ticks long can read up to
# N/(N-1) of its true ratio. Linux and macOS user time moves in steps under a millisecond and the
# floor above is tens of them, but Windows' CPU times advance in 15.625 ms steps
# (GetProcessTimes and GetThreadTimes; get_clock_info claims 1e-7 s). Five ticks caps that at 1.25x, which keeps
# the worst linear reading of the A/B (29x) under the bound (36x against 64x).
_TICKS_PER_ARM = 5
_TICK_PROBE_BUDGET_S = 0.2
# A test clock that advances 1 us per read needs ~31k reads to show two 15.625 ms ticks, so these
# reads are always taken, whatever the wall says; about 3x that, and still only milliseconds.
_TICK_PROBE_MIN_READS = 100_000


def _clock_tick(clock, budget_s=_TICK_PROBE_BUDGET_S, min_reads=_TICK_PROBE_MIN_READS):
    """The step by which `clock` advances, found by spinning until it has moved twice - the
    first move ends a partial tick, the second spans a whole one. The spin is bounded, never by
    `clock`: it takes `min_reads` reads, then stops at the wall deadline, so a clock that never
    advances returns 0.0 instead of hanging, and a clock that advances only when read is measured
    however slow the runner is."""
    deadline = time.monotonic() + budget_s
    moves = []
    last = clock()
    reads = 0
    while len(moves) < 2 and (reads < min_reads or time.monotonic() < deadline):
        reads += 1
        now = clock()
        if now != last:
            moves.append(now - last)
            last = now
    return moves[1] if len(moves) == 2 else 0.0


def _growth_ratio(prefix, unit, suffix, scan=_scan, clock=_user_cpu_time):
    """Time `scan` on the shape at a calibrated size n and at _GROWTH_FACTOR * n; return
    (t_n, t_large).

    The clock is USER CPU time, not the wall and not thread_time. The wall also counts every
    interval the scan sat preempted, and the longer arm absorbs more of that, so a linear scan
    read 9-12x at load ~26 on 16 cores. thread_time also counts the kernel's time, and the large
    arm faults in fresh pages on every scan where the small one reuses its buffers, so a linear
    scan read 24-27x at load ~20 and over the bound on macOS runners.

    The small arm is _GROWTH_FACTOR back-to-back scans, so both arms span the same window: a
    single short pass can run entirely in a fast moment of the runner, a long one only averages
    it, and keeping each arm's fastest pass then favoured the small arm - a linear scan read
    65.5x on macos-latest. The arms ALTERNATE, each keeping its fastest pass: measured one after
    the other, a load that changes during the test lands on one arm only. The minimum filters a
    transient stall without hiding real quadratic growth - a slow pass recurs on every repeat, a
    stall does not.

    A large pass over the backstop returns at once: no stall turns linear work into that much
    CPU time, and repeating it would only make a regression slower to report."""
    floor = max(_SMALL_ARM_FLOOR_S, _TICKS_PER_ARM * _clock_tick(clock))
    length = _calibrated_length(prefix, unit, suffix, scan, clock, floor)
    small = _sized_case(prefix, unit, suffix, length)
    large = _sized_case(prefix, unit, suffix, _GROWTH_FACTOR * length)
    t_n = t_large = None
    for _ in range(_REPEATS):
        s = _timed(small, scan, clock, count=_GROWTH_FACTOR)
        b = _timed(large, scan, clock)
        t_n = s if t_n is None else min(t_n, s)
        t_large = b if t_large is None else min(t_large, b)
        if b > _BACKSTOP_S:
            break
    return t_n, t_large


def _calibrated_length(prefix, unit, suffix, scan, clock, floor):
    """The size at which one scan of the shape takes from `floor` to about 4x `floor`.

    It shrinks as well as grows. A shape already slow at the start size - a quadratic regression
    most of all - would otherwise keep that size, and the large arm would cost _GROWTH_FACTOR
    squared times a slow pass, so the suite would crawl for minutes instead of failing."""
    length = _START_LEN
    elapsed = _timed(_sized_case(prefix, unit, suffix, length), scan, clock)
    while elapsed > 4 * floor and length > _MIN_SMALL_LEN:
        length //= 2
        elapsed = _timed(_sized_case(prefix, unit, suffix, length), scan, clock)
    while elapsed < floor and length < _MAX_SMALL_LEN:
        length *= 2
        elapsed = _timed(_sized_case(prefix, unit, suffix, length), scan, clock)
    return length


_MAX_LINEAR_RATIO = _GROWTH_FACTOR ** _MAX_GROWTH_EXPONENT


@pytest.mark.parametrize("shape", sorted(_ADVERSARIAL_CASE_SHAPES))
def test_adversarial_inputs_stay_linear(shape):
    prefix, unit, suffix = _ADVERSARIAL_CASE_SHAPES[shape]
    t_n, t_large = _growth_ratio(prefix, unit, suffix)
    assert t_large < _BACKSTOP_S, (shape, t_large)
    ratio = t_large / t_n
    assert ratio < _MAX_LINEAR_RATIO, (shape, t_n, t_large, ratio)


_PLANTED_BASE_S = 0.1


class _VirtualClock:
    """A clock only the planted scans move, so the instrument is tested on exact costs.

    The planted scans used to SLEEP, and a macOS runner overshoots every sleep by a roughly
    constant ~0.12 s: added to both arms it compressed a planted quadratic's ratio to under the
    bound, and failed CI on a tree that had just passed. This test is about the
    calibration and the ratio bound, not the OS scheduler, so it needs no real time at all."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def spend(self, seconds):
        self.now += max(seconds, 0.0)


def test_growth_ratio_flags_a_planted_quadratic_and_passes_a_planted_linear():
    """The instrument must be able to fail: a scan whose cost grows with the square of the input
    has to land above the bound, and a linear one below it, through the same calibration."""
    clock = _VirtualClock()

    def quadratic(text):
        clock.spend(_PLANTED_BASE_S * (len(text) / _START_LEN) ** 2)

    def linear(text):
        clock.spend(_PLANTED_BASE_S * (len(text) / _START_LEN))

    q_n, q_large = _growth_ratio("", "a", "", scan=quadratic, clock=clock)
    l_n, l_large = _growth_ratio("", "a", "", scan=linear, clock=clock)
    q_ratio, l_ratio = q_large / q_n, l_large / l_n
    assert q_ratio == pytest.approx(_GROWTH_FACTOR ** 2) and q_ratio > _MAX_LINEAR_RATIO, q_ratio
    assert l_ratio == pytest.approx(_GROWTH_FACTOR) and l_ratio < _MAX_LINEAR_RATIO, l_ratio


def test_the_default_clock_does_not_count_time_the_thread_is_not_running():
    """Wall-clock time counts every interval the scan sat preempted by other processes, so on a
    loaded host (load ~26 on 16 cores) the longer arm absorbed more of it and a linear scan read
    9-12x. The default clock must be one a stall does not advance; a sleep stands in for one."""
    clock = inspect.signature(_growth_ratio).parameters["clock"].default
    start = clock()
    time.sleep(0.2)
    assert clock() - start < 0.05, clock


def test_the_default_clock_does_not_count_the_kernel_time_of_page_faults():
    """thread_time counts the kernel's time as well, and only the large arm pays much of it: a
    text that size makes the scan allocate buffers fresh from the OS and fault in every page,
    while the small arm's buffers are reused. At load ~20 on 16 cores, flattened_pem_run's large
    arm spent a third of its thread_time in the kernel and the small arm none, so a linear scan
    read 24-27x through thread_time and 15-18x through user time; on macos-15-intel the large
    arm's kernel time rose sevenfold for seconds at a time. What the bound guards - a regex or a
    loop growing faster than the text - runs in user mode. Faulting in fresh pages stands in for
    the kernel time here: a new anonymous mapping each round, because an allocator may hand a
    freed buffer straight back (glibc does for 32 MB) and then nothing faults."""
    clock = inspect.signature(_growth_ratio).parameters["clock"].default
    size = 64 * 1024 * 1024
    touch = b"\x01" * len(range(0, size, mmap.PAGESIZE))
    user_start, thread_start = clock(), time.thread_time()
    for _ in range(64):
        with mmap.mmap(-1, size) as fresh:
            fresh[:: mmap.PAGESIZE] = touch
        if time.thread_time() - thread_start > 0.25:
            break
    spent = time.thread_time() - thread_start
    assert clock() - user_start < 0.5 * spent, (clock() - user_start, spent)


class _VaryingSpeedClock(_VirtualClock):
    """A virtual clock on a runner whose speed wanders: work done inside the window
    [fast_from, fast_from + fast_for) runs `speedup` times faster than anywhere else."""

    def __init__(self, fast_from, fast_for, speedup):
        super().__init__()
        self.fast_from = fast_from
        self.fast_until = fast_from + fast_for
        self.speedup = speedup

    def work(self, nominal_s):
        while nominal_s > 0:
            if self.fast_from <= self.now < self.fast_until:
                done = min(nominal_s, (self.fast_until - self.now) * self.speedup)
                self.now += done / self.speedup
            else:
                done = nominal_s if self.now >= self.fast_until else min(nominal_s, self.fast_from - self.now)
                self.now += done
            nominal_s -= done


def test_a_fast_moment_inside_one_short_pass_does_not_inflate_a_linear_ratio():
    """A 20 ms pass samples the runner's speed at one moment; a pass 16x longer averages it. On
    macos-26, single small passes of flattened_pem_run ran at 160-520 ns/char, and CI read a
    linear scan at 65.5x (t_n 10.1 ms, half the 20 ms floor) because the small arm kept a pass
    that ran entirely in a fast moment while every large pass averaged it away. Here one 15 ms
    stretch runs 3x fast, right where the first small pass starts. The small arm has to span as
    long a window as the large one, so the stretch is a share of either arm's time, never all of
    the small arm's."""
    calibration_s = 0.025
    clock = _VaryingSpeedClock(fast_from=calibration_s, fast_for=0.015, speedup=3.0)

    def linear(text):
        clock.work(calibration_s * len(text) / _START_LEN)

    t_n, t_large = _growth_ratio("", "a", "", scan=linear, clock=clock)
    assert t_large / t_n < 1.25 * _GROWTH_FACTOR, (t_n, t_large, t_large / t_n)


def test_a_linear_scan_measured_while_load_rises_still_reads_linear():
    """Measuring every small pass before every large one confounds the arm with the moment it
    ran: a load that climbs during the test inflates only the later, larger arm. Here the load
    doubles with every 0.8 s of work the test gets through, once per repeat of the two arms;
    interleaved arms read a true 16x as 23x, under the bound, while sequential ones read it as
    91x. The load follows the work done, not the clock, because a cost that raises the load it
    is charged at runs away."""
    clock = _VirtualClock()
    work_done = [0.0]

    def linear_under_rising_load(text):
        nominal = _PLANTED_BASE_S * (len(text) / _START_LEN)
        clock.spend(nominal * 2.0 ** (work_done[0] / 0.8))
        work_done[0] += nominal

    t_n, t_large = _growth_ratio("", "a", "", scan=linear_under_rising_load, clock=clock)
    assert t_large / t_n < _MAX_LINEAR_RATIO, (t_n, t_large)


_WINDOWS_TICK_S = 0.015625


class _TickingClock:
    """A virtual clock read through a coarse tick, as Windows' CPU clocks are: GetProcessTimes
    and GetThreadTimes advance in 15.625 ms steps while get_clock_info claims 1e-7 s. Each read also moves time
    by a microsecond, so a spin over it sees the tick the way it would on the real clock."""

    def __init__(self, offset=0.0, tick=_WINDOWS_TICK_S):
        self.now = offset
        self.tick = tick

    def __call__(self):
        self.now += 1e-6
        return math.floor(self.now / self.tick) * self.tick

    def spend(self, seconds):
        self.now += seconds


def test_the_tick_of_a_coarse_clock_is_measured():
    assert _clock_tick(_TickingClock()) == pytest.approx(_WINDOWS_TICK_S)


def test_the_tick_of_a_virtual_clock_does_not_depend_on_how_fast_the_runner_is():
    """A clock that advances only when it is read needs ~31k reads to show two 15.625 ms ticks.
    Bounded by the wall alone, a slow runner ran out of budget first, measured no tick, dropped
    the five-tick floor, and failed the ratio bound below on macOS CI (1.29 against 1.25). A
    zero wall budget stands in for the slowest runner."""
    # Offset 0 is the longest spin: a whole tick before the first move, another before the second.
    assert _clock_tick(_TickingClock(offset=0.0), budget_s=0.0) == pytest.approx(_WINDOWS_TICK_S)


def test_a_clock_that_never_advances_measures_no_tick_and_returns():
    """The spin is bounded by the wall, not by the clock it measures, so a clock that only moves
    when a scan spends time cannot hang the suite."""
    assert _clock_tick(_VirtualClock()) == 0.0


@pytest.mark.parametrize("step", [1.0, 1.5])
def test_a_coarse_clock_does_not_inflate_a_linear_ratio(step):
    """Through a 15.625 ms tick a 50 ms small arm, 3 ticks long, lost up to a tick to rounding,
    which inflated a linear ratio by 28%. `step` is the per-char cost jump measured when a string
    outgrows a cache (1.4-1.5x): real, linear, and already costing part of the margin. The small
    arm must be long in TICKS, not only in seconds, so the inflation stays within N/(N-1)."""
    worst = 0.0
    for base_ms in range(5, 60, 5):
        for offset_ms in range(0, 16, 3):
            clock = _TickingClock(offset=offset_ms / 1000.0)
            cost_by_len = {}

            def linear_with_cache_step(text, clock=clock, base=base_ms / 1000.0):
                cost = base * len(text) / _START_LEN * (step if len(text) > 300_000 else 1.0)
                cost_by_len[len(text)] = cost
                clock.spend(cost)

            t_n, t_large = _growth_ratio("", "a", "", scan=linear_with_cache_step, clock=clock)
            small, large = sorted(cost_by_len)[-2:]
            true_ratio = cost_by_len[large] / cost_by_len[small]
            worst = max(worst, (t_large / t_n) / true_ratio)
    assert worst <= _TICKS_PER_ARM / (_TICKS_PER_ARM - 1), worst


def test_a_linear_scan_across_a_loaded_cache_step_still_reads_linear():
    """A per-char cost that steps up between the two sizes is still linear work. flattened_pem_run
    read 128 ns/char at 400k chars and 231 ns/char at 800k through thread_time at load ~25 on 16
    cores, a 1.8x step, most of it page faults the user-time clock does not count. A step that
    is sustained is filtered by neither the clock nor the fastest pass, whatever causes it, so a
    step of 2x landing between the arms must read as linear."""
    clock = _VirtualClock()

    def linear_with_loaded_cache_step(text):
        step = 2.0 if len(text) > 2 * _START_LEN else 1.0
        clock.spend(_PLANTED_BASE_S * (len(text) / _START_LEN) * step)

    t_n, t_large = _growth_ratio("", "a", "", scan=linear_with_loaded_cache_step, clock=clock)
    assert t_large / t_n == pytest.approx(2.0 * _GROWTH_FACTOR), (t_n, t_large)
    assert t_large / t_n < _MAX_LINEAR_RATIO, (t_n, t_large)


def test_a_quadratic_already_slow_at_the_start_size_fails_in_bounded_time():
    """A regression that makes the start size cost seconds must still be REPORTED, not timed
    for an hour: the calibration shrinks the small arm, and the first large pass over the
    backstop ends the measurement."""
    clock = _VirtualClock()

    def slow_quadratic(text):
        clock.spend(5.0 * (len(text) / _START_LEN) ** 2)

    t_n, t_large = _growth_ratio("", "a", "", scan=slow_quadratic, clock=clock)
    assert t_large / t_n > _MAX_LINEAR_RATIO, (t_n, t_large)
    assert clock.now < 4 * _BACKSTOP_S, clock.now


def test_the_calibration_grows_the_small_arm_until_it_clears_the_floor():
    """A scan too fast to time at the start size is measured at a doubled size, not left at a
    duration where scheduler noise would dominate the ratio."""
    clock = _VirtualClock()
    sizes = []

    def cheap(text):
        sizes.append(len(text))
        clock.spend(0.004 * (len(text) / _START_LEN))

    t_n, t_large = _growth_ratio("", "a", "", scan=cheap, clock=clock)
    small_len = sorted(set(sizes))[-2]
    assert t_n >= _SMALL_ARM_FLOOR_S, t_n
    assert small_len > _START_LEN, sizes
    assert t_large / t_n == pytest.approx(_GROWTH_FACTOR)


# --- redact_credentials: tool output, where most `name: value` text is code or a log -----------

@pytest.mark.parametrize("text, value", [
    ('{"snapshotPassword": "Sommer24", "x": 1}', "Sommer24"),
    ("{'snapshotPassword': 'hunter', 'x': 1}", "hunter"),
    ("A=1\nDB_PASSWORD=geheimnis\nB=2", "geheimnis"),
    ("export DB_PASSWORD=12345678", "12345678"),
    ("db:\n  password: Butterblume\n  port: 1", "Butterblume"),
    ("12:smtp_password = #start9symbol", "#start9symbol"),
    ("mytool --password hunter2 --verbose", "hunter2"),
    ("token: 9f8a7c6b5d4e3f2a1b0c", "9f8a7c6b5d4e3f2a1b0c"),
    ("https://bot:%23abcd99@example.com/x", "%23abcd99"),
    ("Authorization: Bearer abcdef0123456789abcdef", "abcdef0123456789abcdef"),
])
def test_a_credential_in_tool_output_is_redacted(text, value):
    out, count = sp.redact_credentials(text)
    assert value not in out and sp.REDACTED in out and count == 1


@pytest.mark.parametrize("text", [
    "src/app/watch_pass.py:12:    x = 1",
    "src/app/secret_filter.py:    return self._mask(value)",
    "token = parse(line)",
    "site_pass_s: 30.5 between station passes.",
    "one repair per pass: speaker2 was pressed",
    "client = Client(password=self.password, retries=3)",
    "    password = load_password",
    'password = f"{prefix}"',
    "password: <your-password>",
    'password_file: "/run/secrets/db"',
    "https://user:password@example.com/x",
    "https://bot:%s@example.com/x",
    "max_tokens: 800",
    "src/app/watch_pass.py:9f8a7c6b5d4e",
    "the password: Butterblume is only an example here",
    '{"token": "identifier", "pass": "second"}',
    'DB_PASSWORD="/run/secrets/db"',
    'password = "{password}"',
    "pass --password on the command line",
])
def test_ordinary_tool_output_is_left_alone(text):
    assert sp.redact_credentials(text) == (text, 0)


def test_an_elided_example_key_stays_readable_in_tool_output():
    text = "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----"
    assert sp.redact_credentials(text) == (text, 0)
    assert sp.redact(text)[1] == 1


@pytest.mark.parametrize("text, value", [
    ("credentials.yml:password=Sommer24", "Sommer24"),
    ("conf/credentials.yml:12:password: Butterblume", "Butterblume"),
    (".env:DB_PASSWORD=geheimnis", "geheimnis"),
    ('secrets.json:3:  "password": "hunter"', "hunter"),
    ("https://bot:$ab12cdEF@example.com/x", "$ab12cdEF"),
    ("https://bot:[ab12cdEF@example.com/x", "[ab12cdEF"),
    ("https://bot:%ddab12cdEF@example.com/x", "%ddab12cdEF"),
    ('password = "%strongPw9"', "%strongPw9"),
    ('password = "*start9"', "*start9"),
    ('password = "<open9pw"', "<open9pw"),
    ("client_secret: /k3JdP0/x9QmZr7TbW2vLs8Yc4Ne1Ua=", "/k3JdP0/x9QmZr7TbW2vLs8Yc4Ne1Ua="),
    ("token: /k3JdP0/x9QmZr7TbW2vLs8Yc4Ne1Ua=", "/k3JdP0/x9QmZr7TbW2vLs8Yc4Ne1Ua="),
])
def test_a_credential_behind_a_file_name_or_shaped_like_a_placeholder_is_redacted(text, value):
    out, count = sp.redact_credentials(text)
    assert value not in out and count == 1


@pytest.mark.parametrize("text", [
    "https://bot:$TOKEN@example.com/x", "https://bot:${TOKEN}@example.com/x",
    "https://bot:{token}@example.com/x", "https://bot:***@example.com/x",
    'password = "%(pw)s"', 'password = "<your password>"',
])
def test_a_whole_placeholder_stays_readable(text):
    assert sp.redact_credentials(text) == (text, 0)


@pytest.mark.parametrize("text, value", [
    ('{"credentials":{"password":"Sommer24","port":1}}', "Sommer24"),
    ('{"secrets":[{"password":"hunter"}]}', "hunter"),
    ("credentials: {password: Sommer24x9, port: 1}", "Sommer24x9"),
    ("https://example.com/x?token=short&client_secret=abcdef12345", "abcdef12345"),
    ("PGPASSWORD=hunter22 psql -h db", "hunter22"),
    ("docker run -e DB_PASSWORD=Sommer24 image", "Sommer24"),
    ("host=db user=app password=geheimnis dbname=x", "geheimnis"),
])
def test_a_nested_or_inline_assignment_is_redacted(text, value):
    out, _count = sp.redact_credentials(text)
    assert value not in out and sp.REDACTED in out


@pytest.mark.parametrize("text", ["connect(password=geheimwort)", "f(a, password=geheimwort, b=1)"])
def test_a_keyword_argument_naming_a_variable_is_left_alone(text):
    assert sp.redact_credentials(text) == (text, 0)


@pytest.mark.parametrize("unit", ["secret=a;", "password: abcdefgh ", "x" * 50, '{"secret":{"a":1},',
                                  "secret=", "a.b-", "password=(x ", "https://a:"])
def test_a_long_single_line_costs_linear_time(unit):
    def cost(size):
        text = unit * (size // len(unit))
        started = _user_cpu_time() if sys.platform == "win32" else time.thread_time()
        sp.redact_credentials(text)
        return (_user_cpu_time() if sys.platform == "win32" else time.thread_time()) - started
    cost(1000)
    small = min(cost(40_000) for _ in range(3))
    assert min(cost(160_000) for _ in range(3)) < 9 * small + 0.05


@pytest.mark.parametrize("text, value", [
    ("DB_PASSWORD=Xk9(plantedValue", "Xk9(plantedValue"),
    ("x -e DB_PASSWORD=geheim, y", "geheim"),
    ('Environment="DB_PASSWORD=geheimnis"', "geheimnis"),
    ("DB_PASSWORD=geheimnis # the comment", "geheimnis"),
    ("password: [ab12cdEF", "[ab12cdEF"),
    ("password: Butter(blume", "Butter(blume"),
    ("db_secret = `backtick", "`backtick"),
])
def test_a_password_holding_code_characters_is_redacted(text, value):
    out, count = sp.redact_credentials(text)
    assert value not in out and count == 1


@pytest.mark.parametrize("text", [
    "    password = getpass()", "    password = load(path)", 'password = cfg["db"]',
    "password = Secret::new()", "    password = (", "DB_PASSWORD=$OTHER", "DB_PASSWORD=***"])
def test_an_expression_assigned_to_a_password_is_left_alone(text):
    assert sp.redact_credentials(text) == (text, 0)


@pytest.mark.parametrize("text, value", [
    ('{"max_tokens":800,"x":[' + "1," * 3000 + '0],"password":"Sommer24"}', "Sommer24"),
    ("Server=db;User Id=sa;Password=Sommer24;", "Sommer24"),
    ("password=geheimnis, user=app", "geheimnis"),
    ("client_secret=" + "aB3" * 900 + "Zz9", "Zz9"),
])
def test_a_credential_after_long_or_delimited_text_is_redacted(text, value):
    out, _count = sp.redact_credentials(text)
    assert value not in out and sp.REDACTED in out
