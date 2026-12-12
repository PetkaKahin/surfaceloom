# Surface appearance

## Requirements

### Requirement: Typed appearance values

A bundled theme MAY specify `[appearance]` alongside its colors. Padding is an integer from 0 to 64 layout pixels. Fill opacity is a number from 0 to 1. Booleans are invalid for both. Omitting a setting preserves the existing value.

#### Scenario: Apply a theme to Omarchy Shell

- **WHEN** a theme specifies `control-padding-x`, `control-padding-y`, or `popup-padding`
- **THEN** the Omarchy adapter writes the corresponding key under `[spacing]` in the user override
- **AND** `panel-opacity` maps to `[bar].background-alpha` and `popup-opacity` maps to `[popups].background-alpha`
- **AND** the theme preview reports available settings and saves colors and geometry in one reversible operation

#### Scenario: Apply the same profile to Qt without Omarchy

- **WHEN** only QtEngine is available
- **THEN** supported colors still apply and the shell settings are excluded from the available count
- **AND** whole-window opacity is never substituted for fill opacity

## Planned compositor integrations

Separate compositor geometry (window corner radius, gaps and border thickness), application widget geometry (padding and widget corners), and surface effects (fill alpha, blur and shadows). Omarchy Shell inherits its shared corner radius from Hyprland. The shell adapter owns spacing and alpha, while a future compositor adapter owns the window radius.

A blur integration must operate in the compositor's render pipeline. For each frame, its coverage must use the same transformed surface geometry and clip as the window, including rounded edges. A fixed rectangle or separate desktop overlay cannot satisfy this requirement.

| Target | Verification before advertising support |
| --- | --- |
| Hyprland native blur | Test moving and resizing a translucent rounded window, pop-in/pop-out and workspace animation. Verify the effect stays within the animated shape. Record the compositor version. |
| KWin native or paired effect | Test move, resize, maximize and restore. Test Wobbly Windows and Magic Lamp separately on the supported KWin version. Verify blur uses the same deformation or is consistently suppressed during an unsupported animation. Stock blur can skip transformed windows, so enabling it alone does not establish support. |

## Focused regression checks

- Profile or shell mappings: `python3 -B -m unittest discover -s tests -p test_surface_appearance.py`
- Shared journal or apply logic: run the theme application and Omarchy tests, including a failed second write and restoration of an absent override file.
- Compositor effects: run the visual checks above on the target compositor. Linux configuration tests cannot validate per-frame clipping.

References: [Hyprland decoration options](https://wiki.hypr.land/configuring/core/config-options/) and [KWin BlurEffect](https://github.com/KDE/kwin/blob/master/src/plugins/blur/blur.cpp).

### Golden Gate glass on Hyprland 0.57

Golden Gate requires the Hyprland desktop adapter. The ordinary Ghostty theme include and Omarchy shell override participate in the same journal batch when available. Ghostty requests blur and sets background alpha without fading text. Omarchy menu background alpha (0.75 by default, configurable from 0.40 to 1.00) exceeds the layer mask threshold (0.32), while its full-screen scrim (0.16) falls below it. Menu animation rules override Omarchy's explicit `no_anim` and `animation = "none"` for menu, clipboard and emojis. The compositor outline is one logical pixel. A directional bevel and focus-dependent highlight follow the rounded surface normal. Window glass uses HyprGlass soft refraction (edge_height and refraction_spread both zero). Its displacement decays exponentially with a 17 px length scale and tapers smoothly to zero by three lengths. Menu cards and layer popups inherit the same falloff with a 10 px scale and lower displacement, masked to the contour. Compare diagonal stripes crossing the former 17 px and 10 px boundaries, and compare to zero refraction to check that the edge still bends while the center stays flat. Opening geometry uses a damped spring, while alpha and closing geometry use Bézier curves. XDG popups have separate fade leaves. The same spring drives repositioning and resizing, and workspaces use a short slide and fade. A non-fullscreen window rule sets the profile radius even when Omarchy previously assigned a per-window radius. Ghostty gets full compositor opacity and controls transparency at the background only.

Theme settings store the chosen background opacity in the managed compositor block and apply it to Ghostty and both Omarchy fills in the same journal batch. Reopening the settings reads the saved value. Canceling leaves all files untouched. An explicit apply reloads the compositor even for identical files and checks config errors, border width and rounding via IPC before reporting success.

For Hyprland release commit 11cbc6c, build HyprGlass tag v1.2.0 at commit 5671438 on confirmed apply. The private library is an application build cache keyed by dependency versions. The theme registers it with the compositor for config-managed loading and unloading. Compatible externally loaded plugins keep their own lifecycle. If local compilation is unavailable the native material uses size 8, three passes, 2.5% sharp backdrop transmission and a 32 px lens rim. Configuration preview performs no download or build. On a cold build the worker reports download, verification, compilation and atomic install. Only the UI thread draws the current stage, elapsed time and activity indicator while waiting. Cached builds skip the progress screen.

Regression check: run `python -B -m unittest discover -s tests -p test_hyprland_profile.py` for repeated application, unsupported desktops and grouped restoration. In a separate Hyprland instance, compare ordinary Ghostty over fine lines and broad colored bands, with and without the plugin. Inspect the menu mask with a layer named `omarchy-menu` drawing a translucent card above a full-screen scrim. Inspect `hyprctl configerrors`, `hyprctl hyprglass status` and the active animation leaves. Verify removing the managed block unloads the private plugin. The [theme guide](../../../docs/themes.md) contains a screenshot of the terminal and layer fixture.
