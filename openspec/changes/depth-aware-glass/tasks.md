# Tasks

## 1. Compositor material

- [x] 1.1 Integrate the SaMaili optics and a single cached GPU backdrop into window and layer rendering. Verify that the patch applies to HyprGlass v1.2.0, builds against Hyprland 0.57.2 and compiles its OpenGL ES variants.
- [x] 1.2 Update the managed presets and binary revision, and document the new material. Verify package contents, cache migration, generated configuration and Acrylic fallback with the Python test suite.

## 2. Integration verification

- [x] 2.1 Render a translucent window and contoured menu over a fixed pattern in a separate Hyprland instance. Check edge and center behavior, movement and monitor clipping, and compare backdrop work against the previous patch with compositor diagnostics.

## 3. Reference material and layer isolation

- [x] 3.1 Port the published Clear Dark optical settings, remove legacy managed optics, and isolate the menu, popup and dock backdrop from normal windows and upper layers. Verify the pinned plugin build and the generated presets.
- [x] 3.2 Render overlapping windows, menus and dock layers in a separate Hyprland instance. Check the smooth transition, masking and application lifecycle before updating the active managed theme.

## Verification of the Clear Dark revision

In nested Hyprland, opaque window pixels changed outside the menu and dock, while interior crops of both layers were byte-identical with and without that window beneath them. The XDG popup rendered over the menu. The managed upgrade from `1.2.0-sl1` to `1.2.0-sl3` and back passed. The active desktop then loaded `1.2.0-sl3` with shaders ready and both saved transparency settings at 100%.

## Verification of the first implementation

The private build was installed, applied and rolled back through SurfaceLoom in a nested Hyprland 0.57.2 session on the Radeon 740M. A stationary window with changing client content hit the cache 22 times and captured no backdrop pixels. Checks covered three window sizes, a window partially off-screen, a contoured menu and an XDG popup.

During the scripted motion test at 746×912, the HyprGlass sampled-pixel counter fell from 1.77 to 0.73 megapixels per rendered frame. The sum of the measured HyprGlass GPU stages was 1.61 ms per frame on the previous patch and 1.50 ms on the new patch. These are nested compositor measurements. The test did not measure desktop presentation rate or battery power.
