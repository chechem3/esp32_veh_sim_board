"""Recheck saved EDA data. Coordinates and line widths in the PCB dump are mil."""
import csv
import math
from pathlib import Path

import check
import targets

BASE = Path(__file__).resolve().parent / "20261220_veh_sim_panel"
V = BASE / "verification"
MM = 0.0254


def distance(x, y, segment):
    """Shortest distance from a point to the finite line segment."""
    a, b, c, d = segment
    dx, dy = c - a, d - b
    t = ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy or 1)
    t = min(1, max(0, t))
    return math.hypot(x - a - dx*t, y - b - dy*t)


def edges(points):
    return [(*a, *b) for a, b in zip(points, points[1:] + points[:1])]


def against_convex(x, y, poly):
    values = [(c-a)*(y-b) - (d-b)*(x-a) for a, b, c, d in edges(poly)]
    if min(values) >= 0 or max(values) <= 0:
        return 0.0
    return min(distance(x, y, line) for line in edges(poly))


def track_gap(line, poly):
    a, b, c, d = segment = [line[k] for k in ("startX", "startY", "endX", "endY")]
    for x, y, u, v in edges(poly):
        if (((c-a)*(y-b)-(d-b)*(x-a)) * ((c-a)*(v-b)-(d-b)*(u-a)) < 0 and
                ((u-x)*(b-y)-(v-y)*(a-x)) * ((u-x)*(d-y)-(v-y)*(c-x)) < 0):
            return -line["lineWidth"]/2
    dist = min(against_convex(a, b, poly), against_convex(c, d, poly),
               *(distance(x, y, segment) for x, y in poly))
    return dist - line["lineWidth"]/2


def path(data):
    numbers = [v for v in data if isinstance(v, (int, float))]
    assert len(numbers) % 2 == 0 and set(v for v in data if isinstance(v, str)) == {"L"}
    pts = list(zip(numbers[0::2], numbers[1::2]))
    return pts[:-1] if pts[0] == pts[-1] else pts


def check_geometry(parts, cu):
    lines, vias = cu["lines"], cu["vias"]
    ep = next(p for p in parts["U6"]["pads"] if p["padNumber"] == "17")
    assert ep["shape"][0] == "POLYGON" and ep["net"] == "GND" and ep["layer"] == 2
    poly = path(ep["shape"][1])
    assert len(poly) == 5
    clearance = min([track_gap(t, poly) for t in lines if t["layer"] == 2 and t["net"] != "GND"]
                    + [against_convex(v["x"], v["y"], poly) - v["diameter"]/2
                       for v in vias if v["net"] != "GND"])
    print(f"U6.17 到异网走线/过孔最小间距 {clearance*MM:.3f} mm")
    assert clearance > 0

    holes = []
    for f in cu["fills"]:
        assert f["layer"] == 12
        pts = path(f["source"])
        x, y = [(min(c) + max(c))/2 for c in zip(*pts)]
        r = max(math.hypot(a-x, b-y) for a, b in pts)
        holes.append((x, y, r))
    assert len(holes) == 12
    for x, y, diameter in ([(i, j, 3.2) for i in (6, 214) for j in (6, 106)]
                           + [(i, j, 3) for i in (64.74, 155.26) for j in (23, 74.26)]
                           + [(i, 74, 1.7) for i in (172.92, 183.08, 194.92, 205.08)]):
        assert any(max(abs(a*MM-x), abs(112-b*MM-y), abs(2*r*MM-diameter)) < 0.01
                   for a, b, r in holes), (x, y, diameter)

    # Assumptions for library drill locations the CLI explicitly cannot transform.
    assumed = [(x/MM, (112-6.503)/MM, 0.3375/MM) for x in (52.11, 57.89)]
    for n in range(3, 8):
        s = parts[f"SW{n}"]
        assert s["rotation"] % 360 == 0
        assumed.extend((s["x"], s["y"]+a/MM, 0.915/MM) for a in (-4.5, 4.5))
    def gaps(hs, net=None):
        for x, y, r in hs:
            for t in lines:
                if not net or t["net"] == net:
                    segment = [t[k] for k in ("startX", "startY", "endX", "endY")]
                    yield distance(x, y, segment) - r - t["lineWidth"]/2
            for v in vias:
                if not net or v["net"] == net:
                    yield math.hypot(v["x"]-x, v["y"]-y) - r - v["diameter"]/2
    for label, locations in (("板上开孔", holes), ("封装孔假设", assumed)):
        value = min(gaps(locations))
        print(f"{label}到线/过孔最小间距 {value*MM:.3f} mm")
        assert value > 0
    print(f"SDA 至屏左上孔间距 {min(gaps([min(holes, key=lambda h: abs(h[0]*MM-64.74)+abs(h[1]*MM-89))], 'I2C_SDA'))*MM:.3f} mm")
    for key in ("SW1", "SW2"):
        pads = sorted(parts[key]["pads"], key=lambda p: p["padNumber"])
        assert all(p["holeGeometry"]["kind"] == "SLOT" and p["metallization"] for p in pads)
        assert abs(math.hypot(pads[2]["x"]-pads[0]["x"], pads[2]["y"]-pads[0]["y"])*MM - 9.4) < 0.01
    j2 = {p["padNumber"]:p["y"] for p in parts["J2"]["pads"]}
    assert abs(abs(j2["10"] - j2["1"])*MM - 22.86) < 0.01


def check_via_alerts(parts, cu):
    # Drill disk vs. pad copper only. Mask expansion and paste openings are not in the dump.
    vias = {i["primitiveId"]: i for i in cu["vias"]}
    hits, external = [], []
    for finding in check.read(V/"pcb-check.json")["findings"]:
        if finding["type"] != "via-in-pad":
            continue
        ref = finding["designator"]
        via = vias[finding["primitives"][0]]
        x, y = via["x"], via["y"]
        margin = math.inf
        for p in parts[ref]["pads"]:
            dx, dy = abs(x-p["x"]), abs(y-p["y"])
            a, b = p["width"]/2, p["height"]/2
            # Bounding rectangles conservatively include rounded ends.
            gap = math.hypot(max(dx-a, 0), max(dy-b, 0))
            if p["shape"][0] == "POLYGON":
                gap = against_convex(x, y, path(p["shape"][1]))
            margin = min(margin, gap - via["holeDiameter"]/2)
        if margin <= 0:
            hits.append(ref)
        else:
            external.append(margin*MM)
    print("钻孔进入焊盘", hits, "其余", len(external), "最近", round(min(external), 3), "mm")
    assert sorted(hits) == sorted(["U1"]*9 + ["U6", "U11"]) and len(external) == 8


def check_examples():
    # A10 exercises just the monotonicity and span criteria, not the bench tests.
    def distinct(samples):
        return (len(samples) == 9 and abs(samples[-1]-samples[0]) >= 0.5
                and all((b-a)*(samples[-1]-samples[0]) > 0 for a,b in zip(samples, samples[1:])))
    assert distinct([1.6 - i*0.08 for i in range(9)])
    assert not distinct([1.6 + min(i, 4)*0.15 for i in range(9)])
    print("A10 合成反例通过，半程饱和样例判为 FAIL")


def main():
    assert __debug__, "Run without -O"
    pcb = check.read(V/"board.json")
    parts = {c["designator"]: c for c in pcb["components"]}
    sch = check.read(V/"connectivity.json")
    assert sch["projectId"] == pcb["capture"]["projectUuid"]
    expected = {k: {str(pin): net or "" for pin, net in pins.items()}
                for group in targets.PAGES.values() for k, pins in group.items()}
    assert set(parts) == set(expected) == {c["ref"] for c in sch["components"]}
    for component in sch["components"]:
        ref = component["ref"]
        p = parts[ref]
        if component.get("uniqueId"):
            assert component["uniqueId"] == p["uniqueId"], ref
        assert set(expected[ref]) == {pad["padNumber"] for pad in p["pads"]}, ref
        for pad in p["pads"]:
            assert pad["net"] == expected[ref][pad["padNumber"]], (ref, pad["padNumber"])
    with (BASE/"BOM.csv").open(encoding="utf-8-sig") as fp:
        bom = list(csv.DictReader(fp))
    assert sorted(ref for row in bom for ref in row["Designator"].split(",")) == sorted(parts)
    assert all(len(row["Designator"].split(",")) == int(row["Quantity"]) for row in bom)
    for n in range(1, 9):
        assert check.read(V/f"s-{n:02}-check.json")["result"]["passed"]
    assert check.read(V/"sch-drc.json")["result"]["nativePassed"]
    drc = check.read(V/"pcb-drc.json")
    assert drc["context"]["documentUuid"] == pcb["capture"]["documentUuid"]
    assert drc["passed"] and drc["total"] == 0
    extra = check.read(V/"pcb-check.json")["summary"]
    assert extra["errors"] == extra["silkOverPad"] == extra["silkOffBoard"] == 0
    pairs = check.read(V/"nets.json")["result"]["differentialPairs"]
    assert len(pairs) == 3 and max(p["skew"] for p in pairs) <= 10
    assert pcb["copperLayers"] == 4 and len(pcb["copper"]["poured"]) == 7
    print(len(parts), "件", sum(len(c["pads"]) for c in parts.values()), "个焊盘", len(bom), "行 BOM")
    check_geometry(parts, pcb["copper"])
    check_via_alerts(parts, pcb["copper"])
    check_examples()
    print("需复核", pcb["partial"], extra["warnings"], "条辅助警告")


if __name__ == "__main__":
    main()
