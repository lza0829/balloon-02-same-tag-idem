# -*- coding: utf-8 -*-
"""test_撕幂胀证再胀红.py

撕证残例（same_tag_torn）：正例的当前幂等证被撕掉，活令仍在、键册悬空。
- 五格对账判 `幂胀·证残`、整体红；
- 没有完整幂等证，眉上双成徽禁亮；
- 撕证之后再胀（新请求键）仍整拒，不落新令 / 新证；
- 撕证与再胀交错（真线程）时仍得红，活令永远只有一张。
"""
from __future__ import annotations

import threading
import time

from app.modules.同签幂等胀.same_tag_gate import (
    导出幂等证,
    读同签五格,
    same_tag_torn,
    撕幂等证,
    同签开胀,
)


def test_撕证残例_再胀仍红(数据目录):
    局 = same_tag_torn()
    assert 局["残"] == "撕证"
    assert 局["撕证号"] == 局["证号"]

    五 = 读同签五格("签甲")
    assert 五["整体"] == "红"
    assert 五["错码"] == "幂胀·证残"
    assert 五["对账摘要"]["证残"] >= 1

    格 = 五["五格"]
    # 活令还在、未废标记还在，但证位已空
    assert 格["胀缩鼓活令张数"]["活令张数"] == 1
    assert 格["囊签未废标记"]["未废标记"] is True
    assert 格["囊衡核幂等证位"]["证位数"] == 0
    assert 格["囊衡核幂等证位"]["当前证号"] is None
    # 无证不亮双成徽
    assert 格["囊眉首双成徽"]["徽亮"] is False
    assert 格["囊眉首双成徽"]["徽态"] == "灭"

    # 证已被物理撕掉，导出里本签没有证行
    assert 导出幂等证("签甲")["行"] == []

    # 撕证后再胀：仍红、整拒、失败闭
    r = 同签开胀("签甲", "键-签甲-撕证后再胀-甲")
    assert r["ok"] is False
    assert r["错码"].startswith("幂胀")
    assert r["错码"] in ("幂胀·证残", "幂胀·同签双成")
    # 实现里对账优先判证残
    assert r["错码"] == "幂胀·证残"

    # 状态纹丝不动：仍一张活令、仍无证
    五后 = 读同签五格("签甲")
    assert 五后["五格"]["胀缩鼓活令张数"]["活令张数"] == 1
    assert 五后["整体"] == "红"
    assert 导出幂等证("签甲")["行"] == []


def test_撕证与再胀交错仍得红(数据目录):
    """真线程交错：一边反复撕（已是残例则幂等返回），一边用新键反复再胀。

    所有开胀要么撞证残、要么撞同签双成；任何路径都不允许提交第二张活令。
    """
    same_tag_torn()
    停止 = threading.Event()
    结果: list[dict] = []
    锁 = threading.Lock()

    def 撕工():
        i = 0
        while not 停止.is_set():
            i += 1
            撕幂等证("签甲")  # 无证可撕时返回 ok:False，不抛
            time.sleep(0)

    def 胀工(worker: int):
        i = 0
        while not 停止.is_set():
            i += 1
            r = 同签开胀("签甲", f"键-交错-工{worker}-{i}-{threading.get_ident()}")
            with 锁:
                结果.append(r)
            time.sleep(0)

    t1 = threading.Thread(target=撕工, daemon=True)
    ts = [threading.Thread(target=胀工, args=(w,), daemon=True) for w in range(3)]
    t1.start()
    for t in ts:
        t.start()
    threading.Event().wait(1.5)
    停止.set()
    t1.join(timeout=10)
    for t in ts:
        t.join(timeout=10)

    assert 结果, "交错期间应当有开胀尝试"
    for r in 结果:
        assert r["ok"] is False, f"交错中出现了成功开胀：{r}"
        assert r["错码"].startswith("幂胀")
    # 关键不变量：活令始终一张，双成不成立
    五 = 读同签五格("签甲")
    assert 五["五格"]["胀缩鼓活令张数"]["活令张数"] == 1
    assert 五["五格"]["囊眉首双成徽"]["徽亮"] is False
    assert 五["整体"] == "红"


def test_撕证后清半截不能愈合撕证(数据目录):
    from app.modules.同签幂等胀.same_tag_gate import 清理半截

    same_tag_torn()
    清理半截("签甲")
    r = 同签开胀("签甲", "键-签甲-撕证清半截后")
    assert r["ok"] is False
    assert r["错码"] == "幂胀·证残"
