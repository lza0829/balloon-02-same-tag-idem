"""同签幂等胀 · 同键册（idem_key_book）

同键册以「签号 + 请求键」为唯一键登记每一次幂等开胀请求，回绑时用它
翻出既有幂等证（证号 / 令号 / 幂胀世代）。

设计要点：
- 主键就是 (签号, 请求键)，邻签另起请求键也查不到本签记录；
- 咬键与发证、活令登记在同一个事务里由 same_tag_gate 提交，
  不存在「册拦一半、列仍放行新令」的半接线；
- 态：咬=已咬键待证 / 成=绑定完成 / 废=随旧令作废 / 半截=半写残留。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from app.db import connect

键态_咬 = "咬"
键态_成 = "成"
键态_废 = "废"
键态_半截 = "半截"

KEY_DDL = """
CREATE TABLE IF NOT EXISTS 幂等键册(
  签号 TEXT NOT NULL,
  请求键 TEXT NOT NULL,
  证号 TEXT,
  令号 TEXT,
  世代 INTEGER,
  态 TEXT NOT NULL DEFAULT '咬',
  写入时刻 TEXT,
  PRIMARY KEY (签号, 请求键)
);
CREATE INDEX IF NOT EXISTS idx_幂等键_签 ON 幂等键册(签号);
"""


def 现在时刻() -> str:
    return datetime.now().isoformat(timespec="seconds")


def 确保键册(con: sqlite3.Connection) -> None:
    con.executescript(KEY_DDL)


def 查键记录(con: sqlite3.Connection, 签号: str, 请求键: str) -> dict[str, Any] | None:
    """用 签号 + 请求键 查同键册；查不到返回 None。"""
    row = con.execute(
        "SELECT * FROM 幂等键册 WHERE 签号=? AND 请求键=?",
        (签号, 请求键),
    ).fetchone()
    return dict(row) if row is not None else None


def 咬键(
    con: sqlite3.Connection,
    签号: str,
    请求键: str,
    证号: str,
    令号: str,
    世代: int,
    态: str = 键态_成,
    时刻: str | None = None,
) -> dict[str, Any]:
    """在当前事务内咬下一行键绑定（不自行提交）。"""
    con.execute(
        "INSERT INTO 幂等键册(签号, 请求键, 证号, 令号, 世代, 态, 写入时刻) "
        "VALUES (?,?,?,?,?,?,?)",
        (签号, 请求键, 证号, 令号, int(世代), 态, 时刻 or 现在时刻()),
    )
    return 查键记录(con, 签号, 请求键)  # type: ignore[return-value]


def 重绑键(
    con: sqlite3.Connection,
    签号: str,
    请求键: str,
    证号: str,
    令号: str,
    世代: int,
    态: str = 键态_成,
    时刻: str | None = None,
) -> None:
    """同一请求键的旧绑定已随旧世代作废时，把键重新指到新证。"""
    con.execute(
        "UPDATE 幂等键册 SET 证号=?, 令号=?, 世代=?, 态=?, 写入时刻=? "
        "WHERE 签号=? AND 请求键=?",
        (证号, 令号, int(世代), 态, 时刻 or 现在时刻(), 签号, 请求键),
    )


def 废键(con: sqlite3.Connection, 令号: str) -> int:
    """旧令作废时，把指向该令的成态键标记为废。返回受影响行数。"""
    cur = con.execute(
        "UPDATE 幂等键册 SET 态=? WHERE 令号=? AND 态=?",
        (键态_废, 令号, 键态_成),
    )
    return cur.rowcount


def 键记录列表(con: sqlite3.Connection, 签号: str | None = None) -> list[dict[str, Any]]:
    if 签号 is None:
        rows = con.execute("SELECT * FROM 幂等键册 ORDER BY 签号, 请求键").fetchall()
    else:
        rows = con.execute(
            "SELECT * FROM 幂等键册 WHERE 签号=? ORDER BY 请求键", (签号,)
        ).fetchall()
    return [dict(r) for r in rows]


def 清半截键行(con: sqlite3.Connection, 签号: str | None = None) -> int:
    """删除半写键行：态=半截，或关键字段被咬空。返回删除行数。"""
    where = (
        "态=? OR 证号 IS NULL OR 证号='' OR 令号 IS NULL OR 令号='' "
        "OR 世代 IS NULL"
    )
    args: tuple[Any, ...] = (键态_半截,)
    if 签号 is not None:
        where = f"签号=? AND ({where})"
        args = (签号, 键态_半截)
    cur = con.execute(f"DELETE FROM 幂等键册 WHERE {where}", args)
    return cur.rowcount


def 开键册连接() -> sqlite3.Connection:
    con = connect()
    确保键册(con)
    con.commit()
    return con
