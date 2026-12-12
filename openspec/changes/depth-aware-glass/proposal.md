# Proposal

## Why

Golden Gate's earlier port applied SaMaili's displacement curve with legacy edge settings and sampled the already composited desktop under menus and the dock. Use the published Clear material and the original desktop background for those layers to match the reference treatment.

## What Changes

- Render the published Clear Dark material from SaMaili's clock example inside each window or visible layer contour.
- Sample the background before normal windows and upper layers are drawn for menus, popups and the dock.
- Reuse GPU backdrop samples while valid.
- Preserve compositor clipping, menu masks and theme opacity controls. Use the native Kawase fallback.

## Capabilities

### New Capabilities

### Modified Capabilities

- `surface-appearance` gains depth-dependent glass optics and cached GPU backdrop preparation.

## Impact

The private HyprGlass patch, its ABI-specific build cache and the generated Golden Gate presets change. Hyprland 0.57.2 remains the target for the private build. The material uses the existing OpenGL ES context and theme profile format.
