# Desktop motion

## ADDED Requirements

### Requirement: Portable motion intent

Profiles describe events independently: window open, close, move/resize, minimize and restore; desktop overlay open and close; workspace switch. Duration is expressed in milliseconds where the backend supports it. An omitted setting inherits desktop behavior. Each adapter reports available options per event and leaves unsupported events untouched.

### Requirement: Render effects with the animated surface

A supported moving blur must follow the surface geometry, rounding, clip, and opacity across frames. No screen-space overlay or periodic geometry polling may be used. Suppressed blur is a separate capability from blur that remains visible and follows deformation.

### Requirement: Keep shell and compositor transitions separate

Wayland layer transitions apply to an entire layer. A menu, notification or tooltip that animates inside a persistent Quickshell layer requires a shell-level integration. Changing a compositor layer transition must not be reported as control over those internal transitions.

### Requirement: Reversible setup

Motion config must use a version-specific adapter and a reversible user-owned config change. Validate the generated config before activation where supported, surface reload errors, and restore the previous settings if activation fails. Applying a theme must not alter existing shortcuts or monitor layout.
