# v1.0.0 port log

Base: custom removal stack at `b0d75eb701`, merge base `6621a0c8fb`.

| Original v1.0.0 commit | Ported commit | Topic branch | Range-diff | Focused test |
|---|---|---|---|---|
| `c0eb5082bf` memory notice_callback | `5198df99f6` | `custom-memory-notice-callback` | equal | `tests/agent/test_memory_provider_init.py` 6 passed |
| `3e1de24372` vault.update | `d9390eac17` | `custom-vault-update` | equal | `tests/tui_gateway/test_vault_methods.py` 15 passed |
| `359b1d57e6` relay-aware provider catalog | `ec57855187` | `custom-relay-aware-catalog` | docs context line differs; functional diff equal | `tests/hermes_cli/test_models_relay_base_url.py` 11 passed |

Dropped: `df48af627d` persistence prompt-cache clock. Cherry-pick was empty because the change is already present in the restored tree, even though the commit is not an ancestor.

Final combined test run: 3 files, 32 tests passed.

Verification: `python3 custom/status.py --ref v1.0.0` passes.
