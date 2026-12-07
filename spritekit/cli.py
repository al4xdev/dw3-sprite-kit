"""dw3-sprite-kit's command line."""
import argparse
import sys
from pathlib import Path

from . import game
from .disc import Disc, DiscError
from .project import Project
from .service import Service

# Only Ivy so far: the game applies a pack while Girls Power paints Junior's files into Kaili. A pack for Junior
# himself needs the game to apply packs without Girls Power too (and a flag saying which hero a pack is for).
TARGETS = {
    "ivy": ("Kaili's palette; applied only while Kaili is the hero (Girls Power)", ["kaili"]),
}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="dw3-sprite-kit", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new", help="start a project")
    p.add_argument("dir")
    p.add_argument("--disc", required=True, help="your Digimon World 2003 disc (.cue or .bin)")
    p.add_argument("--name", required=True)
    p.add_argument("--target", choices=TARGETS, default="ivy",
                   help="; ".join(f"{k}: {v[0]}" for k, v in TARGETS.items()))
    p.add_argument("--author", default="")
    p.add_argument("--mod-id")
    for name, hlp in (("serve", "open the editor in the browser"), ("mcp", "run the MCP server (stdio)"),
                      ("actions", "list the animations"), ("check", "check the project"),
                      ("build", "write build/<mod id>/ (mod.json + pack)"),
                      ("install", "build, then copy into the game's settings directory"),
                      ("preview", "a PNG of what the game will show")):
        p = sub.add_parser(name, help=hlp)
        p.add_argument("dir")
        if name == "serve":
            p.add_argument("--port", type=int, default=8765)
            p.add_argument("--no-browser", action="store_true")
        if name == "preview":
            p.add_argument("--out", default="preview.png")
            p.add_argument("--key")
            p.add_argument("--slot", type=int)
    p = sub.add_parser("import-dw3-sprites", help="import a dw3-sprites export")
    p.add_argument("dir")
    p.add_argument("export")
    p = sub.add_parser("import-pack", help="bring a pack's drawings back into the project (e.g. the game's built-in)")
    p.add_argument("dir")
    p.add_argument("pack")
    p = sub.add_parser("import-aseprite", help="import an Aseprite sheet (tags S/SW/W/NW/N) into one animation")
    p.add_argument("dir")
    p.add_argument("key", help="FILE:anim, from `actions`")
    p.add_argument("sheet_json")
    p.add_argument("--anchor", help="x,y of the actor's point in a cel (else a slice named 'anchor')")
    a = ap.parse_args(argv)

    try:
        if a.cmd == "new":
            disc = Disc(a.disc)
            pal = game.palette_of(disc, game.KAILI_FILE, game.KAILI_TABLE)
            Project.create(a.dir, a.name, disc.path, pal, author=a.author,
                           mod_id=a.mod_id, flags=TARGETS[a.target][1])
            print(f"{a.dir}: a new project. `dw3-sprite-kit serve {a.dir}` opens it.")
            return 0
        if a.cmd == "serve":
            from .server import serve
            serve(a.dir, a.port, not a.no_browser)
            return 0
        if a.cmd == "mcp":
            from .mcp_server import run
            run(a.dir)
            return 0
        svc = Service(a.dir)
        if a.cmd == "actions":
            for x in svc.actions():
                dirs = " ".join(f"{game.SLOTS[s]} {x['drawn'][s]}/{x['steps'][s]}" for s in range(5))
                print(f"{x['key']:8} {x['name']:32} {dirs}")
        elif a.cmd == "check":
            r = svc.check()
            for c in r:
                print(f"{c['level']}: {c['where']}: {c['message']}")
            print("nothing to fix" if not r else f"{sum(c['level'] == 'error' for c in r)} errors")
            return 1 if any(c["level"] == "error" for c in r) else 0
        elif a.cmd in ("build", "install"):
            b = svc.build() if a.cmd == "build" else svc.install()
            print("\n".join(b["report"]))
            print(f"data mod: {b['dir']}" + (f"\ninstalled: {b['installed']}" if "installed" in b else ""))
        elif a.cmd == "preview":
            Path(a.out).write_bytes(svc.preview_png(a.key, a.slot))
            print(a.out)
        elif a.cmd == "import-dw3-sprites":
            print("\n".join(svc.import_dw3_sprites(a.export)))
        elif a.cmd == "import-pack":
            print("\n".join(svc.import_pack(a.pack)))
        elif a.cmd == "import-aseprite":
            anchor = tuple(int(v) for v in a.anchor.split(",")) if a.anchor else None
            print("\n".join(svc.import_aseprite(a.key, a.sheet_json, anchor)))
    except (DiscError, ValueError, FileNotFoundError, FileExistsError) as e:
        print(f"dw3-sprite-kit: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
