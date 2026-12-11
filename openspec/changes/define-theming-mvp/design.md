## Context

SurfaceLoom coordinates native configuration across Linux UI toolkits. Panel fills, palettes, widget geometry, and compositor blur have different support boundaries.

## Decisions

- A TOML profile describes roles such as popup, sidebar, and button. Each property has one meaning across adapters. The first release demonstrates shared color and exposes independent support for fill opacity, radius, and blur.
- The CLI asks built-in adapters to detect the target and produce a read-only plan. Each plan reports supported properties, skipped properties, pending edits, and reload requirements. Apply rechecks the input files before writing. Built-in adapters provide the first implementations of the interface. GTK and third-party module loading can follow once the interface has been exercised.
- Omarchy maps supported roles to its user shell TOML. QtEngine maps supported roles to a user-owned color scheme. Palette mapping can cover several widgets at once, so preview describes the actual scope of each edit. Qt sidebar-specific styling needs separate feasibility work.
- Serialize applies and use atomic replacement for individual files. Retain the prior data and expected post-apply contents in a local journal for rollback and partial failure recovery.
- Delegate rendering to the shell and toolkit. The CLI exits after each command. For any future blur integration, compare idle power with the effect enabled and disabled under the same desktop conditions.

## Open Questions

- Which visual properties can Dolphin expose independently through the Qt styles commonly installed on Linux?
- Which GTK versions and widget roles have stable enough styling hooks to support in the next adapter?
