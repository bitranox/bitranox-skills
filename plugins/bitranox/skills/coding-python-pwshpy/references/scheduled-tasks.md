# Scheduled tasks: principal, triggers, settings, one-shot SYSTEM jobs

Reference of the `using-pwsh` skill. Read it before registering a task.

Scheduled-task inputs (`from pwshpy import ...`): `TaskPrincipal(user_id=...,
logon_type=TaskLogonType.S4U, run_level=TaskRunLevel.HIGHEST)` with `user_id` a SID or a
`WellKnownSid` member on Windows and a decimal uid on Linux (an account name is refused);
`TaskPrincipal.system()` is SYSTEM, elevated. `triggers` is a sequence of `TaskTrigger`:
`OnceTrigger(at=dt)`, `DailyTrigger(at=dt, every_days=1)`, `BootTrigger(delay=timedelta(...))`,
`LogonTrigger(user_id=SID)`; every `dt` must carry a UTC offset. Logon triggers, `every_days > 1`
and a logon type are Windows-only (`PlatformUnsupportedError` on Linux). The first argument is the
whole task path (`-TaskPath \Maint\ -TaskName Repair` is `"\\Maint\\Repair"`; on Windows the folder
must exist, pwshpy does not create it), `-Execute` is `program=` and `-Argument` is `arguments=` as
one string, `arguments="/quiet /log"` (CLI `--program`, `--arguments`). No trigger means the task
runs only on demand (`ps.start_scheduled_task`). `settings=TaskSettings(...)` takes six fields, each
a `New-ScheduledTaskSettingsSet` switch in positive form (a `-Dont...`/`-Disallow...` switch sets
its field to False): `allow_start_if_on_batteries`, `stop_if_going_on_batteries`,
`execution_time_limit` (a whole-second `timedelta`, 0 = no limit), `multiple_instances`
(`TaskMultipleInstances.PARALLEL`/`QUEUE`/`IGNORE_NEW`/`STOP_EXISTING`, on the CLI
`Parallel`/`Queue`/`IgnoreNew`/`StopExisting`), `allow_hard_terminate`, `allow_demand_start`. An
unset field keeps the OS default; Linux refuses a value systemd has no analog for, and only these
(`PlatformUnsupportedError`: `stop_if_going_on_batteries=True`, and any `multiple_instances` but
`IGNORE_NEW` without a daily trigger). The CLI has a flag pair per bool field
(`--allow-start-if-on-batteries`/`--disallow-start-if-on-batteries`,
`--stop-if-going-on-batteries`/`--dont-stop-if-going-on-batteries`,
`--allow-hard-terminate`/`--disallow-hard-terminate`,
`--allow-demand-start`/`--disallow-demand-start`), `--execution-time-limit` (seconds or `HH:MM:SS`,
hours may exceed 23) and `--multiple-instances`; `pwshpy register_scheduled_task --help` lists them.

## One-shot privileged work as a SYSTEM task

Register it with `principal=TaskPrincipal.system()`
and NO trigger, then run it with `ps.start_scheduled_task`: a `OnceTrigger` (or `schtasks /SC ONCE`)
stays armed when the launcher dies before its cleanup (an exception, Ctrl-C, a dropped ssh session)
and fires unattended later. Deleting the definition (`unregister_scheduled_task`, COM `DeleteTask`)
or disabling it does NOT stop an instance that is already running, nor its child processes;
`stop_scheduled_task` (COM `Stop`) ends the instance with its whole process tree (observed on a
Windows 25H2 guest within about 5 s, a powershell -> uv -> python chain included). So on success
unregister the definition once the job has started (the run carries on): poll
`ps.get_scheduled_task(folder, task_name=name).first()` until its `last_run_time` is set or its
`state is TaskState.RUNNING`, then unregister. On every failure or interrupt path
(`try`/`except BaseException`, since Ctrl-C raises `KeyboardInterrupt`; never `finally`, which also
runs on success and would stop the job) stop it and unregister it, each in its own
`try`/`except NativeCallError` (the definition may not exist yet), then re-raise. Set
`execution_time_limit`, `multiple_instances=TaskMultipleInstances.IGNORE_NEW` and both battery
fields (`allow_start_if_on_batteries=True`, `stop_if_going_on_batteries=False`) explicitly rather
than inheriting the OS defaults. Under SYSTEM, `USERNAME` and `USERDOMAIN` name the computer account
(`DOMAIN\HOST$`), not SYSTEM, so log the run's identity from the token with
`ps.get_current_identity()`.
