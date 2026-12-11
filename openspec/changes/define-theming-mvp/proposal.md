# SurfaceLoom

## Why

Linux desktop shells and applications read appearance settings from different sources. A shared profile would let users style common UI surfaces consistently and see which settings their desktop can apply.

## What Changes

- Define a versioned TOML profile for UI surfaces and a CLI that validates, previews, applies, and reverts a profile.
- Include Omarchy Shell and QtEngine adapters in the first release. Use Dolphin to verify the Qt path.
- Define an adapter interface that can accommodate GTK and additional toolkits after the first release.
- Record support per property so the CLI can explain which settings will take effect.

## Capabilities

### New Capabilities

- `theme-profile` defines the common profile and its preview, apply, and rollback behavior.
- `desktop-adapters` translates supported appearance settings into desktop-native configuration.

## Impact

SurfaceLoom is planned as a standalone Linux CLI distributed through GitHub. Its initial integrations target user-owned Omarchy Shell and QtEngine configuration. The CLI runs on demand. The desktop continues handling shortcuts, layout, and window behavior.
