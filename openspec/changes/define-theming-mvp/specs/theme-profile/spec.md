## ADDED Requirements

### Requirement: Shared appearance profile

The CLI SHALL validate a versioned TOML profile with semantic surface roles and typed appearance properties. A surface's fill opacity SHALL describe its background alpha.

#### Scenario: Preview a shared color

- **WHEN** a valid profile assigns a background color to a surface supported by both installed adapters
- **THEN** the CLI shows the pending changes for both adapters without modifying their files

#### Scenario: Reject invalid input

- **WHEN** the profile contains an invalid color, out-of-range opacity, or unsupported schema version
- **THEN** the CLI reports the affected key and stops before applying changes

### Requirement: Reversible apply

The CLI SHALL preserve unrelated settings and record its changes so users can revert the last successful apply. It SHALL detect later edits to managed settings before overwriting them during rollback.

#### Scenario: An adapter fails during apply

- **WHEN** writing one adapter's planned changes fails after another adapter succeeds
- **THEN** the CLI attempts to restore the earlier state and reports any paths that still need recovery

#### Scenario: Revert after a conflicting edit

- **WHEN** a managed setting has been edited since the last apply
- **THEN** rollback reports the conflict and preserves the user's edit
