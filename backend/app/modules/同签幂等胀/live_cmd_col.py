"""同签幂等胀 · 活令列（live_cmd_col）

「胀缩鼓里的活令张数」与「客机囊签上的未废标记」的同刻读口。

活令列不是另一套令账，而是胀缩鼓上的一列活令视图：
- 胀缩鼓.态='成' 表示胀令已成、尚未作废（第一张活令）；
- 作废后态置 '废'，该行即离开活令列；
- 同签开胀的闸口在写事务内通过本模块回指既有令，
  保证「册拦」与「列不放行新令」是同一个判定、同一个事务。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.db import connect

令态_成 = "成"   # 活令（已成未废）
令态_废 = "废"   # 已作废

LIVE_VIEW_DDL = """
CREATE VIEW IF NOT EXISTS 活令列 AS
SELECT 令号, 签号, 方向, 页数, 态
FROM 胀缩鼓
WHERE 方向='胀' AND 态='成';
"""


def 确保活令列(con: sqlite3.Connection) -> None:
    """幂等迁移：补齐囊签未废标记列，并建立活令列视图。"""
    cols = {r["name"] for r in con.execute("PRAGMA table_info(客机囊签)").fetchall()}
    if "未废标记" not in cols:
        con.execute("ALTER TABLE 客机囊签 ADD COLUMN 未废标记 INTEGER NOT NULL DEFAULT 0")
    con.execute(LIVE_VIEW_DDL)


def 下一个令号(con: sqlite3.Connection) -> str:
    n = con.execute("SELECT COUNT(*) AS c FROM 胀缩鼓").fetchone()["c"] + 1
    return f"令{n:03d}"


def 登记胀令(
    con: sqlite3.Connection,
    签号: str,
    页数: int,
    令号: str | None = None,
    方向: str = "胀",
    态: str = 令态_成,
) -> str:
    令号 = 令号 or 下一个令号(con)
    con.execute(
        "INSERT INTO 胀缩鼓(令号,签号,方向,页数,态) VALUES (?,?,?,?,?)",
        (令号, 签号, 方向, int(页数), 态),
    )
    return 令号


def 活令行(con: sqlite3.Connection, 签号: str | None = None) -> list[dict[str, Any]]:
    if 签号 is None:
        rows = con.execute("SELECT * FROM 活令列 ORDER BY 令号").fetchall()
    else:
        rows = con.execute(
            "SELECT * FROM 活令列 WHERE 签号=? ORDER BY 令号", (签号,)
        ).fetchall()
    return [dict(r) for r in rows]


def 活令张数(con: sqlite3.Connection, 签号: str) -> int:
    return int(
        con.execute(
            "SELECT COUNT(*) AS c FROM 活令列 WHERE 签号=?", (签号,)
        ).fetchone()["c"]
    )


def 回指既有令(con: sqlite3.Connection, 签号: str) -> dict[str, Any] | None:
    """活令列回指该签当前唯一（或最新）一张未废令。"""
    row = con.execute(
        "SELECT * FROM 活令列 WHERE 签号=? ORDER BY rowid DESC LIMIT 1",
        (签号,),
    ).fetchone()
    return dict(row) if row is not None else None


def 置未废标记(con: sqlite3.Connection, 签号: str, 标记: int) -> None:
    con.execute(
        "UPDATE 客机囊签 SET 未废标记=? WHERE 签号=?",
        (1 if 标记 else 0, 签号),
    )


def 作废令(con: sqlite3.Connection, 令号: str) -> None:
    con.execute("UPDATE 胀缩鼓 SET 态=? WHERE 令号=?", (令态_废, 令号))


def 查令(con: sqlite3.Connection, 令号: str) -> dict[str, Any] | None:
    row = con.execute("SELECT * FROM 胀缩鼓 WHERE 令号=?", (令号,)).fetchone()
    return dict(row) if row is not None else None


def 开活令连接() -> sqlite3.Connection:
    con = connect()
    确保活令列(con)
    con.commit()
    return con
