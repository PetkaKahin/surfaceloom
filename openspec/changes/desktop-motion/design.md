# Design

| Event | Hyprland / Omarchy | KDE Plasma / KWin | GNOME Shell / Mutter |
| --- | --- | --- | --- |
| Window opens or closes | Separate Lua animation leaves for entry and exit, with timings, curves and supported styles | Choose installed open/close effects; verify which parameters can be set on the target version | Start with the system enable/disable preference; granular effects require a version-matched extension |
| Window moves or resizes | Native geometry transitions | Stock movement effects include Wobbly Windows | Extension-specific |
| Window minimizes or restores | Do not map to window close or open. No dedicated minimize/restore leaves in the documented tree | Native effects such as Magic Lamp; verify minimize and restore separately | Extension-specific for custom effects |
| Menu or notification appears | Native layer transition if it maps and unmaps as a layer; internal Omarchy transitions are QML-owned | Depends on the owner: Plasma, individual application or compositor | Shell-owned transitions are extension-specific; app menus belong to the toolkit |

First pass on the installed Hyprland 0.57.2 session: Golden Gate · Violet Black only. Try 170 ms window entry with a small scale-in, 120 ms window exit, and a short layer fade. Verify which actual Omarchy surfaces map to those layer transitions. Keep existing window placement and gestures.

Test an opaque reference and a translucent rounded window over a high-contrast background. Review opening, closing, moving/resizing and layer transitions frame by frame. Record whether the blur follows the surface, disappears, or leaks outside its shape. Test interrupted and rapidly reversed transitions. For KDE add explicit Magic Lamp and Wobbly Windows cases. Current KWin Blur can skip transformed windows and its shown region transformation handles scale and translation, so deforming blur must be verified with a cooperating compositor effect.

References: [Hyprland animations](https://wiki.hypr.land/configuring/core/animations/), [KDE Desktop Effects](https://docs.kde.org/stable_kf6/en/kwin/kcontrol/kwineffects/kwineffects.pdf), [KWin BlurEffect](https://github.com/KDE/kwin/blob/master/src/plugins/blur/blur.cpp), [GNOME Shell extension architecture](https://gjs.guide/extensions/overview/architecture.html).

## Desktop profiles and dependencies

A catalog item represents a desktop profile. It may change presentation and behavior through different adapters. Its localized description states what it changes, and its effects depend on the detected desktop and installed capability versions.

Future dependency-managed profiles must resolve platform and version constraints before any mutation. Persist the requested version, whether the dependency existed before install, and which active profiles still reference it. Restore desktop settings before cleanup. Remove a dependency only when SurfaceLoom introduced it, no active profile references it, and the backend can verify it was neither adopted explicitly nor required by another package or consumer. Keep it when current ownership cannot be established. Test pre-existing dependencies, shared references, later adoption, and interrupted install and rollback independently.

Current test profile scope is Hyprland only. It sets native Acrylic blur with a dark neutral tint, a muted violet active border, and translucency overrides for Dolphin, Ghostty, and the SurfaceLoom window class. Fullscreen opacity stays at 1 for those windows. The profile uses a 280 ms 82% scale-in, a 220 ms 88% scale-out and a 230 ms layer fade. Earlier catalog palettes can be restored via their existing history; applying the test profile does not write those adapters' files.
