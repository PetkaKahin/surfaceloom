# Design

## Context

The private HyprGlass build renders Golden Gate windows and Omarchy layers in the Hyprland OpenGL ES render pass. It computes backdrop damage, window geometry and layer contours. HyprGlass can capture the desktop background before normal windows are drawn.

## Goals / Non-Goals

- Keep the prepared backdrop on the GPU and use the same texture for refraction and frosting.
- Preserve live compositor geometry, the existing theme profile, a native blur fallback and the rollback path.
- Give menus, popups and the dock a common background source and clip the result to each surface's visible shape.

## Decisions

- Use the published `Clear`/`Dark` clock recipe from SaMaili at `255d1a1` as the optical reference. Use its bounded height and inward displacement, calculate blur from the displaced distance, and apply its tint and intrinsic highlight. Map the reference geometry onto HyprGlass's window and layer distances. Keep spectral splitting disabled for the requested single-source blur. [Reference recipe](https://github.com/SaMaili/liquid-glass-renderer/blob/255d1a1412f5eae789fd0a5bf3444fd57b378b59/rust/glass-core/src/bin/glass-clock.rs#L39-L79)
- For menus, popups and the dock use HyprGlass's X-ray backdrop captured before normal windows and upper layers. Ordinary windows continue to use their underlying scene. The native fallback uses a single uniform blur within the compositor's existing masks.
- Use one padded capture clipped to valid framebuffer pixels. Generate a bounded mip chain on cache misses using the driver. Use HyprGlass's existing render-order and damage checks when choosing whether to refresh it. The window and layer paths share the sampling implementation and reuse the existing masks.
- Store blur independently of window and shell fill opacity. Map 15 percent to the original Clear Dark radius and select the mip count from the requested radius at the monitor's scale.
- Track X-ray backdrop generation separately from the foreground scene. Background and bottom surface commits, geometry changes and monitor reconfiguration invalidate the snapshot. Foreground-only damage can reuse both the monitor snapshot and the layer's prepared region.
- Keep the patch checked into SurfaceLoom and build it against the pinned HyprGlass release. The patch digest selects a new cached binary. Use the existing managed plugin lifecycle for reapply and rollback.

## Risks / Trade-offs

- Clipping a cropped capture at monitor bounds can change its allocation size as a window crosses an edge. Test those positions separately from movement within a monitor.
- Verify two overlapping layers and a normal window over a patterned backdrop. Within the overlap only the upper surface's material and content should be visible. Check transitions and clipping independently.
