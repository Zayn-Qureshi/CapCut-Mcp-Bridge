"""Deep round-trip check: every key the MCP wrote (on segments and the materials they point to)
must still have the same value after CapCut opens and re-saves the project. Keys CapCut adds are ignored."""
import json


def _diff(a, b, path, out, tol=1e-4):
    if isinstance(a, dict):
        if not isinstance(b, dict):
            out.append((path, a, b)); return
        for k, v in a.items():
            if k not in b:
                out.append((f"{path}.{k}", v, "<missing>"))
            else:
                _diff(v, b[k], f"{path}.{k}", out, tol)
    elif isinstance(a, list):
        if not isinstance(b, list) or len(a) != len(b):
            out.append((path, a, b)); return
        for i, (x, y) in enumerate(zip(a, b)):
            _diff(x, y, f"{path}[{i}]", out, tol)
    elif isinstance(a, float) or isinstance(b, float):
        try:
            if abs(float(a) - float(b)) > tol: out.append((path, a, b))
        except (TypeError, ValueError):
            out.append((path, a, b))
    elif isinstance(a, str) and a.startswith("{") and isinstance(b, str):
        try:  # JSON inside a string (text content)
            _diff(json.loads(a), json.loads(b), path + "<json>", out, tol)
        except ValueError:
            if a != b: out.append((path, a, b))
    elif a != b:
        out.append((path, a, b))


def verify_roundtrip(before: dict, after: dict) -> list:
    out = []
    mats_b = {m["id"]: (k, m) for k, l in before["materials"].items() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m}
    mats_a = {m["id"]: (k, m) for k, l in after["materials"].items() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m}
    segs_a = {s["id"]: s for t in after["tracks"] for s in t["segments"]}
    for t in before["tracks"]:
        for s in t["segments"]:
            sid = s["id"][:8]
            if s["id"] not in segs_a:
                out.append((f"seg {sid}", "present", "<missing>")); continue
            _diff(s, segs_a[s["id"]], f"seg {sid}", out)
            for mid in [s.get("material_id")] + list(s.get("extra_material_refs", [])):
                if mid in mats_b:
                    kind = mats_b[mid][0]
                    if mid not in mats_a:
                        out.append((f"seg {sid} {kind} {mid[:8]}", "present", "<missing>"))
                    else:
                        _diff(mats_b[mid][1], mats_a[mid][1], f"seg {sid} {kind}", out)
    return out


if __name__ == "__main__":
    import sys
    b, a = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:3])
    d = verify_roundtrip(b, a)
    for path, x, y in d[:60]:
        print(f"{path}: {str(x)[:90]!s}  ->  {str(y)[:90]!s}")
    print(f"{len(d)} differences")
