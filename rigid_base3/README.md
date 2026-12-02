# Rigid Base 3

[Interactive assembly](https://modular-flying-probe-arm.seveibar.chatgpt.site/rigid-base3.html) · [Ring and deck STLs](https://github.com/tscircuit/probe-robot-arm/releases/download/rigid-base3-v2/rigid-base3-ring-and-deck.zip) · [Two-plate P2S project](https://github.com/tscircuit/probe-robot-arm/releases/download/rigid-base3-v2/rigid-base3-p2s.3mf)

Print the internal ring and rotating deck at 100% scale on separate P2S plates. Both are single pieces. The STLs are supplied in millimetres with their print faces at Z = 0. The deck prints top-face down and the ring prints with its six bosses facing up.

| Part | Print dimensions | Centered edge clearance on a 256 mm square bed |
| --- | --- | --- |
| 216-tooth internal ring | 244 × 244 × 24.2 mm | 6 mm per edge |
| Rotating deck | 244 × 244 × 12 mm | 6 mm per edge |

The two-plate project uses a P2S with a 0.4 mm nozzle, textured PEI plate, 0.20 mm Standard process, Generic PETG and a 3 mm outer brim. Both plates were sliced in Bambu Studio. The fixed base and stand also have 244 mm square footprints. The upright one-piece Z cage measures 244 × 244 × 324 mm and requires a taller printer. Physical prints, tracking under load and probe accuracy remain untested.

## Printing the Z support

Place the 244 × 244 × 324 mm cage upright on its flat foot. In revision 2, both rear ribs meet solid columns between the cylinder windows. The mounting plate rests on full-width posts. Each horizontal mounting hole has a small peaked roof above its 3.4 mm clearance circle. The 30 hole centers and ten foot fasteners match revision 1.

Bambu Studio generated zero support extrusion with both automatic tree and automatic normal supports on an H2S, using the standard 30° threshold, 0.4 mm nozzle, 0.20 mm layers and Generic PETG. At a 45° slicer threshold, Bambu Studio also supports the 45° window roofs. The H2S project includes the upright part, settings and sliced preview. [Revision 2 cage STL](https://github.com/tscircuit/probe-robot-arm/releases/download/rigid-base3-v2/Cylindrical_Z_support.stl) · [H2S cage project](https://github.com/tscircuit/probe-robot-arm/releases/download/rigid-base3-v2/rigid-base3-z-support-h2s.3mf)

## Mechanical interfaces

The compact drive uses a module-1, 216-tooth internal ring and the existing 12-tooth pinion. Set rotary motion conversion to **18 motor revolutions per output revolution**. The nominal pinion center is 102 mm from the spindle, 24 mm inward from Rigid Base 2. The ring keeps its 12 mm gear face and 45° roller track. Its six M3×40 screws lie on a 228 mm bolt circle.

Use the Rigid Base 3 ring, deck, fixed base, stand, pinion bearing cap and cylindrical Z support together. The fixed base relocates the four 625ZZ rollers and motor, and the stand uses a 198 mm square leg pattern. The compact cage retains the Z actuator grid and uses ten M4×12 foot screws. The actuators, pinion, spindle and bearing cartridge retain their interfaces.

## Rebuild

From the repository root with the packages in `rigid_base/requirements.txt` and `networkx` installed:

```sh
python -m rigid_base3.model
python -m rigid_base3.check prints
python -m rigid_base3.check fit
python -m rigid_base3.check collision
python -m rigid_base3.check rotation
python -m rigid_base3.check explosion
python -m rigid_base3.slice_p2s
python -m rigid_base3.slice_cage
python -m rigid_base3.package
```

Both slice commands accept `--bambu` and `--profiles` for a non-default Bambu Studio installation. Pass `--reference-stl <v1-cage.stl>` to `slice_cage` to include the previous cage in a matched tree-support comparison. Packaging expects the existing Rigid Base 2 web assets in the site directory. It emits the new viewer assets and release downloads under `output/rigid-base3/release`. The viewer reads the existing actuator and hardware meshes from Rigid Base 2 and applies their new positions. All six redesigned parts use new mesh data, and the downloadable STEP and STL files come from the full Rigid Base 3 CAD export.

The fit report checks the actual STL envelopes, print faces, six ring bolt seats, ten cage mounts, and the cage clearance throughout the linear strokes. The common checks cover 65 gear mesh positions over one tooth pitch, nine linear poses, 24 sampled base angles, continuous ring clearance envelopes, and the service explosion. The slice report identifies the exact source STLs and Bambu project by SHA-256.
