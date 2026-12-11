## ADDED Requirements

### Requirement: Report support per surface property

Each adapter SHALL detect its target and report support for each requested property, including reload requirements. Unsupported effects SHALL be reported without substituting whole-window opacity for surface fill opacity.

#### Scenario: Qt cannot blur a sidebar through its palette

- **WHEN** the QtEngine adapter receives a sidebar blur request
- **THEN** the preview records it as unsupported and still shows supported Qt palette changes

#### Scenario: A target is absent

- **WHEN** a user previews a profile on a machine without Omarchy Shell
- **THEN** the report marks that adapter unavailable and includes plans for detected targets

### Requirement: Integrate through user-owned configuration

The initial adapters SHALL support Omarchy Shell surface colors and QtEngine palette roles. They SHALL preserve existing shortcuts, layouts, and window behavior.

#### Scenario: Apply a profile on Omarchy with QtEngine

- **WHEN** the user applies a profile with supported colors for both adapters
- **THEN** the adapters update the user configuration and report how the shell and Dolphin pick up the result
