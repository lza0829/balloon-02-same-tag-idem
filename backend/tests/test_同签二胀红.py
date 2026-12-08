# -*- coding: utf-8 -*-
"""test_同签二胀红.py

钉死第一条对错：同一张客机囊签的第一张活令未废前，第二次开胀必须整拒。

校验：
- 拒绝错码为 `幂胀·同签双成`（前缀「幂胀」，码名「同签双成」）；
- 整拒不落任何新令 / 新证 / 新键；活令张数仍为一，未废标记仍在；
- 没有真实双成时，囊眉首双成徽禁亮；
- 同键重放走幂等回绑，不发第二张；
- HTTP 面同样整拒，五格同刻可读。
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.db import connect
from app.modules.同签幂等胀 import idem_key_book as 键册
from app.modules.同签幂等胀.same_tag_gate import (
    错码_同签双成,
    导出幂等证,
    读同签五格,
    same_tag_ok,
    同签开胀,
)


def test_同签二胀必须整拒(数据目录):
    局 = same_tag_ok()
    assert 局["签号"] == "签甲"
    assert 局["幂胀世代"] == 1
    assert 局["令号"] and 局["证号"] and 局["请求键"]

    r = 同签开胀("签甲", "键-签甲-第二下-新请求键")

    # —— 整拒：错码、前缀、码名 ——
    assert r["ok"] is False
    assert r["错码"] == 错码_同签双成 == "幂胀·同签双成"
    assert r["code"] == "同签双成"
    assert r["码前缀"] == "幂胀"
    assert r["err"].startswith("幂胀") and "同签双成" in r["err"]
    assert r["既有令号"] == 局["令号"]

    # —— 世界没有被第二次开胀污染 ——
    五 = 读同签五格("签甲")
    assert 五["整体"] == "绿"  # 被拒的动作不破坏既存正例
    assert 五["错码"] is None
    格 = 五["五格"]
    assert 格["囊签未废标记"]["未废标记"] is True
    assert 格["囊签未废标记"]["标记文案"] == "未废"
    assert 格["胀缩鼓活令张数"]["活令张数"] == 1
    assert 格["胀缩鼓活令张数"]["活令"][0]["令号"] == 局["令号"]
    assert 格["囊衡核幂等证位"]["当前证号"] == 局["证号"]
    assert 格["囊衡核幂等证位"]["当前世代"] == 1
    assert 格["囊衡核幂等证位"]["活令数列"] == 1
    # 没有幂等证意义上的双成，眉上双成徽禁亮
    assert 格["囊眉首双成徽"]["徽亮"] is False
    assert 格["囊眉首双成徽"]["徽态"] == "灭"
    # 未发生双成，可分账不画红估
    assert 格["可分账字节估"]["红估"] is False
    assert 格["可分账字节估"]["估态"] == "常"
    assert 格["可分账字节估"]["字节估"] == 128 * 4096

    # —— 幂等证四栏导出仍只有首证一行 ——
    导 = 导出幂等证("签甲")
    assert 导["列"] == ["签号", "令号", "幂胀世代", "证号"]
    assert len(导["行"]) == 1
    assert 导["行"][0] == {
        "签号": "签甲",
        "令号": 局["令号"],
        "幂胀世代": 1,
        "证号": 局["证号"],
    }

    # —— 同键册用 签号+请求键 仍只查得到首键，第二下没咬进册 ——
    con = connect()
    try:
        键行 = 键册.键记录列表(con, "签甲")
        assert {k["请求键"] for k in 键行} == {局["请求键"]}
        assert 键册.查键记录(con, "签甲", 局["请求键"])["证号"] == 局["证号"]
        assert 键册.查键记录(con, "签甲", "键-签甲-第二下-新请求键") is None
    finally:
        con.close()


def test_同键重放走回绑不发新令(数据目录):
    局 = same_tag_ok()
    r = 同签开胀("签甲", 局["请求键"])
    assert r["ok"] is True
    assert r["幂等回绑"] is True
    assert r["证号"] == 局["证号"]
    assert r["令号"] == 局["令号"]
    assert r["幂胀世代"] == 1

    五 = 读同签五格("签甲")
    assert 五["五格"]["胀缩鼓活令张数"]["活令张数"] == 1
    assert len(导出幂等证("签甲")["行"]) == 1


def test_http_同签二胀同样整拒(数据目录):
    same_tag_ok()
    from app.main import app

    c = TestClient(app)
    r = c.post("/api/同签开胀", json={"签号": "签甲", "请求键": "键-http-第二胀"})
    assert r.status_code == 200
    b = r.json()
    assert b["ok"] is False
    assert b["错码"] == "幂胀·同签双成"
    assert b["code"] == "同签双成"

    g = c.get("/api/同签五格", params={"签号": "签甲"})
    assert g.status_code == 200
    格 = g.json()["五格"]
    assert 格["胀缩鼓活令张数"]["活令张数"] == 1
    assert 格["囊眉首双成徽"]["徽亮"] is False

    d = c.get("/api/幂等证导出", params={"签号": "签甲"})
    assert d.status_code == 200
    assert d.json()["列"] == ["签号", "令号", "幂胀世代", "证号"]
    assert len(d.json()["行"]) == 1


def test_缺请求键也整拒(数据目录):
    same_tag_ok()
    r = 同签开胀("签甲", "   ")
    assert r["ok"] is False
    assert r["错码"].startswith("幂胀")
    assert 读同签五格("签甲")["五格"]["胀缩鼓活令张数"]["活令张数"] == 1
