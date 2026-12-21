# Every public name

Reference of the `using-pwsh` skill. Read it to look up whether pwshpy has a type or a command.

## Library

From `pwshpy`: the facade `ps` (an instance of `Ps`; `build_ps()` builds a fresh one),
`get_config()` (the layered configuration the CLI reads) and `print_info()` (the package metadata
`pwshpy info` prints). Object model: `Pipeline` (the lazy stream the listing calls return) and
`PSRecord` (the frozen base of every record). Inputs: `TaskPrincipal`, `TaskSettings`,
`TaskTrigger`, `OnceTrigger`, `DailyTrigger`, `BootTrigger`, `LogonTrigger`, `PackOptions`,
`RunnerFormat`, `LineEnding` (the `newline` of `write_text` / `write_text_stream`). Enums to
compare against: `ProcessStatus`, `ConnectionState`, `TransportProtocol`, `AddressFamily`,
`ServiceState`, `ServiceStartType`, `TaskMultipleInstances`, `ServiceKind`,
`EventLevel`, `TaskState`, `TaskRunLevel`, `TaskLogonType`, `RegistryHive`, `RegistryValueType`,
`AceType` (allow or deny), `AclEntryKind` (whose ACL entry: owner, user, group, mask, ...),
`FileItemType` (the input of `new_item`), `WellKnownSid` (SID strings), `IntegrityLevel`,
`ImageArchitecture`, `KnownFolder` (also the input of `get_known_folder`). Errors: see `errors.md`.
Records (`ProcessInfo`, `ServiceInfo`, `WindowsImage`, `WindowsUpdate`, `CurrentIdentity`,
`ScheduledTaskInfo`, `ShortcutInfo`, `CimInstance`, `CimMethodResult`, `PSObjectRecord`,
`PSInvocationResult`, ...) are what the calls return; read their fields.

## CLI commands

CLI commands (`pwshpy <command> --help` for flags; most use underscores, `is-elevated`, `config-deploy`
and `config-generate-examples` hyphens; a command has the name of its `ps` method, except `env` =
`ps.environment()`, `get_content` = `ps.get_content_lines()`, `pack` / `unpack` = `ps.pack_script()` /
`ps.unpack_script()`, `is-elevated` = `ps.is_elevated()`; library only: `ps.get_credential()`,
`ps.write_records()`, `ps.write_text_stream()`, `ps.require_elevation()`), by area:

- processes and system: `get_process`, `stop_process`, `wait_process`, `get_uptime`, `env`,
  `get_computer_info`, `get_current_identity`, `get_hotfix`, `get_windows_image`, `get_windows_update`,
  `restart_computer --yes`, `stop_computer --yes` (Windows; nothing happens without `--yes`)
- network: `get_net_tcp_connection`, `get_net_udp_endpoint`, `get_net_adapter`, `get_net_ip_address`,
  `resolve_dns_name`, `test_connection`, `invoke_web_request`, `invoke_rest_method`, `download_file`
- storage and files: `get_volume`, `get_child_item`, `get_item`, `get_content`, `test_path`, `new_item`,
  `copy_item`, `move_item`, `remove_item`, `write_text`
- services: `get_service`, `start_service`, `stop_service`, `restart_service`, `set_service`
- event log: `get_win_event`, `clear_event_log`
- scheduled tasks: `get_scheduled_task`, `register_scheduled_task`, `unregister_scheduled_task`,
  `enable_scheduled_task`, `disable_scheduled_task`, `start_scheduled_task`, `stop_scheduled_task`
- accounts: `get_local_user`, `get_local_group`, `new_local_user`, `remove_local_user`,
  `enable_local_user`, `disable_local_user`, `new_local_group`, `remove_local_group`,
  `add_local_group_member`, `remove_local_group_member`
- ACLs (Windows and Linux; on macOS each raises `PlatformUnsupportedError` at the call): `get_acl`,
  `add_acl_ace`, `remove_acl_ace`, `set_owner`
- known folders and shortcuts: `get_known_folder` (any OS), `get_shortcut`, `new_shortcut` (Windows)
- registry and CIM (Windows): `get_item_property`, `registry_keys`, `set_item_property`,
  `remove_item_property`, `new_registry_key`, `remove_registry_key`, `get_cim_instance`,
  `invoke_cim_method` (read-only methods only)
- credentials and elevation: `save_credential`, `load_credential`, `delete_credential`, `is-elevated`,
  the global `--elevate`
- running things: `exec`, `pack`, `unpack`; .NET (`[full]`): `run`, `cmdlet`, `get_command`,
  `get_ad_user`, `get_ad_group`, `get_ad_computer`, `get_mailbox`, `get_az_vm`, `get_az_resource_group`
- configuration and diagnostics: `info`, `config`, `config-deploy`, `config-generate-examples`,
  `logdemo` (a logging demo)
