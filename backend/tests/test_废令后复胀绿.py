# -*- coding: utf-8 -*-
"""test_废令后复胀绿.py

钉死转绿路径：签甲的活令作废后，未废标记落下、活令张数归 0、旧证作废；
另起一把请求键复胀 → 转绿，幂胀世代 +1，新令新证，五格一致。

另钉邻签隔离：邻签另起请求键，改写不了本签的幂等证号。
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.db import connect
from app.main import app
from app.modules.同签幂等胀 import idem_key_book as 键册
from app.modules.同签幂等胀.same_tag_gate import (
    导出幂等证,
    读同签五格,
    same_tag_ok,
    撕幂等证,  # noqa: F401  (保持导出面可见)
    同签开胀,
    作废签活令,
)


def test_废令后复胀转绿旧证作废(数据目录):
    局 = same_tag_ok()

    # 作废第一张活令
    v = 作废签活令("签甲")
    assert v["ok"] is True
    assert v["作废令号"] == 局["令号"]
    assert v["旧证作废"] == [局["证号"]]

    五废 = 读同签五格("签甲")
    assert 五废["整体"] == "绿"
    格废 = 五废["五格"]
    assert 格废["囊签未废标记"]["未废标记"] is False
    assert 格废["囊签未废标记"]["标记文案"] == "已废"
    assert 格废["胀缩鼓活令张数"]["活令张数"] == 0
    assert 格废["囊衡核幂等证位"]["证位数"] == 0
    assert 格废["囊衡核幂等证位"]["当前证号"] is None

    # 旧证行保留但态为废，四栏导出仍可查
    旧导 = 导出幂等证("签甲")
    assert 旧导["列"] == ["签号", "令号", "幂胀世代", "证号"]
    assert 旧导["行"] == [
        {"签号": "签甲", "令号": 局["令号"], "幂胀世代": 1, "证号": 局["证号"]}
    ]

    # 另起请求键复胀 → 绿，世代 2，新令新证
    r2 = 同签开胀("签甲", "键-签甲-废后复胀-二代")
    assert r2["ok"] is True
    assert r2["幂等回绑"] is False
    assert r2["幂胀世代"] == 2
    assert r2["令号"] != 局["令号"]
    assert r2["证号"] != 局["证号"]
    assert r2["字节估"] == r2["页数"] * 4096

    五 = 读同签五格("签甲")
    assert 五["整体"] == "绿"
    assert 五["错码"] is None
    格 = 五["五格"]
    assert 格["囊签未废标记"]["未废标记"] is True
    assert 格["胀缩鼓活令张数"]["活令张数"] == 1
    assert 格["胀缩鼓活令张数"]["活令"][0]["令号"] == r2["令号"]
    assert 格["囊衡核幂等证位"]["当前证号"] == r2["证号"]
    assert 格["囊衡核幂等证位"]["当前世代"] == 2
    assert 格["囊眉首双成徽"]["徽亮"] is False
    assert 格["可分账字节估"]["红估"] is False

    # 导出四栏：两代齐备，顺序为 签号/令号/幂胀世代/证号
    导2 = 导出幂等证("签甲")
    assert [list(r.keys()) for r in 导2["行"]] == [["签号", "令号", "幂胀世代", "证号"]] * 2
    assert 导2["行"] == [
        {"签号": "签甲", "令号": 局["令号"], "幂胀世代": 1, "证号": 局["证号"]},
        {"签号": "签甲", "令号": r2["令号"], "幂胀世代": 2, "证号": r2["证号"]},
    ]

    # 旧证在证册里确为作废态
    con = connect()
    try:
        old = con.execute("SELECT 态 FROM 幂等证册 WHERE 证号=?", (局["证号"],)).fetchone()
        new = con.execute("SELECT 态 FROM 幂等证册 WHERE 证号=?", (r2["证号"],)).fetchone()
        assert old["态"] == "废"
        assert new["态"] == "正"
    finally:
        con.close()

    # 复胀后再用旧的第二把键点一次，仍是同签二胀红（新令未废）
    r3 = 同签开胀("签甲", "键-签甲-复胀后再点")
    assert r3["ok"] is False
    assert r3["错码"] == "幂胀·同签双成"
    assert 读同签五格("签甲")["五格"]["胀缩鼓活令张数"]["活令张数"] == 1


def test_邻签另起请求键改写不了本签证号(数据目录):
    甲 = same_tag_ok(签号="签甲", 请求键="键-甲-首胀")
    乙 = same_tag_ok(签号="签乙", 请求键="键-乙-首胀")

    # 邻签自己也有一张未废令；先作废再用新键复胀到二代
    v = 作废签活令("签乙")
    assert v["ok"]
    rb = 同签开胀("签乙", "键-乙-复胀-二代")
    assert rb["ok"] is True and rb["幂胀世代"] == 2

    # 签甲的证号 / 世代原封不动
    甲导 = 导出幂等证("签甲")
    assert 甲导["行"] == [
        {"签号": "签甲", "令号": 甲["令号"], "幂胀世代": 1, "证号": 甲["证号"]}
    ]

    # 键册按 签号+请求键 严格隔离：乙的键查不到甲，甲的键也不指向乙的证
    con = connect()
    try:
        assert 键册.查键记录(con, "签甲", "键-乙-复胀-二代") is None
        assert 键册.查键记录(con, "签乙", "键-甲-首胀") is None
        乙键 = 键册.查键记录(con, "签乙", "键-乙-复胀-二代")
        assert 乙键["证号"] == rb["证号"] and 乙键["签号"] == "签乙"
        甲键 = 键册.查键记录(con, "签甲", "键-甲-首胀")
        assert 甲键["证号"] == 甲["证号"]
    finally:
        con.close()

    # 五格各自同刻一致
    assert 读同签五格("签甲")["五格"]["囊衡核幂等证位"]["当前证号"] == 甲["证号"]
    assert 读同签五格("签乙")["五格"]["囊衡核幂等证位"]["当前证号"] == rb["证号"]


def test_http_作废复胀导出csv(数据目录):
    same_tag_ok()
    c = TestClient(app)

    r = c.post("/api/同签作废", json={"签号": "签甲"})
    assert r.status_code == 200 and r.json()["ok"] is True

    r = c.post("/api/同签开胀", json={"签号": "签甲", "请求键": "键-http-复胀"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert r.json()["幂胀世代"] == 2

    csv = c.get("/api/幂等证导出", params={"签号": "签甲", "格式": "csv"})
    assert csv.status_code == 200
    text = csv.content.decode("utf-8-sig")
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    assert lines[0] == "签号,令号,幂胀世代,证号"
    assert len(lines) == 3  # 表头 + 两代
