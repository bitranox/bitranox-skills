# Testing a password-prompt path with a throwaway sshd

Code that must handle an ssh PASSWORD prompt (an `SSH_ASKPASS` route, a `BatchMode` guard, a
"refuse to prompt" check) cannot be tested against a host that accepts only keys: the prompt never
appears, so the askpass program never runs and the test passes for the wrong reason. When no
password-enabled host is at hand, start a throwaway sshd as your own user on a loopback port. It
needs no root and touches no system config.

```bash
d=$(mktemp -d)
ssh-keygen -q -t ed25519 -N '' -f "$d/hostkey"
cat > "$d/sshd_config" <<EOF
Port 22999
ListenAddress 127.0.0.1
HostKey $d/hostkey
PidFile $d/sshd.pid
PasswordAuthentication yes
KbdInteractiveAuthentication no
UsePAM no
PubkeyAuthentication no
StrictModes no
EOF
/usr/sbin/sshd -f "$d/sshd_config" -E "$d/sshd.log"   # the full path: sshd refuses a relative one
```

Point the client under test at `-p 22999 <user>@127.0.0.1` with its own `UserKnownHostsFile`
in `$d`. ssh shows the prompt and calls the askpass program once, with the prompt
`<user>@127.0.0.1's password:` and no tty. An unprivileged sshd cannot check a real password
(no PAM, no shadow access), so the login itself fails (`Failed password` in `$d/sshd.log`,
client exit 255): the test proves the PROMPT path, not a login. Measured with OpenSSH on a Linux
host where the system sshd accepts keys only.

Stop it by its pid file, never by name, so no other sshd is touched:

```bash
kill "$(cat "$d/sshd.pid")"
```
