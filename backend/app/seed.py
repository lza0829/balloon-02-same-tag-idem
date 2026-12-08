from __future__ import annotations

import os
from pathlib import Path

from app.db import connect, data_dir


DDL = """
CREATE TABLE IF NOT EXISTS 元(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS 宿页仓(
  仓号 TEXT PRIMARY KEY, 总页 INTEGER, 空闲页 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 客机囊签(
  签号 TEXT PRIMARY KEY, 机号 TEXT, 名文 TEXT, 现囊页 INTEGER, 态 TEXT,
  未废标记 INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS 水位钉板(
  钉号 TEXT PRIMARY KEY, 签号 TEXT, 目标页 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 胀缩鼓(
  令号 TEXT PRIMARY KEY, 签号 TEXT, 方向 TEXT, 页数 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 归还笺廊(
  笺号 TEXT PRIMARY KEY, 令号 TEXT, 页数 INTEGER, 态 TEXT
);
CREATE TABLE IF NOT EXISTS 可分账(
  账号 TEXT PRIMARY KEY, 签号 TEXT, 可分页 INTEGER, 已回写 INTEGER, 态 TEXT,
  字节估 INTEGER NOT NULL DEFAULT 0, 估态 TEXT NOT NULL DEFAULT '常'
);
CREATE TABLE IF NOT EXISTS 空桩名录(名 TEXT PRIMARY KEY);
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

STUBS = [
        "胀令半截回滚",
        "同签幂等胀",
        "双令争签互斥",
        "离线拒胀缩",
        "跨仓串页禁",
        "囊世代钉",
        "空闲顶格拒胀",
        "归还超时作废",
        "囊账哈希核",
        "只读囊签禁改",
        "序空洞搁置",
        "忙点拒缩",
        "邻机禁借页",
        "胀令半截收口",
        "维护冻囊写",
        "宿页容量钉",
        "封印拒开胀",
        "机迁囊位",
        "悬空归还收口",
        "胀缩热切",
        "水位继承闸",
        "同票囊核",
]


def 预置目录() -> Path:
    return Path(os.environ.get("预置目录", str(Path(__file__).resolve().parents[2] / "fixtures")))


def 初始化库() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    con = connect()
    con.executescript(DDL)
    # 旧库平滑迁移：补齐同签幂等胀需要的列与活令列视图
    from app.modules.同签幂等胀 import live_cmd_col as 活列
    from app.modules.同签幂等胀.same_tag_gate import _迁移可分账列
    活列.确保活令列(con)
    _迁移可分账列(con)
    for name in STUBS:
        con.execute("INSERT OR IGNORE INTO 空桩名录(名) VALUES (?)", (name,))
    con.execute("INSERT OR IGNORE INTO 元(键,值) VALUES ('囊面世代','0')")
    con.commit()
    con.close()
