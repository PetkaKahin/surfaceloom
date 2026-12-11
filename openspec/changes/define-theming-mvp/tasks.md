## 1. Profile and CLI

- [ ] Define the versioned TOML schema, validation messages, and example profile.
- [ ] Define the adapter contract and implement a read-only preview with per-property support.
- [ ] Implement apply and rollback with conflict detection and partial failure recovery.

## 2. First adapters

- [ ] Map supported Omarchy Shell roles to user-owned configuration.
- [ ] Map supported QtEngine palette roles and verify the resulting colors in Dolphin.
- [ ] Report skipped widget-specific effects and any reload steps.

## 3. Release preparation

- [ ] Verify a single profile previews and applies visible colors in both targets.
- [ ] Verify rollback, missing targets, and recovery after a failed write.
- [ ] Document installation, profile syntax, and supported properties for a GitHub release.
