"""A picture of what the game will show with a pack: each drawn direction a row, each step a cell, every frame where
the game puts it relative to the actor's point (the red mark). Read from the pack through simulate.py."""
import io

from PIL import Image, ImageDraw

from . import build, game, pfile, simulate

CW, CH, PX, PY = 56, 72, 28, 60  # a cell in screen pixels; the actor's point in it
BG, BG_GAME, MARK = (40, 40, 48), (64, 52, 52), (255, 80, 80)


def rgb(c):
    return pfile.rgb(c)


def rows(disc, pack, key=None, slot=None):
    """[(label, [step])] of the directions the pack draws (or the one asked for)."""
    _, records = build.read_pack(pack)
    out = []
    for fid in game.HERO_FILES:
        if key is None and not any(r["file"] == fid for r in records):
            continue
        ap = simulate.Applied(disc, fid, records)
        for anim in ap.anims:
            k = game.key(fid, anim)
            if key is not None and k != key:
                continue
            for s in range(5):
                if slot is not None and s != slot:
                    continue
                steps = ap.steps(anim, s)
                if key is None and not any(st["drawn"] for st in steps):
                    continue
                out.append((f"{k} {game.ANIM_NAMES.get((fid, anim), '')} {game.SLOTS[s]}", steps))
    return out


def render(disc, pack, key=None, slot=None, scale=3):
    """PNG bytes. A step the pack leaves to the game sits on a reddish cell."""
    rs = rows(disc, pack, key, slot)
    if not rs:
        rs = [("nothing drawn", [])]
    label_w = 0 if key is not None else 150
    w = label_w + max(1, max(len(r) for _, r in rs)) * CW * scale
    im = Image.new("RGB", (w, len(rs) * CH * scale), BG)
    dr = ImageDraw.Draw(im)
    for r, (label, steps) in enumerate(rs):
        if label_w:
            dr.text((4, r * CH * scale + 4), label, fill=(220, 220, 220))
        for i, st in enumerate(steps):
            x0, y0 = label_w + i * CW * scale, r * CH * scale
            if not st["drawn"]:
                dr.rectangle((x0, y0, x0 + CW * scale - 1, y0 + CH * scale - 1), fill=BG_GAME)
            for (x, y), c in simulate.screen(st).items():
                X, Y = PX + x, PY + y
                if 0 <= X < CW and 0 <= Y < CH:
                    dr.rectangle((x0 + X * scale, y0 + Y * scale, x0 + X * scale + scale - 1,
                                  y0 + Y * scale + scale - 1), fill=rgb(c))
            dr.rectangle((x0 + (PX - 1) * scale, y0 + PY * scale, x0 + (PX + 2) * scale - 1, y0 + PY * scale),
                         fill=MARK)
            dr.line((x0, y0, x0, y0 + CH * scale - 1), fill=(30, 30, 36))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()
