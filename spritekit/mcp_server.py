"""The kit as an MCP server (stdio), over the same project as the web frontend: an agent's changes show up in an open
browser within a couple of seconds, and the artist's in the agent's next read. Needs the `mcp` extra.

Frames travel as text: rows of one character per pixel, "." transparent and 1-9, a-f the palette's indices; x, y the
top-left corner from the actor's point (the spot between the feet where the game places a person)."""
import functools

try:  # the MCP SDK 2.x; 1.x named the server FastMCP
    from mcp.server.mcpserver import Image
    from mcp.server.mcpserver import MCPServer as FastMCP
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:
    from mcp.server.fastmcp import FastMCP, Image
    from mcp.server.fastmcp.exceptions import ToolError

from . import game
from .service import Service

INSTRUCTIONS = """dw3-sprite-kit: hand-drawn field sprites for Digimon World 3: Definitive Edition (dw2003recomp).
A project redraws the hero's animations (Junior's files, or Ivy over them with Girls Power), direction by direction
(slots 0-4: S, SW, W, NW, N; the game mirrors 1-3 for the east), step by step. Start with project_info and
list_actions; get_reference shows the game's own frames of a direction, get_frames the project's; set_frame writes
one step. check before build. Frames are text rows ('.' transparent, 1-f palette indices) with x, y from the actor's
point. Keep a drawing within 32x32, its feet near y=0 like the game's frames."""


def _rows(f):
    px = f["px"]
    return ["".join("." if c == "0" else c for c in px[y * f["w"]:(y + 1) * f["w"]]) for y in range(f["h"])]


def _frame_text(i, f, ref=None):
    head = f"step {i + 1}" + (f" (shown {ref['time']} ticks)" if ref else "")
    if f is None:
        return head + ": not drawn (the game's frame stays)"
    return f"{head}: x={f['x']} y={f['y']} {f['w']}x{f['h']}\n" + "\n".join(_rows(f))


def _said(fn):
    """The kit's own errors (a bad key, a missing file) reach the agent as their message, not as a crash."""
    @functools.wraps(fn)
    def run(*a, **k):
        try:
            return fn(*a, **k)
        except (ValueError, FileNotFoundError, FileExistsError, KeyError, StopIteration) as e:
            raise ToolError(str(e) or type(e).__name__) from e
    return run


def build_server(root):
    svc = Service(root)
    mcp = FastMCP("dw3-sprite-kit", instructions=INSTRUCTIONS)

    def tool(fn):
        return mcp.tool()(_said(fn))

    @tool
    def project_info() -> dict:
        """The project: name, author, mod id, flags, palette (16 RGB, index 0 transparent), paths."""
        i = svc.info()
        i.pop("palette555", None)
        return i

    @tool
    def list_actions(only_drawn: bool = False) -> str:
        """Every animation of the hero's files: key (FILE:anim), name, steps per direction, steps drawn."""
        out = []
        for a in svc.actions():
            if only_drawn and not any(a["drawn"].values()):
                continue
            dirs = " ".join(f"{game.SLOTS[s]} {a['drawn'][s]}/{a['steps'][s]}" for s in range(5))
            out.append(f"{a['key']}  {a['name']}  [{dirs}]")
        return "\n".join(out)

    @tool
    def get_reference(key: str, slot: int) -> str:
        """The game's own steps of one animation and direction (its frames, in its own colours' indices)."""
        refs = svc.reference(key, slot)
        return "\n\n".join(_frame_text(i, r, r) for i, r in enumerate(refs))

    @tool
    def get_frames(key: str, slot: int) -> str:
        """The project's drawings of one animation and direction, step by step."""
        refs = svc.reference(key, slot)
        return "\n\n".join(_frame_text(i, f, refs[i]) for i, f in enumerate(svc.frames(key, slot)))

    @tool
    def set_frame(key: str, slot: int, step: int, x: int, y: int, rows: list[str]) -> str:
        """Writes one step (step counts from 0). rows: equal-length strings, '.' or '0' transparent, '1'-'f' the
        palette's indices; x, y: the top-left corner from the actor's point. Empty rows clear the step."""
        rows = [r.replace(".", "0").replace(" ", "0").lower() for r in rows]
        if rows and len({len(r) for r in rows}) != 1:
            raise ValueError("rows of different lengths")
        frame = None
        if rows and rows[0]:
            frame = {"x": x, "y": y, "w": len(rows[0]), "h": len(rows), "px": "".join(rows)}
        rev = svc.set_frame(key, slot, step, frame)
        return f"saved (rev {rev})"

    @tool
    def nudge(key: str, slot: int, dx: int, dy: int, step: int | None = None) -> str:
        """Moves a direction's drawings (or one step's) on screen by dx, dy pixels."""
        return f"moved (rev {svc.nudge(key, slot, dx, dy, step)})"

    @tool
    def copy_direction(key: str, slot: int, to_key: str, to_slot: int, mirror: bool = False) -> str:
        """Copies a direction's drawings onto another animation's direction (e.g. the field's run onto the scenes')."""
        return f"copied (rev {svc.copy(key, slot, to_key, to_slot, mirror)})"

    @tool
    def clear_direction(key: str, slot: int) -> str:
        """Clears a direction: the game's frames come back."""
        return f"cleared (rev {svc.clear(key, slot)})"

    @tool
    def import_dw3_sprites(export_dir: str) -> str:
        """Imports a dw3-sprites export (a folder per action: spritesheet.png + parametros.json)."""
        return "\n".join(svc.import_dw3_sprites(export_dir))

    @tool
    def import_pack(pack_path: str) -> str:
        """Brings a pack's drawings (.dwsp) back into the project, e.g. the game's built-in port/sprites/*.dwsp."""
        return "\n".join(svc.import_pack(pack_path))

    @tool
    def import_aseprite(key: str, sheet_json: str, anchor_x: int | None = None, anchor_y: int | None = None) -> str:
        """Imports an Aseprite sheet export (tags S/SW/W/NW/N) into one animation; the actor's point from a slice named
        'anchor', or anchor_x/anchor_y in a cel."""
        anchor = (anchor_x, anchor_y) if anchor_x is not None and anchor_y is not None else None
        return "\n".join(svc.import_aseprite(key, sheet_json, anchor))

    @tool
    def check() -> str:
        """Checks the project against the game: errors stop a build, warnings do not."""
        r = svc.check()
        return "\n".join(f"{c['level']}: {c['where']}: {c['message']}" for c in r) or "nothing to fix"

    @tool
    def build() -> str:
        """Builds the data mod (mod.json + the pack) into the project's build/<mod id>/."""
        b = svc.build()
        return "\n".join(b["report"] + [f"data mod: {b['dir']}"])

    @tool
    def install() -> str:
        """Builds, then copies the data mod into the game's settings directory (mods/<id>/); the launcher's Mods
        screen switches it on."""
        b = svc.install()
        return "\n".join(b["report"] + [f"installed: {b['installed']}"])

    @tool
    def preview(key: str | None = None, slot: int | None = None, scale: int = 3) -> Image:
        """A picture of what the game will show with the built pack: one direction (key and slot), or every drawn
        one. The red mark is the actor's point; a reddish cell is a step left to the game."""
        return Image(data=svc.preview_png(key, slot, scale), format="png")

    return mcp


def run(root):
    build_server(root).run()
