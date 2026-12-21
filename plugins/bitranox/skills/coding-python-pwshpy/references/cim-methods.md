# Read-only CIM methods (`invoke_cim_method`, Windows)

Reference of the `using-pwsh` skill. Read it before calling `ps.invoke_cim_method`.

Some WMI values exist only as method results (BitLocker conversion and lock status, key protectors,
TPM readiness). `ps.invoke_cim_method(class_name, method_name, *, where=None, namespace="root/cimv2",
arguments=None)` calls the method on each instance `where` selects (a static method such as
`StdRegProv.GetStringValue` runs once, on the class) and streams one `CimMethodResult` per instance:
`class_name`, `method_name`, `instance_path` (the WMI relative path), `return_value` and
`out_parameters` (unsigned integers reported unsigned).

- Read-only by construction: only methods on `pwshpy.domain.cim_methods.READ_ONLY_CIM_METHODS` run -
  `Win32_EncryptableVolume` (`root/cimv2/Security/MicrosoftVolumeEncryption`): `GetConversionStatus`,
  `GetLockStatus`, `GetKeyProtectors`, `GetKeyProtectorType`, `GetProtectionStatus`,
  `GetEncryptionMethod`, `GetVersion`; `Win32_Tpm` (`root/cimv2/Security/MicrosoftTpm`): `IsReady`,
  `IsOwned`, `IsActivated`, `IsEnabled`, `IsEndorsementKeyPairPresent`, `GetDictionaryAttackParameters`,
  `GetCapLockoutInfo`; `Win32_Process`: `GetOwner`, `GetOwnerSid`; `StdRegProv` (`root/default`):
  `GetStringValue`, `GetDWORDValue`, `EnumKey`, `EnumValues`. Anything else raises
  `CimMethodNotAllowedError` at the call, with no bypass; readers of secrets (the recovery password,
  `GetOwnerAuth`) are deliberately absent. Names match in any case.
- A non-zero `return_value` is DATA, not an exception: it is the method's answer for that instance
  (e.g. `0x80310008` FVE_E_NOT_ACTIVATED from `GetKeyProtectorType` on an unencrypted volume), so one
  locked volume does not hide the others. Check `r.return_value == 0` before reading `out_parameters`.
- `arguments` values are `str`, `int` or `bool`, typed from the method's schema (a decimal `str` fits an
  integer, `"true"`/`"false"` a boolean). No error message repeats an argument value.
- BitLocker needs an elevated process (`NativeAccessDeniedError` otherwise).

```python
from pwshpy import ps

BL = "root/cimv2/Security/MicrosoftVolumeEncryption"
for r in ps.invoke_cim_method("Win32_EncryptableVolume", "GetConversionStatus", namespace=BL):
    if r.return_value == 0:
        print(r.instance_path, r.out_parameters["ConversionStatus"], r.out_parameters["EncryptionPercentage"])
# A protector ID belongs to one volume: select that volume (WQL doubles each backslash).
for vol in ps.get_cim_instance("Win32_EncryptableVolume", namespace=BL):
    one = "DeviceID = '{}'".format(vol.properties["DeviceID"].replace("\\", "\\\\"))
    found = ps.invoke_cim_method("Win32_EncryptableVolume", "GetKeyProtectors", namespace=BL, where=one).first()
    if found is None or found.return_value != 0:
        continue
    for pid in found.out_parameters.get("VolumeKeyProtectorID") or []:
        kind = ps.invoke_cim_method(
            "Win32_EncryptableVolume",
            "GetKeyProtectorType",
            namespace=BL,
            where=one,
            arguments={"VolumeKeyProtectorID": pid},
        ).first()
        print(vol.properties["DriveLetter"], kind.out_parameters.get("KeyProtectorType") if kind else None)
ready = ps.invoke_cim_method("Win32_Tpm", "IsReady", namespace="root/cimv2/Security/MicrosoftTpm").first()
```
