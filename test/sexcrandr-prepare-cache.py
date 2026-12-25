"""The scene preparation's component cache (deploy/sexcrandr prepare.py): its key follows the parts, not the routing.

Run with python3 test/sexcrandr-prepare-cache.py (a Python with numpy, as scene preparation needs). No KiCad is run.
"""
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "deploy" / "sexcrandr"))
from kicad_mcp import sexpr  # noqa: E402
from kicad_mcp.sexcrandr import prepare  # noqa: E402

BOARD = """(kicad_pcb
\t(version 20261031)
\t(general (thickness 1.6))
\t(setup (stackup (layer "F.Cu" (type "copper") (thickness 0.035))))
\t(footprint "R_0603" (layer "F.Cu") (at 10 20 90)
\t\t(property "Reference" "R1")
\t\t(model "${KIPRJMOD}/r.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))
\t(zone (net 1) (layer "F.Cu") (min_thickness 0.25))
)
"""


def key(board: str, root: Path, cli: Path, dnp: bool = False) -> str:
    pcb = root / "b.kicad_pcb"
    pcb.write_text(board)
    return prepare._components_key(sexpr.parse(board), pcb, str(cli), dnp)


def main() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        cli = root / "kicad-cli"
        cli.write_text("#!/bin/sh\n")
        (root / "r.step").write_text("ISO-10303-21;")
        base = key(BOARD, root, cli)
        assert key(BOARD.replace("(min_thickness 0.25)", "(min_thickness 0.3)"), root, cli) == base, "a zone edit keeps the parts"
        assert key(BOARD.replace("(at 10 20 90)", "(at 11 20 90)"), root, cli) != base, "a moved part is exported again"
        assert key(BOARD.replace("(thickness 1.6)", "(thickness 2.4)"), root, cli) != base, "the board's thickness places the parts"
        assert key(BOARD, root, cli, dnp=True) != base, "DNP parts in or out"
        (root / "r.step").write_text("ISO-10303-21; changed")
        assert key(BOARD, root, cli) != base, "a changed model is exported again"
        (root / "r.step").write_text("ISO-10303-21;")
        os.utime(cli, ns=(0, 0))
        assert key(BOARD, root, cli) != base, "another KiCad exports again"

        cache = root / "cache"
        glb = root / "x.glb"
        glb.write_bytes(b"glTF" + b"\0" * 16)
        assert prepare._cache_get(cache, "raw-a") is None
        prepare._cache_put(cache, "raw-a", glb, {"wrl_safe": True}, "raw")
        hit = prepare._cache_get(cache, "raw-a")
        assert hit and hit[1] == {"wrl_safe": True} and hit[0].read_bytes() == glb.read_bytes()
        (cache / "raw-bad.glb").write_bytes(b"nope")
        (cache / "raw-bad.json").write_text("{}")
        assert prepare._cache_get(cache, "raw-bad") is None, "a file that is not a GLB is never served"
        (cache / "raw-bad.glb").unlink()
        (cache / "raw-bad.json").unlink()
        prepare._cache_put(cache, "asm-a", glb, {"upgraded_mats": 1}, "asm")
        for i in range(prepare.COMPONENTS_CACHE_KEEP + 2):
            time.sleep(0.01)
            prepare._cache_put(cache, f"raw-n{i}", glb, {"wrl_safe": False}, "raw")
        raws = sorted(p.name for p in cache.glob("raw-*.glb"))
        assert len(raws) == prepare.COMPONENTS_CACHE_KEEP and "raw-a.glb" not in raws, raws
        assert (cache / "asm-a.glb").is_file(), "pruning one kind keeps the other"
        assert not list(cache.glob(".*.tmp")), "no temporary file is left"
    print("sexcrandr-prepare-cache: ok")


if __name__ == "__main__":
    main()
