#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
伤寒检索库构建脚本
读取 tree_structure.json + fangji_*.json，合并后注入模板，输出 index.html
用法: python3 build/build.py
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
TPL = os.path.join(ROOT, "build", "index.template.html")
OUT = os.path.join(ROOT, "index.html")

# 方名别名：教材名 -> 页面节点名（去掉“证”后的部分）
ALIAS = {
    "桂枝加芍藥生姜各一兩人參三兩新加湯": "桂枝新加湯",
    "桂枝加芍药生姜各一两人参三两新加汤": "桂枝新加汤",
    "茯苓桂枝白朮甘草湯": "苓桂朮甘湯",
    "茯苓桂枝白术甘草汤": "苓桂术甘汤",
    "茯苓桂枝甘草大棗湯": "苓桂甘棗湯",
    "茯苓桂枝甘草大枣汤": "苓桂甘枣汤",
    "麻杏甘石汤": "麻黄杏仁甘草石膏汤",
    "麻黄杏仁甘草石膏汤": "麻杏甘石汤",
    "葛根芩连汤": "葛根黄芩黄连汤",
    "葛根黄芩黄连汤": "葛根芩连汤",
    "去桂加白术汤": "白术附子汤",
    "去桂加白朮湯": "白术附子湯",
    "白散": "三物白散",
    "三物小白散": "三物白散",
    "文蛤散": "文蛤散",
    "桂枝去芍藥加蜀漆牡蠣龍骨救逆湯": "桂枝去芍藥加蜀漆牡蠣龍骨救逆湯",
}

def norm(s):
    if not s:
        return ""
    s = s.strip()
    s = re.sub(r"證$", "", s)
    s = re.sub(r"证$", "", s)
    return s

def load_fangji():
    """加载所有 fangji_*.json，返回 name -> entry（先出现的优先）"""
    items = []
    for fn in sorted(os.listdir(DATA)):
        if fn.startswith("fangji_") and fn.endswith(".json"):
            with open(os.path.join(DATA, fn), encoding="utf-8") as f:
                arr = json.load(f)
            if not isinstance(arr, list):
                continue  # patch 等非条目数组文件跳过
            for x in arr:
                x["_src"] = fn
                items.append(x)
    return items

def build_index(items):
    idx = {}
    for x in items:
        k = norm(x.get("name"))
        if k and k not in idx:
            idx[k] = x
    return idx

def match(node_label, idx):
    """返回匹配的教材条目或 None"""
    base = norm(node_label)
    if not base:
        return None
    if base in idx:
        return idx[base]
    # 别名反查：ALIAS 的 value 是节点名，key 是教材名
    for k, v in ALIAS.items():
        if norm(v) == base and k in idx:
            return idx[k]
    # 模糊：教材名包含节点名 或 反之，取最长公共匹配
    best = None
    best_len = 0
    for k, v in idx.items():
        if not k:
            continue
        # 只允许前缀关系，避免「甘草附子汤」被「芍药甘草附子汤」吞掉
        if k.startswith(base) or base.startswith(k):
            L = min(len(k), len(base))
            if L > best_len:
                best_len = L
                best = v
    if best is not None and best_len >= 3:
        return best
    return None

def merge(node, idx, stats):
    # 自带完整 detail 的病篇节点（pian_*.json）不参与 fangji 匹配，避免被同名太阳篇条目覆盖
    if node.get("_lk"):
        return
    if node.get("type") == "zheng":
        lbl = node.get("label", "")
        # 禁例/鉴别类节点不是方剂本身，不套用方剂条目
        f = None if ("禁例" in lbl or "鉴别" in lbl) else match(lbl, idx)
        if f:
            stats["matched"].append((node["label"], f.get("name"), f.get("_src")))
            d = node.setdefault("detail", {})
            if f.get("yuanwen"):    d["yw"] = f["yuanwen"]
            if f.get("composition"):d["fy"] = f["composition"]
            if f.get("preparation"):d["prep"] = f["preparation"]
            if f.get("bingji"):     d["bj"] = f["bingji"]
            if f.get("zhifa"):      d["zf"] = f["zhifa"]
            if f.get("zhuzheng"):   d["zz"] = f["zhuzheng"]
            if f.get("fangyi"):     d["fangyi"] = f["fangyi"]
            if f.get("linzheng"):   d["lin"] = f["linzheng"]
            if f.get("article_no"): node["no"] = f["article_no"]
            # 备注合并：教材 note 在前，原手写要点在后
            notes = []
            if f.get("note"): notes.append(f["note"])
            if d.get("nt"):   notes.append(d["nt"])
            if notes:         d["nt"] = "\n".join(notes)
            d["src"] = f.get("_src")
        else:
            stats["unmatched"].append(node.get("label"))
    for c in node.get("children", []) or []:
        merge(c, idx, stats)

def main():
    with open(os.path.join(DATA, "tree_structure.json"), encoding="utf-8") as f:
        tree = json.load(f)

    # 追加各病篇数据：pian_*.json 每份是一个 pian 节点（按文件名排序，幂等）
    tree.setdefault("children", [])
    # 病篇追加顺序：太阳(树本身) → 阳明 → 少阳，不依赖文件名排序
    PIAN_ORDER = {"ym": 1, "sy": 2, "ti": 3, "sn": 4}
    _pians = []
    for fn in sorted(os.listdir(DATA)):
        if fn.startswith("pian_") and fn.endswith(".json"):
            with open(os.path.join(DATA, fn), encoding="utf-8") as f:
                _p = json.load(f)
            _pians.append((PIAN_ORDER.get(_p.get("id"), 99), fn, _p))
    for _ord, fn, p in sorted(_pians, key=lambda x: (x[0], x[1])):
            pid = p.get("id")
            if pid and all(c.get("id") != pid for c in tree["children"]):
                def _lock(n):
                    n["_lk"] = True
                    for c in n.get("children") or []:
                        _lock(c)
                _lock(p)
                tree["children"].append(p)
                print("+ 追加病篇:", p.get("label"))

    items = load_fangji()
    idx = build_index(items)
    stats = {"matched": [], "unmatched": []}
    merge(tree, idx, stats)

    # ---- 病机图：按页码映射挂到节点 detail.g ----
    gpages = []
    for fn in sorted(os.listdir(DATA)):
        if re.fullmatch(r"bingjitu_[A-Z]\.json", fn):
            with open(os.path.join(DATA, fn), encoding="utf-8") as f:
                for g in json.load(f):
                    g["_src"] = fn
                    gpages.append(g)

    nmap = {}
    def collect(n):
        nmap[n["id"]] = n
        for c in n.get("children", []) or []:
            collect(c)
    collect(tree)

    ghooked = 0
    gorphan = []
    for g in gpages:
        if not g.get("nodes"):
            gorphan.append(g["page"])
            continue
        for nid in g["nodes"]:
            nd = nmap.get(nid)
            if not nd:
                gorphan.append(f'{g["page"]}→{nid}')
                continue
            d = nd.setdefault("detail", {})
            d.setdefault("g", []).append({
                "page": g["page"], "title": g["title"], "type": g["type"],
                "tree": g["tree"], "yw": g.get("yw", ""),
                "que": g.get("que", ""), "note": g.get("note", ""),
            })
            ghooked += 1
    for nid in nmap:
        gs = nmap[nid].get("detail", {}).get("g")
        if gs:
            gs.sort(key=lambda x: x["page"])

    with open(os.path.join(DATA, "duibiao.json"), encoding="utf-8") as f:
        tables = json.load(f)

    # 对比表第一列未直接出现、但实际参与的方证（同一方证的另一种称谓）
    TABLE_EXTRA = {
        "t1_1": ["桂枝汤证", "麻黄汤证"],
    }
    for t in tables:
        if t["id"] in TABLE_EXTRA:
            t["extra"] = TABLE_EXTRA[t["id"]]

    with open(TPL, encoding="utf-8") as f:
        tpl = f.read()

    payload = json.dumps(tree, ensure_ascii=False, separators=(",", ":"))
    tpayload = json.dumps(tables, ensure_ascii=False, separators=(",", ":"))
    for _p in (payload, tpayload):
        if "</script" in _p.lower():
            print("!! JSON 中含 </script，需转义", file=sys.stderr)

    html = tpl.replace("__TREE_JSON__", payload).replace("__TABLES_JSON__", tpayload)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)

    print("病篇:", "、".join(c.get("label","") for c in tree.get("children",[])))

    # 统计
    total = 0
    withdata = 0
    def count(n):
        nonlocal total, withdata
        if n.get("type") == "zheng":
            total += 1
            if n.get("detail"): withdata += 1
        for c in n.get("children", []) or []:
            count(c)
    count(tree)

    print(f"教材条目 {len(items)} 条，唯一方名 {len(idx)} 个")
    print(f"对比表 {len(tables)} 张，覆盖方证 {sum(len(t['rows']) for t in tables)} 条")
    print(f"病机图 {len(gpages)} 页，挂载 {ghooked} 页次，覆盖节点 {sum(1 for n in nmap.values() if n.get('detail', {}).get('g'))} 个")
    if gorphan:
        print(f"  未挂上的页码: {gorphan}")
    print(f"匹配成功 {len(stats['matched'])} / 未匹配 {len(stats['unmatched'])}")
    print(f"页面方证 {total} 个，有详情 {withdata} 个")
    print(f"输出 {OUT}  {len(html)} 字节")
    print("\n匹配明细：")
    for nl, fn, src in stats["matched"]:
        flag = "" if norm(nl) == norm(fn) else "  ← 别名"
        print(f"  {nl} → {fn}{flag}")
    if stats["unmatched"]:
        print("\n未匹配到教材条目的方证（保留手写内容）：")
        for x in stats["unmatched"]:
            print("  -", x)

if __name__ == "__main__":
    main()
