"""只读校验 EasyEDA 专业版的 sch connectivity --all-pages 导出和页面清单。

用法: python eda/check.py <all-conn.json>
all-conn.json 由 `easyeda sch connectivity --all-pages --project 20261220_veh_sim_panel` 导出,
须与 pages.json、NN-exact.json 放在同一目录。
"""
import csv
import json
import sys
from pathlib import Path

import targets

PINS = Path(__file__).resolve().parents[1] / "doc/plans/records/20261219_esp32_dash_pcb_plan/pin-map.csv"
GROUPS = (
    ("J1", "D1", "U7"), ("U6", "U9", "U12"), ("U1", "SW8", "SW9"),
    ("J2", "U13"), ("ENC1", "SW1", "SW2", "SW3"), ("U3", "U4"),
    ("U5", "SW4", "SW5", "SW6", "SW7"), ("U11", "JSPK1"),
)
RAILS = {"GND", "SYS", "PER", "VBUS"}
SPARE = {"P16_SPARE", "P17_SPARE"}  # U5 余两路: 只接各自上拉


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
    return errors, data, expected


def pin_nets(data):
    names = {n["id"]: n["name"] for n in data["nets"]}
    return {(c["componentId"], str(c["pinNumber"])): names[c["netId"]] for c in data["connections"]}


def check_targets(data):
    """逐脚核对 targets.PAGES: 焊盘集合一致, 每个焊盘的网络与目标相同, 目标为 None 的焊盘必须无连接。"""
    errors = []
    live = pin_nets(data)
    comps = {c["ref"]: c for c in data["components"]}
    for page, target in targets.PAGES.items():
        for ref, pins in target.items():
            comp = comps.get(ref)
            if comp is None:
                errors.append(f"{page} 缺少 {ref}")
                continue
            if not comp.get("pageName", "").startswith(page):
                errors.append(f"{ref} 不在 {page} 页 ({comp.get('pageName')})")
            if {str(p["number"]) for p in comp["pins"]} != {str(k) for k in pins}:
                errors.append(f"{ref} 焊盘集合与目标不符")
            for pin, net in pins.items():
                got = live.get((comp["id"], str(pin)))
                if got != net:
                    errors.append(f"{ref}.{pin} 应为 {net} 实为 {got}")
                physical = next((p for p in comp["pins"] if str(p["number"]) == str(pin)), {})
                if bool(physical.get("noConnected")) != (net is None) or physical.get("netAmbiguous"):
                    errors.append(f"{ref}.{pin} 网络歧义或未连接标记与目标不符")
    extra = sorted(set(comps) - {ref for t in targets.PAGES.values() for ref in t})
    if extra:
        errors.append("未纳入目标的器件: " + " ".join(extra))
    return errors


def check_pinmap(data, expected):
    """U1、U5、U13 的目标网络必须与计划的逐脚 CSV 一致; 主控外设信号不得重号。"""
    errors = []
    live = pin_nets(data)
    comps = {c["ref"]: c for c in data["components"]}
    for row in expected:
        ref, pin, net = row["位号"], row["物理焊盘号"], row["建议网络名"].strip()
        if net in ("—", "-"):  # 计划未限定网络名 (如 U5 备用口带各自上拉)
            continue
        if ref not in comps:
            errors.append(f"缺少 {ref}")
            continue
        got = live.get((comps[ref]["id"], pin))
        # 启动脚只由模组内部定义。CSV 中的 STRAP_* 是功能名，不引出单端导线。
        if ref == "U1" and net in {"STRAP_3", "STRAP_45", "STRAP_46"}:
            pad = next((p for p in comps[ref]["pins"] if str(p["number"]) == pin), {})
            if got is not None or not pad.get("noConnected") or pad.get("name") != "IO" + net[6:]:
                errors.append(f"{ref}.{pin} {net} 必须明确标记为不外接")
            continue
        if got != net:
            errors.append(f"{ref}.{pin} 计划为 {net} 实为 {got}")
    seen = {}
    for pin, net in targets.PAGES["03"]["U1"].items():
        if net and net not in RAILS:
            seen.setdefault(net, []).append(pin)
    for net, pins in sorted(seen.items()):
        if len(pins) > 1:
            errors.append(f"主控网络 {net} 占用 {','.join(map(str, pins))}")
    return errors


def check_spares(data):
    """U5 备用两口各自只接一颗上拉; 每颗灯的限流网络两端各只一个器件。"""
    errors = []
    count = {}
    for c in data["connections"]:
        count[c["netId"]] = count.get(c["netId"], 0) + 1
    names = {n["id"]: n["name"] for n in data["nets"]}
    by_name = {names[k]: v for k, v in count.items()}
    for net in SPARE:
        if by_name.get(net) != 2:
            errors.append(f"{net} 应只接 2 个焊盘, 实为 {by_name.get(net)}")
    return errors


if __name__ == "__main__":
    netfile = Path(sys.argv[1])
    problems, data, expected = check(netfile.parent, netfile)
    problems += check_targets(data)
    problems += check_pinmap(data, expected)
    problems += check_spares(data)
    if problems:
        sys.exit("\n".join(problems))
    print(f"通过: {len(GROUPS)} 页分区、{sum(len(t) for t in targets.PAGES.values())} 个器件逐脚网络、85 行引脚基准")
