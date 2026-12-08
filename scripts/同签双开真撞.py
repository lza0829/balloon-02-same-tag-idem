#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scripts/同签双开真撞.py

同签双开真线程对撞驱动（对应 test_同签二胀红 的并发面）。

三轮真撞：
  A. 全新签上 5 个线程各持一把新请求键同时首胀 —— 恰好一个成，其余整拒
     `幂胀·同签双成`；
  B. 已由 same_tag_ok 备好一张未废令的签甲上，4 个线程持新键同时二胀 ——
     全部整拒，活令恒为一张；
  C. 全新签上 4 个线程持同一把请求键同时首胀 —— 一个发证，其余同键回绑，
     四条应答指向同一证号。

所有开胀走 app.modules.同签幂等胀.same_tag_gate.同签开胀，写事务
BEGIN IMMEDIATE 串行化。任何一轮出现双成（活令 >= 2）即退出码 1。

用法：
    python scripts/同签双开真撞.py [--数据目录 DIR] [--keep]
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import threading
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
sys.path.insert(0, str(BACKEND))


def _准备环境(数据目录: str | None, keep: bool) -> Path:
    if 数据目录:
        d = Path(数据目录)
        d.mkdir(parents=True, exist_ok=True)
    else:
        d = Path(tempfile.mkdtemp(prefix="balloon-真撞-"))
    os.environ["数据目录"] = str(d)
    os.environ.setdefault("预置目录", str(REPO / "fixtures"))
    if keep:
        print(f"[环境] 数据目录保留：{d}")
    return d


def _跑一轮(签号: str, 线程数: int, 键前缀: str, 同一键: str | None = None):
    from app.modules.同签幂等胀.same_tag_gate import 同签开胀

    barrier = threading.Barrier(线程数)
    结果: list[tuple[int, dict]] = []
    锁 = threading.Lock()

    def worker(i: int):
        key = 同一键 or f"{键前缀}-{i}-{uuid.uuid4().hex[:6]}"
        barrier.wait()  # 尽量同时咬闸
        r = 同签开胀(签号, key)
        with 锁:
            结果.append((i, r))

    ts = [threading.Thread(target=worker, args=(i,), name=f"撞-{签号}-{i}") for i in range(线程数)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=60)
    return sorted(结果, key=lambda x: x[0])


def _读盘(签号: str):
    from app.modules.同签幂等胀.same_tag_gate import 读同签五格, 导出幂等证

    五 = 读同签五格(签号)
    导 = 导出幂等证(签号)
    return 五, 导


def main() -> int:
    ap = argparse.ArgumentParser(description="同签双开真撞驱动")
    ap.add_argument("--数据目录", default=None)
    ap.add_argument("--keep", action="store_true", help="保留临时数据目录")
    args = ap.parse_args()

    d = _准备环境(args.数据目录, args.keep or bool(args.数据目录))

    from app.seed import 初始化库
    初始化库()
    from app.modules.同签幂等胀.same_tag_gate import (
        same_tag_ok,
        确保囊签与仓,
        错码_同签双成,
    )

    失败: list[str] = []

    # —— 轮 A：全新签，异键首开真撞 ——
    签A = "签撞首"
    确保囊签与仓(签A, 机号="撞机甲", 名文="真撞首签")
    print(f"\n[轮A] {签A}：5 线程异键同时首胀")
    resA = _跑一轮(签A, 5, "键-A")
    for i, r in resA:
        print(f"  线程{i}: ok={r.get('ok')} 回绑={r.get('幂等回绑')} "
              f"错码={r.get('错码')} 令={r.get('令号')} 证={r.get('证号')}")
    成A = [r for _, r in resA if r.get("ok")]
    拒A = [r for _, r in resA if not r.get("ok")]
    五A, 导A = _读盘(签A)
    活A = 五A["五格"]["胀缩鼓活令张数"]["活令张数"]
    徽A = 五A["五格"]["囊眉首双成徽"]["徽亮"]
    print(f"  小结：成 {len(成A)}（新发 {sum(1 for r in 成A if not r.get('幂等回绑'))}，"
          f"回绑 {sum(1 for r in 成A if r.get('幂等回绑'))}），拒 {len(拒A)}，"
          f"盘上活令 {活A}，证行 {len(导A['行'])}，徽亮={徽A}")
    if len(成A) != 1 or any(r.get("错码") != 错码_同签双成 for r in 拒A):
        失败.append("轮A：必须恰好一成、其余全部 幂胀·同签双成")
    if 活A != 1 or len(导A["行"]) != 1 or 徽A:
        失败.append(f"轮A：双成成立或证数异常（活令={活A}, 证={len(导A['行'])}, 徽={徽A}）")

    # —— 轮 B：签甲已备未废正例，异键二胀真撞 ——
    局 = same_tag_ok(签号="签甲", 请求键="键-签甲-首胀")
    print(f"\n[轮B] 签甲：已备未废令 {局['令号']} / 证 {局['证号']}，4 线程异键同时二胀")
    resB = _跑一轮("签甲", 4, "键-B-二胀")
    for i, r in resB:
        print(f"  线程{i}: ok={r.get('ok')} 错码={r.get('错码')} err={r.get('err', '')[:60]}")
    拒B = [r for _, r in resB if not r.get("ok")]
    成B = [r for _, r in resB if r.get("ok")]
    五B, 导B = _读盘("签甲")
    活B = 五B["五格"]["胀缩鼓活令张数"]["活令张数"]
    证号B = [r["证号"] for r in 导B["行"]]
    print(f"  小结：成 {len(成B)}，拒 {len(拒B)}；盘上活令 {活B}，证号序列 {证号B}")
    if len(成B) != 0 or any(r.get("错码") != 错码_同签双成 for r in 拒B):
        失败.append("轮B：同签未废前的真撞二胀必须全部整拒 幂胀·同签双成")
    if 活B != 1 or 证号B != [局["证号"]]:
        失败.append(f"轮B：活令/证被真撞污染（活令={活B}, 证={证号B}）")

    # —— 轮 C：全新签，同键重撞 ——
    签C = "签撞键"
    确保囊签与仓(签C, 机号="撞机丙", 名文="同键撞签")
    同键 = "键-同键-真撞-001"
    print(f"\n[轮C] {签C}：4 线程同一请求键 {同键} 同时首胀")
    resC = _跑一轮(签C, 4, "键-C", 同一键=同键)
    for i, r in resC:
        print(f"  线程{i}: ok={r.get('ok')} 回绑={r.get('幂等回绑')} 证={r.get('证号')} 令={r.get('令号')}")
    成C = [r for _, r in resC if r.get("ok")]
    证号集 = {r.get("证号") for r in 成C}
    五C, 导C = _读盘(签C)
    活C = 五C["五格"]["胀缩鼓活令张数"]["活令张数"]
    print(f"  小结：成 {len(成C)}（新发 {sum(1 for r in 成C if not r.get('幂等回绑'))}，"
          f"回绑 {sum(1 for r in 成C if r.get('幂等回绑'))}），证号集 {证号集}，活令 {活C}")
    if len(成C) != 4 or len(证号集) != 1 or any(not r.get("幂等回绑") for r in 成C[1:]):
        # 第一个完成序列化的线程新发，其余必须回绑到同一证
        新发数 = sum(1 for r in 成C if not r.get("幂等回绑"))
        if 新发数 != 1 or len(证号集) != 1:
            失败.append(f"轮C：同键撞应恰有一个新发、其余回绑同一证（新发={新发数}, 证集={证号集}）")
    if 活C != 1 or len(导C["行"]) != 1:
        失败.append(f"轮C：同键撞后活令/证数异常（活令={活C}, 证={len(导C['行'])}）")

    print("\n" + "=" * 64)
    if 失败:
        print("真撞结论：失败 —— 双成防线被突破：")
        for x in 失败:
            print(f"  ✗ {x}")
        return 1
    print("真撞结论：双成不能成立 —— 三轮对撞后各签活令恒为一张，")
    print("          异键二胀全拒（幂胀·同签双成），同键重撞回绑同证。")
    print("同签双开真撞通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
