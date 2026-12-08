# -*- coding: utf-8 -*-
"""test_幂胀证半截清.py

半截清：scripts/幂胀证半写灌.py 灌入的半写键行必须被对账检出（红 /
幂胀·半截未清），半截未清期间再胀失败闭；清理后半行消失、正例完好、
五格转绿，原证号不变。

另端到端驱动 scripts/幂胀证半写灌.py：它自带「咬键即杀」子进程演练，
验证进程在绑键半行处被杀后事务回滚，活令数退回一张、不许假双成。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from app.db import connect
from app.modules.同签幂等胀 import idem_key_book as 键册
from app.modules.同签幂等胀.same_tag_gate import (
    清理半截,
    灌入半写,
    读同签五格,
    same_tag_ok,
    同签开胀,
)

REPO = Path(__file__).resolve().parents[2]
半写脚本 = REPO / "scripts" / "幂胀证半写灌.py"


def test_半截灌进检出_失败闭_清掉转绿(数据目录):
    局 = same_tag_ok()

    # 灌一行半写键行（模拟第二下绑键刚咬住半行并落盘的残例）
    灌 = 灌入半写("签甲")
    半键 = 灌["灌入半行"]["请求键"]
    assert 半键 and 半键.startswith("键-半写-")

    五红 = 读同签五格("签甲")
    assert 五红["整体"] == "红"
    assert 五红["错码"] == "幂胀·半截未清"
    assert 五红["对账摘要"]["半截"] >= 1
    # 半截残例下，眉徽仍禁亮（没有成立的双成）
    assert 五红["五格"]["囊眉首双成徽"]["徽亮"] is False

    # 半截未清时任何再胀都整拒（失败闭），且不新增令/证
    r = 同签开胀("签甲", "键-签甲-半截期间再胀")
    assert r["ok"] is False
    assert r["错码"] == "幂胀·半截未清"

    con = connect()
    try:
        assert 键册.查键记录(con, "签甲", 半键) is not None
        活令数_红 = con.execute(
            "SELECT COUNT(*) AS c FROM 活令列 WHERE 签号='签甲'"
        ).fetchone()["c"]
        assert 活令数_红 == 1
    finally:
        con.close()

    # 半截清
    清 = 清理半截("签甲")
    assert 清["ok"] is True
    assert 清["清除键半行"] >= 1

    五绿 = 读同签五格("签甲")
    assert 五绿["整体"] == "绿"
    assert 五绿["错码"] is None
    assert 五绿["五格"]["胀缩鼓活令张数"]["活令张数"] == 1
    assert 五绿["五格"]["囊签未废标记"]["未废标记"] is True
    assert 五绿["五格"]["囊衡核幂等证位"]["当前证号"] == 局["证号"]
    assert 五绿["五格"]["囊眉首双成徽"]["徽亮"] is False

    con = connect()
    try:
        assert 键册.查键记录(con, "签甲", 半键) is None
        # 正例首键完好
        assert 键册.查键记录(con, "签甲", 局["请求键"])["证号"] == 局["证号"]
    finally:
        con.close()

    # 清掉半截后，同签未废前用新键再点，仍是标准的同签二胀红
    r2 = 同签开胀("签甲", "键-签甲-清半截后二胀")
    assert r2["ok"] is False
    assert r2["错码"] == "幂胀·同签双成"


def test_半截清不碰撕证残例(数据目录):
    """撕证造成的「键指空证」不属于半截，清理后仍红（撕证再胀红的前提）。"""
    from app.modules.同签幂等胀.same_tag_gate import same_tag_torn

    局 = same_tag_torn()
    清 = 清理半截("签甲")
    assert 清["清除键半行"] == 0
    五 = 读同签五格("签甲")
    assert 五["整体"] == "红"
    assert 五["错码"] == "幂胀·证残"
    assert 局["撕证号"]


def test_半写灌脚本端到端含咬键即杀回滚():
    """直接驱动 scripts/幂胀证半写灌.py：自灌、自检、清半截、杀进程回滚。"""
    assert 半写脚本.exists(), f"缺少驱动脚本 {半写脚本}"
    p = subprocess.run(
        [sys.executable, str(半写脚本)],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        timeout=120,
    )
    out = p.stdout + p.stderr
    assert p.returncode == 0, f"脚本失败:\n{out}"
    assert "半写灌演练通过" in out
    assert "CRASH_ROLLBACK_OK" in out
    assert "活令数退回一张" in out
