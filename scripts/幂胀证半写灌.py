#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scripts/幂胀证半写灌.py

半写灌驱动（对应 test_幂胀证半截清.py 的演练面）。

父进程流程（默认）：
  1. same_tag_ok 给签甲备一张未废令 + 一把请求键 + 一张有效幂等证；
  2. 灌入一行已提交的半写键行（模拟「第二下绑键刚咬住半行」的落盘残例）；
  3. 读五格：对账必须判红 `幂胀·半截未清`，半截期间再胀必须失败闭；
  4. 执行「半截清」：半行删除，正例完好，五格转绿、原证号不变；
  5. 咬键即杀演练：拉起 --crash-child 子进程，它在一个未提交事务里插入
     第二张活令 + 半行键后打印 BITE_READY 并挂住；父进程发 SIGKILL，
     再开库验证 SQLite 热回滚：活令数退回一张、无半截行、无假双成。

用法：
    python scripts/幂胀证半写灌.py [--数据目录 DIR] [--keep]
    python scripts/幂胀证半写灌.py --crash-child --数据目录 DIR   # 内部子模式
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BACKEND = REPO / "backend"
sys.path.insert(0, str(BACKEND))


def _设置环境(数据目录: str | None) -> Path:
    if 数据目录:
        d = Path(数据目录)
        d.mkdir(parents=True, exist_ok=True)
    else:
        d = Path(tempfile.mkdtemp(prefix="balloon-半写灌-"))
    os.environ["数据目录"] = str(d)
    os.environ.setdefault("预置目录", str(REPO / "fixtures"))
    return d


def _打印五格(五: dict) -> None:
    g = 五["五格"]
    print(f"  整体={五['整体']} 错码={五.get('错码')} 摘要={五.get('对账摘要')}")
    print(f"  ① 囊签未废标记：未废={g['囊签未废标记']['未废标记']} "
          f"({g['囊签未废标记']['标记文案']}, 签态={g['囊签未废标记']['签态']})")
    print(f"  ② 胀缩鼓活令张数：{g['胀缩鼓活令张数']['活令张数']}")
    print(f"  ③ 可分账字节估：{g['可分账字节估']['字节估']} 字节 "
          f"红估={g['可分账字节估']['红估']}({g['可分账字节估']['估态']})")
    print(f"  ④ 囊衡核幂等证位：证位={g['囊衡核幂等证位']['证位数']} "
          f"当前证={g['囊衡核幂等证位']['当前证号']} 世代={g['囊衡核幂等证位']['当前世代']}")
    print(f"  ⑤ 囊眉首双成徽：徽亮={g['囊眉首双成徽']['徽亮']} ({g['囊眉首双成徽']['徽态']})")


def _crash_child(数据目录: str) -> int:
    """子模式：在未提交事务里咬入第二下键（含第二张活令），随后被 SIGKILL。"""
    os.environ["数据目录"] = 数据目录
    from app.db import connect

    con = connect()
    con.execute("BEGIN IMMEDIATE")
    n = con.execute("SELECT COUNT(*) AS c FROM 胀缩鼓 WHERE 签号='签甲'").fetchone()["c"]
    第二令号 = f"令{n + 1:03d}"
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    # 第二张活令（鼓里吐出的第二张）
    con.execute(
        "INSERT INTO 胀缩鼓(令号,签号,方向,页数,态) VALUES (?,?,?,?,?)",
        (第二令号, "签甲", "胀", 64, "成"),
    )
    # 第二下绑键刚咬住半行：证号/令号字段留空、态=半截
    con.execute(
        "INSERT INTO 幂等键册(签号,请求键,证号,令号,世代,态,写入时刻) "
        "VALUES (?,?,?,?,?,?,?)",
        ("签甲", "键-半写-咬杀", "", 第二令号, None, "半截", now),
    )
    sys.stdout.write("BITE_READY\n")
    sys.stdout.flush()
    # 不 commit、不 close；等运维（父进程）杀掉
    time.sleep(60)
    return 0


def _杀进程回滚演练(d: Path) -> list[str]:
    问题: list[str] = []
    script = Path(__file__).resolve()
    child = subprocess.Popen(
        [sys.executable, str(script), "--crash-child", "--数据目录", str(d)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=os.environ.copy(),
    )
    try:
        line = child.stdout.readline()  # 等到 BITE_READY
        if "BITE_READY" not in line:
            err = child.stderr.read() if child.stderr else ""
            child.kill()
            child.wait()
            return [f"咬键子进程未就绪：{line!r} {err[:300]}"]
        time.sleep(0.5)  # 让半行在事务里停稳
        child.kill()      # 运维杀掉进程（SIGKILL）
        rc = child.wait(timeout=30)
        if rc != -9:
            问题.append(f"子进程应被 SIGKILL（returncode=-9），实际 {rc}")
        try:
            err_tail = (child.stderr.read() or "")[-300:]
        except Exception:
            err_tail = ""
        if err_tail.strip():
            print(f"[子进程 stderr] {err_tail}")
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()

    # 重新开库：SQLite 热回滚应把未提交的第二令/半键全部撤掉
    from app.db import connect

    con = connect()
    try:
        活令数 = con.execute(
            "SELECT COUNT(*) AS c FROM 活令列 WHERE 签号='签甲'"
        ).fetchone()["c"]
        鼓总数 = con.execute(
            "SELECT COUNT(*) AS c FROM 胀缩鼓 WHERE 签号='签甲'"
        ).fetchone()["c"]
        半截数 = con.execute(
            "SELECT COUNT(*) AS c FROM 幂等键册 WHERE 态='半截' OR 证号='' OR 证号 IS NULL"
        ).fetchone()["c"]
        双成 = con.execute(
            "SELECT COUNT(*) AS c FROM (SELECT 令号 FROM 活令列 WHERE 签号='签甲' "
            "GROUP BY 签号 HAVING COUNT(*)>=2)"
        ).fetchone()["c"]
    finally:
        con.close()

    print(f"[杀进程后] 活令列张数={活令数}，胀缩鼓签甲行数={鼓总数}，"
          f"半截键行={半截数}，双成组={双成}")
    if 活令数 != 1:
        问题.append(f"杀进程回滚后活令数应为 1，实际 {活令数}（出现假双成）")
    if 鼓总数 != 1:
        问题.append(f"杀进程回滚后胀缩鼓签甲应只剩首令 1 行，实际 {鼓总数}")
    if 半截数 != 0:
        问题.append(f"未提交的半行不应落库，实际残留 {半截数} 行")
    if 双成 != 0:
        问题.append("杀进程后检出双成组")
    if not 问题:
        print("CRASH_ROLLBACK_OK 活令数退回一张，未提交半行随事务回滚，无假双成")
        print("活令数退回一张")
    return 问题


def main() -> int:
    ap = argparse.ArgumentParser(description="幂胀证半写灌驱动")
    ap.add_argument("--数据目录", default=None)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--crash-child", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()

    d = _设置环境(args.数据目录)
    if args.crash_child:
        return _crash_child(str(d))

    if args.keep or args.数据目录:
        print(f"[环境] 数据目录：{d}")

    from app.seed import 初始化库
    初始化库()
    from app.modules.同签幂等胀.same_tag_gate import (
        same_tag_ok,
        灌入半写,
        读同签五格,
        清理半截,
        同签开胀,
        错码_半截,
    )

    问题: list[str] = []

    # 1) 未废正例
    局 = same_tag_ok(签号="签甲", 请求键="键-签甲-首胀")
    print(f"[1] same_tag_ok 正例：签甲 令={局['令号']} 证={局['证号']} "
          f"世代={局['幂胀世代']} 键={局['请求键']}")

    # 2) 灌半写
    灌 = 灌入半写("签甲")
    半键 = 灌["灌入半行"]["请求键"]
    print(f"[2] 灌入半写键行：{半键}")

    # 3) 读五格 → 必须红在半截
    五红 = 读同签五格("签甲")
    print("[3] 灌后半格：")
    _打印五格(五红)
    if 五红["整体"] != "红" or 五红.get("错码") != 错码_半截:
        问题.append(f"灌半写后应对账为 {错码_半截} 红，实际 整体={五红['整体']} 错码={五红.get('错码')}")

    # 半截期间再胀 → 失败闭
    r = 同签开胀("签甲", f"键-半写期再胀-{uuid.uuid4().hex[:6]}")
    print(f"[3b] 半截期间再胀：ok={r.get('ok')} 错码={r.get('错码')}")
    if r.get("ok") or r.get("错码") != 错码_半截:
        问题.append("半截未清时再胀必须以 幂胀·半截未清 整拒")

    # 4) 半截清
    清 = 清理半截("签甲")
    print(f"[4] 半截清：{清['msg']}")
    五绿 = 读同签五格("签甲")
    print("[4b] 清后五格：")
    _打印五格(五绿)
    if 五绿["整体"] != "绿":
        问题.append(f"清半截后应转绿，实际 整体={五绿['整体']} 错码={五绿.get('错码')}")
    格 = 五绿["五格"]
    if 格["胀缩鼓活令张数"]["活令张数"] != 1:
        问题.append("清半截后活令应仍为 1")
    if 格["囊衡核幂等证位"]["当前证号"] != 局["证号"]:
        问题.append("清半截不得改写正例证号")

    # 5) 咬键即杀回滚演练
    print("[5] 咬键即杀演练（SIGKILL 子进程）…")
    问题.extend(_杀进程回滚演练(d))

    print("\n" + "=" * 64)
    if 问题:
        print("半写灌演练失败：")
        for x in 问题:
            print(f"  ✗ {x}")
        return 1
    print("半写灌演练通过：灌半写→检出红→同窗失败闭→半截清转绿；")
    print("咬键即杀后事务回滚，活令退回一张，不许假双成。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
