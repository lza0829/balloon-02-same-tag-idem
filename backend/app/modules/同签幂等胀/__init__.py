"""同签幂等胀 · 模块包

接线次序（空桩按此序接）：
1. same_tag_gate.py —— 同签闸：未废前第二次开胀整拒，幂等证四栏，五格同刻读；
2. idem_key_book.py —— 同键册：签号 + 请求键 查记录 / 咬键 / 回绑；
3. live_cmd_col.py  —— 活令列：胀缩鼓活令张数、回指既有令、作废与未废标记。

错码前缀 `幂胀`；同签二胀码名 `同签双成`（幂胀·同签双成）。
"""
from __future__ import annotations

from . import idem_key_book, live_cmd_col
from .same_tag_gate import (
    前缀,
    证列,
    错码_同签双成,
    错码_证残,
    错码_半截,
    错码_整笔错,
    same_tag_ok,
    same_tag_torn,
    同签开胀,
    读同签五格,
    导出幂等证,
    作废签活令,
    撕幂等证,
    灌入半写,
    清理半截,
    确保全部表,
    对账,
)

__all__ = [
    "idem_key_book",
    "live_cmd_col",
    "前缀",
    "证列",
    "错码_同签双成",
    "错码_证残",
    "错码_半截",
    "错码_整笔错",
    "same_tag_ok",
    "same_tag_torn",
    "同签开胀",
    "读同签五格",
    "导出幂等证",
    "作废签活令",
    "撕幂等证",
    "灌入半写",
    "清理半截",
    "确保全部表",
    "对账",
]
