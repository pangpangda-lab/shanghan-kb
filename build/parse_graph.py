#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
病机图转录 md -> json
用法: python3 _build/parse_graph.py 02_数据/bingjitu_C.md 02_数据/bingjitu_C.json
"""
import json
import re
import sys


def parse_tree(text):
    """缩进列表 -> 嵌套树；markdown 表格块整体作为一个节点"""
    if not text:
        return []
    lines = [l for l in text.split("\n") if l.strip()]
    root = []
    stack = [(-1, root)]
    i = 0
    while i < len(lines):
        ln = lines[i]
        indent = len(ln) - len(ln.lstrip(" "))
        t = ln.strip()

        # markdown 表格：连续以 | 开头的行合成一块
        if t.startswith("|"):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i].strip())
                i += 1
            node = {"t": "\n".join(block), "c": [], "k": "mdtable"}
            while stack and stack[-1][0] >= indent:
                stack.pop()
            stack[-1][1].append(node)
            continue

        t = re.sub(r"^[-*]\s*", "", t)
        node = {"t": t, "c": []}
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack[-1][1].append(node)
        stack.append((indent, node["c"]))
        i += 1
    return root


def parse_md(path):
    txt = open(path, encoding="utf-8").read()
    parts = re.split(r"\n##\s+p(\d{3})\s*", "\n" + txt)
    out = []
    for i in range(1, len(parts) - 1, 2):
        page = int(parts[i])
        lines = parts[i + 1].split("\n")
        rec = {
            "page": page, "title": lines[0].strip(), "type": "", "struct": "",
            "tree": [], "yw": "", "que": "", "note": "",
        }
        cur, buf = None, []
        for ln in lines[1:]:
            m = re.match(r"^\*\*(图型|结构|原文|缺字|备注)\*\*[：:]\s*(.*)$", ln)
            if m:
                if cur:
                    rec[cur] = "\n".join(buf).strip()
                cur = {"图型": "type", "结构": "struct", "原文": "yw",
                       "缺字": "que", "备注": "note"}[m.group(1)]
                buf = [m.group(2)]
            elif cur:
                buf.append(ln)
        if cur:
            rec[cur] = "\n".join(buf).strip()
        rec["tree"] = parse_tree(rec["struct"])
        out.append(rec)
    return out


if __name__ == "__main__":
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else src.replace(".md", ".json")
    recs = parse_md(src)
    json.dump(recs, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ntbl = sum(1 for r in recs if any(x.get("k") == "mdtable" for x in r["tree"]))
    print(f"{len(recs)} 页 -> {dst}；含表格块 {ntbl} 页")
