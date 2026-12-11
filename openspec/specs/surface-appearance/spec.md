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

The profile selects the compositor's native Acrylic material. Its 44 px curved rim displaces the backdrop by up to 38 px. The catalog offers a floating Ghostty test window after applying the profile and on reopening an already applied profile. The window requests native background blur and sets its background alpha from `window-acrylic-opacity`. Its foreground retains full opacity. Only its dedicated app ID receives positioning rules. The compositor material also applies to ordinary surfaces that participate in blur.

Visual regression fixture on 0.57.2: put a colored diagonal pattern behind the floating window. Check that the pattern bends inside the rounded rim, stays softly blurred in the center and remains sharp outside. Compare against the same frame with refraction set to zero. A screenshot from the nested compositor is in [the theme guide](../../../docs/themes.md). An opaque Ghostty surface with only a compositor opacity rule showed sharp stripes in this fixture.
