# ADR-0001: Plugin installation security model

- **Status:** Accepted
- **Date:** 2026-07-25
- **Deciders:** Senior Developer (吴八哥), @koko0200

## Context

The framework allows runtime plugin installation via `pip install` of a
`gleanchwah-plugin-*` package, followed by discovery and activation. The
original implementation:

- accepted **any** pip package name (→ arbitrary code execution),
- copied the package into the user plugin dir **with no safety scan**,
- ran plugin hooks with **no isolation** (`shell=True` blacklist was the
  only guard, trivially bypassable),
- persisted **no signature**, so supply-chain tampering was undetectable.

This made "install a plugin" equivalent to "give anyone RCE on the host".

## Decision

Remote plugin installation must pass **defence-in-depth**, implemented in
`gleanchwah/core/plugin_manager.py`:

1. **Namespace allowlist** — only `gleanchwah-plugin-[a-z0-9][a-z0-9-]*`
   packages are accepted (`_PLUGIN_PKG_RE`, enforced even on direct calls).
2. **Static safety scan** — staged sources are scanned for dangerous
   patterns (`eval`/`exec`, `os.system`, `shell=True`, `pickle.loads`,
   dynamic `__import__`, …) via `_scan_plugin_safety`; any hit refuses
   install.
3. **Signature gate** — when `GLEANCHWAH_REQUIRE_PLUGIN_SIGNATURE=1`, the
   staged package must ship a `plugin.sig` validated (HMAC-SHA256 over a
   canonical file hash) against `GLEANCHWAH_PLUGIN_SIGNING_SECRET`.
4. **Isolated install** — `install_into_isolated_venv` installs into a
   dedicated virtualenv so plugins cannot pollute the host interpreter;
   the runtime sandbox must replace `shell=True` execution.

## Consequences

- Positive: installing a plugin can no longer execute arbitrary,
  unverified, un-scanned code. The attack surface is reduced to
  first-party, scanned, optionally signed packages in an isolated env.
- Negative: third-party plugins must adopt the `gleanchwah-plugin-*` naming
  and (when signatures are required) a publish-time signing step. This is a
  deliberate friction trade-off for safety.
- The API-side gate (`require_role(ADMIN)` +
  `desktop.allow_remote_plugin_install`) remains the outer perimeter; this
  ADR hardens the inner install path.

## References

- `gleanchwah/core/plugin_manager.py` — `_scan_plugin_safety`,
  `sign_plugin_package`, `verify_plugin_signature`,
  `install_into_isolated_venv`.
- `gleanchwah/tests/test_plugin_safety.py` — regression coverage.
