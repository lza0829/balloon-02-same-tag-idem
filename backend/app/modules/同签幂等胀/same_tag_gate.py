"""同签幂等胀 · 同签闸（same_tag_gate）

对错先钉：同一张客机囊签的第一张活令未废前，第二次开胀必须**整拒**，
错码 `幂胀·同签双成`（前缀 `幂胀`，码名 `同签双成`）。

幂等证四栏（导出顺序固定）：签号、令号、幂胀世代、证号。

本模块把三条桩接成一个同窗事务：
    same_tag_gate（本文件：判定 + 证册 + 五格读）
        ├─ idem_key_book（同键册：签号+请求键 → 证）
        └─ live_cmd_col（活令列：胀缩鼓活令张数 / 回指既有令 / 作废）

所有开胀写路径在单个 `BEGIN IMMEDIATE` 事务内完成：对账失败闭 →
同键回绑 → 活令闸 → 登记胀令 / 可分账红估底 / 落幂等证 / 咬键，
最后一次提交。进程在咬键后被杀，事务整体回滚，活令数退回一张，
不会留下假双成。
"""
from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from app.db import connect

from . import idem_key_book as 键册
from . import live_cmd_col as 活列

前缀 = "幂胀"
错码_同签双成 = "幂胀·同签双成"
错码_证残 = "幂胀·证残"
错码_半截 = "幂胀·半截未清"
错码_整笔错 = "幂胀·整笔错"
错码_无签 = "幂胀·无此囊签"
错码_缺键 = "幂胀·缺请求键"

页字节 = 4096  # 可分账字节估：每页 4096 字节

证列 = ["签号", "令号", "幂胀世代", "证号"]

CERT_DDL = """
CREATE TABLE IF NOT EXISTS 幂等证册(
  证号 TEXT PRIMARY KEY,
  签号 TEXT NOT NULL,
  令号 TEXT NOT NULL,
  幂胀世代 INTEGER NOT NULL,
  请求键 TEXT,
  态 TEXT NOT NULL DEFAULT '正',
  字节估 INTEGER NOT NULL DEFAULT 0,
  写入时刻 TEXT
);
CREATE INDEX IF NOT EXISTS idx_幂等证_签世代 ON 幂等证册(签号, 幂胀世代);
"""

证态_正 = "正"
证态_废 = "废"
证态_撕 = "撕"
证态_残 = "残"


# --------------------------------------------------------------------------- #
# 建表 / 迁移
# --------------------------------------------------------------------------- #
def 确保全部表() -> None:
    con = connect()
    try:
        con.executescript(键册.KEY_DDL)
        con.executescript(CERT_DDL)
        活列.确保活令列(con)
        _迁移可分账列(con)
        con.commit()
    finally:
        con.close()


def _迁移可分账列(con: sqlite3.Connection) -> None:
    cols = {r["name"] for r in con.execute("PRAGMA table_info(可分账)").fetchall()}
    if "字节估" not in cols:
        con.execute("ALTER TABLE 可分账 ADD COLUMN 字节估 INTEGER NOT NULL DEFAULT 0")
    if "估态" not in cols:
        con.execute("ALTER TABLE 可分账 ADD COLUMN 估态 TEXT NOT NULL DEFAULT '常'")


def _现在() -> str:
    return 键册.现在时刻()


def _下一个账号(con: sqlite3.Connection) -> str:
    n = con.execute("SELECT COUNT(*) AS c FROM 可分账").fetchone()["c"] + 1
    return f"账{n:03d}"


def _下一个证号(con: sqlite3.Connection) -> str:
    n = con.execute("SELECT COUNT(*) AS c FROM 幂等证册").fetchone()["c"] + 1
    return f"证{n:04d}"


# --------------------------------------------------------------------------- #
# 对账：把五格背后的账翻一遍，识别半截 / 撕证 / 双成
# --------------------------------------------------------------------------- #
def 对账(con: sqlite3.Connection, 签号: str) -> dict[str, Any]:
    活令 = 活列.活令行(con, 签号)
    活令数 = len(活令)
    证 = [dict(r) for r in con.execute(
        "SELECT * FROM 幂等证册 WHERE 签号=? ORDER BY 幂胀世代, 证号", (签号,)
    ).fetchall()]
    键 = 键册.键记录列表(con, 签号)

    半截: list[dict[str, Any]] = []
    for k in 键:
        if (
            k.get("态") == 键册.键态_半截
            or not k.get("请求键")
            or not k.get("证号")
            or not k.get("令号")
            or k.get("世代") is None
        ):
            半截.append({"类": "键册半行", "请求键": k.get("请求键"), "行": k})
    for c in 证:
        if (
            c.get("态") == 证态_残
            or not c.get("证号")
            or not c.get("令号")
            or c.get("幂胀世代") is None
        ):
            半截.append({"类": "证册残行", "证号": c.get("证号"), "行": c})

    证残: list[dict[str, Any]] = []
    有效证令号 = {
        c["令号"] for c in 证 if c.get("态") == 证态_正 and c.get("证号") and c.get("令号")
    }
    for cmd in 活令:
        if cmd["令号"] not in 有效证令号:
            证残.append({"类": "活令翻不到证", "令号": cmd["令号"]})
    证号集合 = {c["证号"] for c in 证}
    for k in 键:
        if k.get("证号") and k["证号"] not in 证号集合 and k.get("态") != 键册.键态_半截:
            证残.append({"类": "键指空证", "请求键": k.get("请求键"), "证号": k["证号"]})

    双成 = 活令数 >= 2
    证齐 = not 证残 and not 半截

    if 半截:
        错码 = 错码_半截
    elif 证残:
        错码 = 错码_证残
    elif 双成 and not 证齐:
        错码 = 错码_整笔错
    elif 双成:
        错码 = 错码_同签双成
    else:
        错码 = None

    return {
        "签号": 签号,
        "活令数": 活令数,
        "活令": 活令,
        "证": 证,
        "键": 键,
        "半截": 半截,
        "证残": 证残,
        "双成": 双成,
        "证齐": 证齐,
        "整体红": 双成 or bool(证残) or bool(半截),
        "错码": 错码,
    }


# --------------------------------------------------------------------------- #
# 五格同刻读
# --------------------------------------------------------------------------- #
def 读同签五格(签号: str, con: sqlite3.Connection | None = None) -> dict[str, Any]:
    确保全部表()
    own = con is None
    if own:
        con = connect()
    try:
        if own:
            con.execute("BEGIN")  # 一个读快照，五格同刻
        账 = 对账(con, 签号)
        签row = con.execute(
            "SELECT * FROM 客机囊签 WHERE 签号=?", (签号,)
        ).fetchone()
        签 = dict(签row) if 签row is not None else None

        账行 = [dict(r) for r in con.execute(
            "SELECT 账号,签号,可分页,已回写,态,"
            "COALESCE(字节估, 可分页*?) AS 字节估, "
            "COALESCE(估态,'常') AS 估态 "
            "FROM 可分账 WHERE 签号=? ORDER BY 账号",
            (页字节, 签号),
        ).fetchall()]
        红估 = 账["双成"]  # 双成时可分账画红估
        for r in 账行:
            r["红估"] = 红估
        字节估合计 = sum(int(r["字节估"] or 0) for r in 账行)
        if 字节估合计 == 0:
            字节估合计 = sum(int(c.get("页数") or 0) for c in 账["活令"]) * 页字节
        可分页合计 = sum(int(r["可分页"] or 0) for r in 账行)

        正证 = [c for c in 账["证"] if c.get("态") == 证态_正]
        当前证 = 正证[-1] if 正证 else None
        未废 = bool(签 and int(签.get("未废标记") or 0) == 1) or 账["活令数"] > 0

        五格 = {
            "囊签未废标记": {
                "签号": 签号,
                "机号": 签.get("机号") if 签 else None,
                "签态": 签.get("态") if 签 else None,
                "未废标记": 未废,
                "标记文案": "未废" if 未废 else "已废",
            },
            "胀缩鼓活令张数": {
                "签号": 签号,
                "活令张数": 账["活令数"],
                "活令": [
                    {"令号": c["令号"], "方向": c.get("方向"), "页数": c.get("页数"), "态": c.get("态")}
                    for c in 账["活令"]
                ],
            },
            "可分账字节估": {
                "签号": 签号,
                "页字节": 页字节,
                "可分页合计": 可分页合计,
                "字节估": 字节估合计,
                "估态": "红" if 红估 else "常",
                "红估": 红估,
                "账行": 账行,
            },
            "囊衡核幂等证位": {
                "签号": 签号,
                "证位数": len(正证),
                "当前证号": 当前证["证号"] if 当前证 else None,
                "当前世代": 当前证["幂胀世代"] if 当前证 else None,
                "活令数列": 账["活令数"],
                "同刻可读": True,
                "幂等证": [
                    {
                        "签号": c["签号"],
                        "令号": c["令号"],
                        "幂胀世代": c["幂胀世代"],
                        "证号": c["证号"],
                        "态": c.get("态"),
                        "字节估": c.get("字节估"),
                    }
                    for c in 账["证"]
                ],
            },
            "囊眉首双成徽": {
                "签号": 签号,
                "徽名": "双成徽",
                # 没有完整幂等证（半截/撕证）时，眉上双成徽禁亮
                "徽亮": bool(账["双成"] and 账["证齐"]),
                "徽态": "亮红" if (账["双成"] and 账["证齐"]) else "灭",
                "依据": (
                    f"活令 {账['活令数']} 张且证齐，判定双成"
                    if 账["双成"] and 账["证齐"]
                    else ("活令不足两张或证不齐，不成立双成" if not 账["双成"]
                          else "双成但翻不到完整证，整笔错，徽禁亮")
                ),
            },
        }
        if own:
            con.commit()
        return {
            "ok": True,
            "签号": 签号,
            "五格": 五格,
            "整体": "红" if 账["整体红"] else "绿",
            "错码": 账["错码"],
            "对账摘要": {
                "双成": 账["双成"],
                "半截": len(账["半截"]),
                "证残": len(账["证残"]),
                "活令数": 账["活令数"],
            },
            "同刻快照": True,
        }
    finally:
        if own:
            con.close()


# --------------------------------------------------------------------------- #
# 导出四栏
# --------------------------------------------------------------------------- #
def 导出幂等证(签号: str | None = None) -> dict[str, Any]:
    确保全部表()
    con = connect()
    try:
        if 签号:
            rows = con.execute(
                "SELECT 签号, 令号, 幂胀世代, 证号 FROM 幂等证册 "
                "WHERE 签号=? ORDER BY 签号, 幂胀世代, 证号",
                (签号,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT 签号, 令号, 幂胀世代, 证号 FROM 幂等证册 "
                "ORDER BY 签号, 幂胀世代, 证号"
            ).fetchall()
        return {"列": list(证列), "行": [dict(r) for r in rows]}
    finally:
        con.close()


# --------------------------------------------------------------------------- #
# 核心：同签开胀（整拒 / 同键回绑 / 放行发证）
# --------------------------------------------------------------------------- #
def 同签开胀(
    签号: str | None,
    请求键: str | None,
    页数: int | None = None,
    页字节: int = 页字节,
) -> dict[str, Any]:
    if not 签号 or not str(签号).strip():
        return _拒答(None, 错码_无签, "无签号，拒开胀")
    if not 请求键 or not str(请求键).strip():
        return _拒答(str(签号), 错码_缺键, "缺请求键，拒开胀")
    签号 = str(签号).strip()
    请求键 = str(请求键).strip()
    确保全部表()

    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")  # 写锁：真线程对撞在此串行化
        签row = con.execute(
            "SELECT * FROM 客机囊签 WHERE 签号=?", (签号,)
        ).fetchone()
        if 签row is None:
            con.rollback()
            con.close()
            return _拒答(签号, 错码_无签, f"幂胀：无此囊签 {签号}，整拒")

        账 = 对账(con, 签号)

        # 1) 半截残留：失败闭，先清半截
        if 账["半截"]:
            con.rollback()
            con.close()
            return _拒答(
                签号, 错码_半截,
                f"幂胀·半截未清：签 {签号} 有 {len(账['半截'])} 处半写残留，"
                "同窗失败闭，拒开胀（请先 幂胀半截清）",
            )

        # 2) 撕证/缺证残例：失败闭
        if 账["证残"]:
            con.rollback()
            con.close()
            return _拒答(
                签号, 错码_证残,
                f"幂胀·证残：签 {签号} 有 {len(账['证残'])} 处撕证/缺证残例，"
                "撕证与再胀交错仍红，整拒",
            )

        # 3) 同键册回绑：签号 + 请求键 查到健康记录 → 回指既有证/令
        键rec = 键册.查键记录(con, 签号, 请求键)
        if 键rec is not None and 键rec.get("证号") and 键rec.get("令号"):
            证row = con.execute(
                "SELECT * FROM 幂等证册 WHERE 证号=?", (键rec["证号"],)
            ).fetchone()
            令row = 活列.查令(con, 键rec["令号"])
            if (
                证row is not None
                and 证row["态"] == 证态_正
                and 令row is not None
                and 令row["态"] == 活列.令态_成
            ):
                con.commit()
                con.close()
                return {
                    "ok": True,
                    "幂等回绑": True,
                    "签号": 签号,
                    "请求键": 请求键,
                    "令号": 令row["令号"],
                    "证号": 证row["证号"],
                    "幂胀世代": int(证row["幂胀世代"]),
                    "页数": int(令row["页数"]),
                    "字节估": int(证row["字节估"] or 0),
                    "msg": "同键命中，幂等回绑既有令与证，不发第二张",
                    "五格": 读同签五格(签号),
                }
            # 旧绑定随旧世代作废/被撕：继续走正常开胀，稍后重绑该键

        # 4) 活令闸：同签未废前第二次开胀 → 整拒
        既有 = 活列.回指既有令(con, 签号)
        if 既有 is not None:
            con.rollback()
            con.close()
            return _拒答(
                签号,
                错码_同签双成,
                f"幂胀·同签双成：签 {签号} 的未废活令 {既有['令号']} 尚在，"
                "第二次开胀整拒——不发新令、不发新证、不咬新键",
                既有令号=既有["令号"],
                请求键=请求键,
            )

        # 5) 放行：同窗签发 令 → 账估 → 签标记 → 证 → 键
        if 页数 is None:
            钉 = con.execute(
                "SELECT * FROM 水位钉板 WHERE 签号=? AND 态='钉' "
                "ORDER BY 钉号 DESC LIMIT 1",
                (签号,),
            ).fetchone()
            现 = int(签row["现囊页"] or 0)
            页数 = max(1, int(钉["目标页"]) - 现) if 钉 is not None else 128
        页数 = max(1, int(页数))
        字节估 = 页数 * int(页字节)
        now = _现在()

        令号 = 活列.登记胀令(con, 签号, 页数)
        账号 = _下一个账号(con)
        证号 = _下一个证号(con)
        世代 = int(
            con.execute(
                "SELECT COALESCE(MAX(幂胀世代),0) AS g FROM 幂等证册 WHERE 签号=?",
                (签号,),
            ).fetchone()["g"]
        ) + 1

        con.execute(
            "INSERT INTO 可分账(账号,签号,可分页,已回写,态,字节估,估态) "
            "VALUES (?,?,?,?,?,?,?)",
            (账号, 签号, 页数, 0, "待", 字节估, "常"),
        )
        con.execute(
            "UPDATE 客机囊签 SET 态='胀中', 现囊页=?, 未废标记=1 WHERE 签号=?",
            (int(签row["现囊页"] or 0) + 页数, 签号),
        )
        con.execute(
            "INSERT INTO 幂等证册(证号,签号,令号,幂胀世代,请求键,态,字节估,写入时刻) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (证号, 签号, 令号, 世代, 请求键, 证态_正, 字节估, now),
        )
        if 键rec is None:
            键册.咬键(con, 签号, 请求键, 证号, 令号, 世代, 键册.键态_成, now)
        else:
            键册.重绑键(con, 签号, 请求键, 证号, 令号, 世代, 键册.键态_成, now)

        con.commit()
        con.close()
        return {
            "ok": True,
            "幂等回绑": False,
            "签号": 签号,
            "请求键": 请求键,
            "令号": 令号,
            "证号": 证号,
            "幂胀世代": 世代,
            "账号": 账号,
            "页数": 页数,
            "字节估": 字节估,
            "msg": "同签开胀成功，幂等证已落",
            "五格": 读同签五格(签号),
        }
    except Exception:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()
        raise


def _拒答(
    签号: str | None,
    错码: str,
    err: str,
    *,
    既有令号: str | None = None,
    请求键: str | None = None,
) -> dict[str, Any]:
    code = 错码.split("·")[-1]
    out: dict[str, Any] = {
        "ok": False,
        "错码": 错码,
        "code": code,
        "码前缀": 前缀,
        "err": err,
    }
    if 签号:
        out["签号"] = 签号
        try:
            out["五格"] = 读同签五格(签号)
        except Exception:
            out["五格"] = None
    if 既有令号:
        out["既有令号"] = 既有令号
    if 请求键:
        out["请求键"] = 请求键
    return out


# --------------------------------------------------------------------------- #
# 作废活令（废令之后才能复胀转绿，旧证作废）
# --------------------------------------------------------------------------- #
def 作废签活令(签号: str, 令号: str | None = None) -> dict[str, Any]:
    if not 签号 or not str(签号).strip():
        return {"ok": False, "错码": 错码_无签, "err": "幂胀：缺签号"}
    签号 = str(签号).strip()
    确保全部表()
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        if 令号 is None:
            活 = 活列.回指既有令(con, 签号)
            if 活 is None:
                con.rollback()
                con.close()
                return {"ok": False, "错码": "幂胀·无活令", "code": "无活令",
                        "err": f"幂胀：签 {签号} 没有未废活令可作废"}
            令号 = 活["令号"]
        else:
            活 = 活列.查令(con, 令号)
            if 活 is None or 活.get("签号") != 签号:
                con.rollback()
                con.close()
                return {"ok": False, "错码": "幂胀·令不属签",
                        "err": f"幂胀：令 {令号} 不属于签 {签号}"}
            if 活.get("态") != 活列.令态_成:
                con.rollback()
                con.close()
                return {"ok": False, "错码": "幂胀·令已废",
                        "err": f"幂胀：令 {令号} 已作废"}

        活列.作废令(con, 令号)
        活列.置未废标记(con, 签号, 0)
        旧证 = [dict(r) for r in con.execute(
            "SELECT 证号 FROM 幂等证册 WHERE 令号=? AND 态=?",
            (令号, 证态_正),
        ).fetchall()]
        for c in 旧证:
            con.execute("UPDATE 幂等证册 SET 态=? WHERE 证号=?", (证态_废, c["证号"]))
        键册.废键(con, 令号)
        con.commit()
        con.close()
        return {
            "ok": True,
            "签号": 签号,
            "作废令号": 令号,
            "旧证作废": [c["证号"] for c in 旧证],
            "msg": "活令已作废，旧幂等证作废；该签可另起请求键复胀",
            "五格": 读同签五格(签号),
        }
    except Exception:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()
        raise


# --------------------------------------------------------------------------- #
# 撕证（物理撕掉当前证；残例由对账判红，再胀失败闭）
# --------------------------------------------------------------------------- #
def 撕幂等证(签号: str, 证号: str | None = None) -> dict[str, Any]:
    if not 签号 or not str(签号).strip():
        return {"ok": False, "错码": 错码_无签, "err": "幂胀：缺签号"}
    签号 = str(签号).strip()
    确保全部表()
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        if 证号 is None:
            row = con.execute(
                "SELECT * FROM 幂等证册 WHERE 签号=? AND 态=? "
                "ORDER BY 幂胀世代 DESC, 证号 DESC LIMIT 1",
                (签号, 证态_正),
            ).fetchone()
        else:
            row = con.execute(
                "SELECT * FROM 幂等证册 WHERE 证号=? AND 签号=?",
                (证号, 签号),
            ).fetchone()
        if row is None:
            con.rollback()
            con.close()
            return {"ok": False, "错码": 错码_证残,
                    "err": f"幂胀：签 {签号} 没有可撕的有效幂等证"}
        证号 = row["证号"]
        con.execute("DELETE FROM 幂等证册 WHERE 证号=?", (证号,))
        con.commit()
        con.close()
        return {
            "ok": True,
            "签号": 签号,
            "撕证号": 证号,
            "撕令号": row["令号"],
            "msg": "幂等证已撕掉：活令仍在但翻不到证，再胀必红（失败闭）",
            "五格": 读同签五格(签号),
        }
    except Exception:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()
        raise


# --------------------------------------------------------------------------- #
# 半写灌 / 半截清（演练与修复）
# --------------------------------------------------------------------------- #
def 灌入半写(签号: str = "签甲", 请求键: str | None = None) -> dict[str, Any]:
    """灌一行已提交的半写键行，模拟「绑键刚咬住半行」的残例。"""
    确保全部表()
    请求键 = 请求键 or f"键-半写-{uuid.uuid4().hex[:8]}"
    con = connect()
    try:
        con.execute(
            "INSERT INTO 幂等键册(签号, 请求键, 证号, 令号, 世代, 态, 写入时刻) "
            "VALUES (?,?,?,?,?,?,?)",
            (签号, 请求键, "", "", None, 键册.键态_半截, _现在()),
        )
        con.commit()
        con.close()
        return {
            "ok": True,
            "灌入半行": {"签号": 签号, "请求键": 请求键, "态": 键册.键态_半截},
            "msg": "已灌入半写键行；对账应判 幂胀·半截未清",
            "五格": 读同签五格(签号),
        }
    except Exception:
        con.rollback()
        con.close()
        raise


def 清理半截(签号: str | None = None) -> dict[str, Any]:
    """清掉半写残行（键册半行 + 证册残行）；撕证造成的空证残例不在此列。"""
    确保全部表()
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        清键 = 键册.清半截键行(con, 签号)
        if 签号 is not None:
            cur = con.execute(
                "DELETE FROM 幂等证册 WHERE 签号=? AND "
                "(态=? OR 证号 IS NULL OR 证号='' OR 令号 IS NULL OR 令号='' "
                "OR 幂胀世代 IS NULL)",
                (签号, 证态_残),
            )
        else:
            cur = con.execute(
                "DELETE FROM 幂等证册 WHERE "
                "(态=? OR 证号 IS NULL OR 证号='' OR 令号 IS NULL OR 令号='' "
                "OR 幂胀世代 IS NULL)",
                (证态_残,),
            )
        清证 = cur.rowcount
        con.commit()
        con.close()
        return {
            "ok": True,
            "签号": 签号,
            "清除键半行": 清键,
            "清除证残行": 清证,
            "msg": f"半截已清：键半行 {清键}、证残行 {清证}",
            "五格": 读同签五格(签号) if 签号 else None,
        }
    except Exception:
        con.rollback()
        con.close()
        raise


# --------------------------------------------------------------------------- #
# 场景装配：same_tag_ok 装未废正例；same_tag_torn 装撕证残例
# --------------------------------------------------------------------------- #
def 确保囊签与仓(
    签号: str,
    机号: str = "甲机",
    名文: str = "同签甲",
) -> None:
    确保全部表()
    con = connect()
    try:
        if con.execute("SELECT COUNT(*) AS c FROM 宿页仓").fetchone()["c"] == 0:
            con.execute(
                "INSERT INTO 宿页仓(仓号,总页,空闲页,态) VALUES ('仓甲',8192,4096,'开')"
            )
        con.execute(
            "INSERT OR IGNORE INTO 客机囊签(签号,机号,名文,现囊页,态,未废标记) "
            "VALUES (?,?,?,0,'闲',0)",
            (签号, 机号, 名文),
        )
        con.commit()
    finally:
        con.close()


def same_tag_ok(
    签号: str = "签甲",
    请求键: str = "键-签甲-首胀",
    页数: int = 128,
) -> dict[str, Any]:
    """装「未废正例」：签甲 + 一张未废活令 + 一张有效幂等证（世代 1）+ 一把请求键。

    幂等：同签同键重复装配会回绑到既有证，不产生第二张。
    """
    确保囊签与仓(签号, 名文=f"同签-{签号}")
    r = 同签开胀(签号, 请求键, 页数=页数)
    if not r.get("ok"):
        raise RuntimeError(f"same_tag_ok 装配未废正例失败：{r}")
    return {
        "签号": 签号,
        "请求键": 请求键,
        "令号": r["令号"],
        "证号": r["证号"],
        "幂胀世代": r["幂胀世代"],
        "页数": 页数,
        "开胀结果": r,
    }


def same_tag_torn(
    签号: str = "签甲",
    请求键: str = "键-签甲-首胀",
    页数: int = 128,
) -> dict[str, Any]:
    """装「撕证残例」：在未废正例基础上把当前幂等证撕掉，留下活令与悬空键。"""
    局 = same_tag_ok(签号=签号, 请求键=请求键, 页数=页数)
    t = 撕幂等证(签号, 局["证号"])
    if not t.get("ok"):
        raise RuntimeError(f"same_tag_torn 装配撕证残例失败：{t}")
    return {
        **局,
        "残": "撕证",
        "撕证号": t["撕证号"],
        "五格": t.get("五格"),
    }
