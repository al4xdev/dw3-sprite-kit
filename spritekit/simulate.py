"""A pack applied to the disc's files the way the game applies it (sprite_packs.c), on a model of frames and scripts
instead of bytes: what the game will show, step by step. The preview and the tests read packs through it, so they
check the pack itself, not the project it came from. (Girls Power's head swap, under the pack, is not modelled: a
step the pack does not draw shows the disc's frame.)"""
from . import game, pfile
from .build import REC_ENTRY, REC_NEW, REC_PAINT


class Applied:
    def __init__(self, disc, fid, records):
        d = disc.read(fid)
        self.fid, self.n = fid, pfile.count(d)
        self.anims = dict(pfile.anims(d, game.HERO_FILES[fid][1]))
        self.scripts = {s: pfile.script(d, s) for sc in self.anims.values() for s in set(sc)}
        self.frames = {}
        for steps in self.scripts.values():
            for t, f, _, _ in steps:
                if t > 0 and f not in self.frames and pfile.is_tim(d, f):
                    self.frames[f] = pfile.tim(d, f)
        self.drawn = set()  # (script, entry) an ENTRY record set
        mine = [r for r in records if r["file"] == fid]
        new = self.n
        for r in mine:
            if r["type"] == REC_NEW:
                self.frames[new] = (r["clut"], r["w"], r["h"], r["pixels"])
                new += 1
        for r in mine:
            if r["type"] == REC_PAINT and r["frame"] in self.frames:
                _, w, h, _ = self.frames[r["frame"]]
                if (w, h) == (r["w"], r["h"]):
                    self.frames[r["frame"]] = (r["clut"], w, h, r["pixels"])
            elif r["type"] == REC_ENTRY and r["script"] in self.scripts and r["frame"] in self.frames:
                steps = self.scripts[r["script"]]
                if r["entry"] < len(steps):
                    steps[r["entry"]] = (steps[r["entry"]][0], r["frame"], r["x"], r["y"])
                    self.drawn.add((r["script"], r["entry"]))

    def steps(self, anim, slot):
        """[{time, frame, x, y, w, h, clut, pixels, drawn}] of one animation and direction."""
        s = self.anims[anim][slot]
        out = []
        for e, (t, f, x, y) in enumerate(self.scripts[s]):
            if t <= 0:
                break
            clut, w, h, px = self.frames[f]
            out.append({"time": t, "frame": f, "x": x, "y": y, "w": w, "h": h, "clut": clut, "pixels": px,
                        "drawn": (s, e) in self.drawn})
        return out


def screen(step):
    """{(x, y): RGB555} of a step: its opaque pixels where the game draws them, from the actor's point."""
    out = {}
    w = step["w"]
    for i, v in enumerate(step["pixels"]):
        if v:
            out[(step["x"] + i % w, step["y"] + i // w)] = step["clut"][v]
    return out
