# dw3-sprite-kit

Draw, import, check and pack hand-drawn field sprites for
[Digimon World 3: Definitive Edition](https://github.com/al4xdev/digimon-world-3-definitive-edition) (dw2003recomp).
The result is a **data mod**: a folder with `mod.json` and a `.dwsp` pack, which the game's launcher switches on.

What it does today: redraw **Ivy** (Girls Power's Kaili) over the hero's animations: running, the kick, ladders,
jumps, fishing, talking, and any other of the hero's animations, direction by direction and step by step. The game
ships a built-in pack (`port/sprites/*.dwsp` in the game's repository): `import-pack` opens
it here to change it.

- **A browser editor** (local, nothing leaves your machine): every animation of the hero's files, each direction's
  steps beside the game's own frames, a pixel editor in the game's 16-colour palette, onion skin, an animated
  preview at the game's timing, a check against the game, and one click to build, install or try the pack.
- **Importers**: `dw3-sprites` exports (a folder per action, `spritesheet.png` + `parametros.json`) and
  Aseprite's *Export Sprite Sheet* (PNG + JSON).
- **An MCP server** over the same project, so an AI agent can read the game's frames, draw, check and build while you
  watch the changes appear in the editor.

No game data comes with the kit, and no art is stored in this repository: the game's frames are read from your own
disc image (the PAL *Digimon World 2003*, SLES-03936), and your drawings stay in your project folder.

## Install

Python 3.10+ and [uv](https://docs.astral.sh/uv/):

```sh
uv venv && uv pip install -e .            # the kit
uv pip install -e '.[mcp]'                # plus the MCP server
```

## Use

```sh
dw3-sprite-kit new my-ivy --disc /path/to/dw2003.cue --name "Ivy: my animations" --author "Your name"
dw3-sprite-kit serve my-ivy               # opens the editor at http://127.0.0.1:8765/
```

In the editor: pick an animation on the left, a direction on top (S, SW, W, NW, N; the game mirrors SW, W and NW for
the east side), a step in the strip, and draw. Every stroke is saved. The red cross is the **actor's point**, the
spot between the feet where the game places the character: keep the feet on it, as the game's own frame (shown faintly
underneath) does. A drawing is at most 32×32 pixels.

| Key | |
|---|---|
| B, E, G, I, M | pencil, eraser, fill, colour picker (or right click), move |
| Ctrl+Z, Ctrl+Y | undo, redo |
| `,` `.` | previous, next step |
| arrows | move this step's drawing by a pixel; with Shift, the whole direction |

**Build pack** writes `build/<mod id>/` in the project; **Install** copies it into the game's settings directory
(`~/.local/share/dw2003/mods/` on Linux, `%APPDATA%\dw2003\mods\` on Windows), where the launcher's Mods screen lists
it, off until switched on. **Try in game** starts the game with the pack (set the game's path in Settings first).

The same from the command line:

```sh
dw3-sprite-kit import-dw3-sprites my-ivy /path/to/export # or: import-aseprite my-ivy 3CC:32 sheet.json
dw3-sprite-kit import-pack my-ivy dw3-sprites.dwsp       # a pack's drawings back in (e.g. the game's built-in)
dw3-sprite-kit actions my-ivy                           # every animation, its key and steps per direction
dw3-sprite-kit check my-ivy
dw3-sprite-kit build my-ivy                             # or: install
dw3-sprite-kit preview my-ivy --out preview.png         # what the game will show, from the built pack
```

### Aseprite

Export with *File › Export Sprite Sheet*, JSON data on (Hash or Array), **one tag per direction** named `S`, `SW`,
`W`, `NW`, `N` (or `SE`, `E`, `NE`: mirrored on import), as many frames per tag as the animation has steps. Mark the
actor's point with a **slice named `anchor`** whose pivot sits between the feet (or pass `--anchor x,y`). Colours
become the palette's: the exact ones, else the nearest (the import says how many pixels moved). Open
`frames/*.png` of a project to see the palette: they are indexed PNGs.

### MCP

```json
{ "mcpServers": { "dw3-sprite-kit": { "command": "dw3-sprite-kit", "args": ["mcp", "/path/to/my-ivy"] } } }
```

Tools: `project_info`, `list_actions`, `get_reference`, `get_frames`, `set_frame`, `nudge`, `copy_direction`,
`clear_direction`, `import_dw3_sprites`, `import_pack`, `import_aseprite`, `check`, `build`, `install`, `preview` (an
image). Frames are text: one character per pixel, `.` transparent, `1`-`f` the palette's indices. An open editor
shows an agent's changes within two seconds.

## How it works

See [docs/FORMAT.md](docs/FORMAT.md): the project, the frame of reference, and how a project becomes a pack. The pack
format and how the game applies it: dw2003recomp's `docs/definitive-edition/sprite-packs.md`.

## Em português

Kit para desenhar as animações da Ivy (ou importar do `dw3-sprites` e do Aseprite), conferir com o jogo e gerar o
data mod. `dw3-sprite-kit serve PROJETO` abre o editor no navegador; o MCP deixa um agente desenhar no mesmo projeto.
A cruz vermelha é o ponto do personagem (entre os pés). Nenhum dado do jogo vem no kit: ele lê o seu próprio disco.

## License

MIT. The game's frames the kit shows come from your disc and are not covered by it.
