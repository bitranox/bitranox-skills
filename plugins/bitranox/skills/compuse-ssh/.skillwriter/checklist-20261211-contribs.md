# Checklist: compuse-ssh - contribution batch 2026-12-11

- [x] Change: Bullet and new references/throwaway-sshd-password-prompt.md for testing a
      password-prompt path; paragraph on PS 5.1 ErrorActionPreference Stop over ssh and the pwsh 7
      behaviour.
- [x] Entries: E055, E123
- [x] Decisions: none - additions only; show listed no rule they touch
- [x] Verified:
  - Throwaway unprivileged sshd on 127.0.0.1:22999: started locally, ssh called askpass with no tty,
    login failed as described, stopped by pid file.
  - pwsh 7.6.3: native stderr under 'Stop' did not stop the script;
    $PSNativeCommandUseErrorActionPreference raised on a non-zero exit (the entry credited that
    variable with the stderr behaviour; corrected).
  - PS 5.1 NativeCommandError on stderr over ssh: inherited, not re-run.
- [x] GREEN probe (haiku, text-only): Applied: throwaway sshd, kill by pid file, 'Continue' plus
      $LASTEXITCODE. Quote: "Stop it by its pid file, never by name".
- [x] RED: not run; the batch brief requires one GREEN text-only probe per skill.
- [x] `skill_decisions.py check compuse-ssh`: 0 findings.
- [x] ASCII only, added lines at most 100 columns (generated docs lines excepted).
