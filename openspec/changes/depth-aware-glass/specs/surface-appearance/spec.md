# Spec Delta

## ADDED Requirements

### Requirement: Depth-dependent Golden Gate glass

The managed Golden Gate material SHALL use a continuous Clear material profile for displacement and blur. Glass coverage SHALL follow the compositor's window geometry and the visible contours of menus, popups and the dock.

#### Scenario: Rounded window moves across a striped backdrop

- **WHEN** a translucent Golden Gate window moves or resizes across a patterned backdrop
- **THEN** the edge bends the pattern and smoothly transitions into an undistorted, blurred interior
- **AND** the effect follows the animated window and uses only available backdrop pixels at a monitor edge

#### Scenario: A menu opens over its scrim

- **WHEN** an Omarchy menu or popup opens or fades with Golden Gate active
- **THEN** its visible contour determines the glass edge
- **AND** labels, controls and transparent regions retain their existing compositing and opacity behavior

#### Scenario: An upper shell surface overlaps desktop content

- **WHEN** a managed menu, popup or dock overlaps another window or upper layer
- **THEN** its glass shows the desktop background from before those elements are drawn
- **AND** the effect is visible only within the upper surface's own coverage

### Requirement: Cached GPU backdrop preparation

The managed Golden Gate material SHALL derive its sharp and blurred samples from one GPU backdrop capture and reuse the result until the sampled backdrop or geometry changes.

#### Scenario: A cached surface redraws

- **WHEN** the compositor redraws a glass surface and its cached backdrop remains valid
- **THEN** the glass pass uses the cached blur levels without repeating backdrop capture or blur generation

#### Scenario: Foreground content changes under isolated shell glass

- **WHEN** a terminal or upper shell layer repaints over a fixed wallpaper
- **THEN** the menu, popup and dock reuse the cached desktop backdrop
- **AND** moving, replacing or repainting a background or bottom layer invalidates the affected snapshot

#### Scenario: The private renderer is unavailable

- **WHEN** SurfaceLoom cannot use the private HyprGlass build on the current Hyprland installation
- **THEN** Golden Gate uses a uniform native Kawase blur and retains the existing opacity settings

### Requirement: Independent backdrop blur strength

Golden Gate SHALL persist backdrop blur strength from 0 to 100 percent in five-percent steps independently of its two transparency controls.

#### Scenario: Blur changes at a fixed transparency

- **WHEN** a user sets transparency to 60 percent and changes backdrop blur
- **THEN** the saved client fill opacity stays at 0.4 while the rendered backdrop blur changes
- **AND** choosing zero skips blur level generation while retaining refraction on the managed material
