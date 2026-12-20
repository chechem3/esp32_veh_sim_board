"""只读校验 EasyEDA 专业版的 sch connectivity --all-pages 导出和页面清单。"""
import csv
import json
import sys
from pathlib import Path

PINS = Path(__file__).resolve().parents[1] / "doc/plans/records/20261219_esp32_dash_pcb_plan/pin-map.csv"
GROUPS = (
    ("J1", "D1", "U7"), ("U6", "U9", "U12"), ("U1", "SW8", "SW9"),
    ("J2", "U13"), ("ENC1", "SW1", "SW2", "SW3"), ("U3", "U4"),
    ("U5", "SW4", "SW5", "SW6", "SW7"), ("U11", "JSPK1"),
)

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def check(root, netfile):
    docs = read(root / "pages.json")["documents"]
    pages = {d["name"][:2]: d for d in docs if d["type"] == "schematic"}
    data = read(netfile)
    errors = []
    parts = {c["ref"]: c for c in data["components"]}
    if len(parts) != len(data["components"]):
        errors.append("位号重复")
    for i, group in enumerate(GROUPS, 1):
        key = f"{i:02}"
        page = pages[key]
        sheet = read(root / f"{key}-exact.json")["result"]["sheet"]
        if sheet["innerBBox"] != dict(minX=10, minY=10, maxX=1160, maxY=815):
            errors.append(f"{key} 图框")
        for ref in group:
            if ref not in parts:
                errors.append(f"{key} 缺少 {ref}")
            elif parts[ref]["pageId"] != page["uuid"]:
                errors.append(f"{ref} 所属页错误")
    with PINS.open(encoding="utf-8-sig") as f:
        expected = list(csv.DictReader(f))
    if len(expected) != 85:
        errors.append("引脚基准不完整")
    for ref, total in (("U1", 41), ("U5", 24), ("U13", 20)):
        if ref in parts and len(parts[ref]["pins"]) != total:
            errors.append(f"{ref} 引脚数应为 {total}")
    return errors

if __name__ == "__main__":
    netfile = Path(sys.argv[1])
    problems = check(netfile.parent, netfile)
    if problems:
        sys.exit("\n".join(problems))
    print("功能分区与核心器件数量检查通过")
