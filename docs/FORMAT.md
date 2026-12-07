# How the kit works

## The game's side

The field draws a character from an **actor sprite file** (dw2003recomp `docs/FORMATS.md` "Actor sprites"): an offset
table of sub-files, an animation table (an animation is a script per direction slot 0-4: S, SW, W, NW, N; the game
mirrors 1-3 for the east), scripts of steps `{time, frame, x, y}` (time in 30 Hz ticks; 0 loops, -1 ends) and frames,
4-bit TIMs of at most 32×32 with a 16-colour CLUT. A step draws its frame with its top-left corner at `(x, y)` from the
**actor's point**, the spot between the feet where the game places the character.

The hero's files (`spritekit/game.py`): P002PLAY (the field), P001PLAY (the story's scenes), P002PLYK (the kick),
P002PLYL (ladders), P002PLYD (jumps), P002PLYF (fishing). Girls Power paints them into Kaili when she is the hero; a
pack for Ivy goes on top of that, with Kaili's palette (P011MINO's), so the skins that recolour her still work.

## The project

A directory: `project.json` and `frames/<FILE>_<anim>/<slot>_<step>.png`. Each drawn step is an indexed PNG in the
project's palette (index 0 transparent), trimmed to its pixels, and its `x, y`: the top-left corner from the actor's
point. That is **screen space**, the one frame of reference everything shares: the editor shows it, the importers
convert to it, the pack builder starts from it, and the preview is drawn in it. So a drawing sits on screen exactly
where the project says, whatever frame and offsets the game used there.

`project.json`: `kit` (1), `name`, `author`, `mod_id`, `description`, `flags` (`kaili`), `disc`, `palette` (16
RGB555 words), `rev` (one more at every save: the editor watches it), `game` and `settings_dir` (for *Try in game*
and *Install*), and `actions`: `{"<FILE>:<anim>": {"<slot>": [{"png", "x", "y"} or null per step]}}`. A null step,
or a direction or animation left out, keeps the game's frame.

## Importers

- **dw3-sprites export**: a folder per action (`NN - name/` with `spritesheet.png` and `parametros.json`).
  Its cels are a fixed size per action and put the actor's point at a fixed cel pixel per direction, measured from the
  Idle card (the disc frames) against the disc. Action numbers map to the game's animations where the steps per
  direction match (`DW3_SPRITES_ACTIONS`); a direction with another count is reported and skipped.
- **Aseprite**: the sheet's JSON, a tag per direction, the actor's point from a slice named `anchor`.

Colours map to the palette's exact colour (compared at 5 bits per channel, as the game keeps them), else the nearest.

## From a project to a pack

`build.py`, per file:
1. Each drawn step's script entry (`(script, entry)`) gets its drawing and screen position. Animations can share a
   script; the last one wins (the check warns).
2. Each distinct drawing needs a frame. It **repaints** a frame the game already shows at one of its steps when every
   step of the file showing that frame shows this same drawing and the drawing fits the frame. Otherwise it gets a
   **new** frame (32×32, the template of its VRAM fields an existing 32×32 frame): the file grows.
3. The drawing stands on the frame's bottom, centred; the entry's offsets are set so the drawing lands at its screen
   position: `x = drawing x - (frame w - drawing w) / 2`, `y = drawing y - (frame h - drawing h)`.

The pack's records (NEW, PAINT, ENTRY) and how the game applies them: dw2003recomp
`docs/definitive-edition/sprite-packs.md`. `simulate.py` applies a pack to the disc's files the same way, on a model
of frames and scripts; the preview and the tests read packs through it, so they check the pack, not the project.

## Verified

A `dw3-sprites` export, imported and built by the kit, gives a pack that the game (its `DW3_GIRLS_DUMP`) shows exactly as
the pack made and played by hand before the kit: every one of the 1194 steps of the hero's files on screen, pixel for
pixel. `tests/test_kit.py` does the same kind of round trip with the disc's own frames (no art needed).
