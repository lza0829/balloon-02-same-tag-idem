from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]          # /workspace/backend
REPO = BACKEND.parent                                    # /workspace
SCRIPTS = REPO / "scripts"

for _p in (str(BACKEND), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


@pytest.fixture
def 数据目录(tmp_path, monkeypatch):
    """每个测试一个干净的 SQLite 数据目录，并初始化全部表。"""
    d = tmp_path / "data"
    monkeypatch.setenv("数据目录", str(d))
    monkeypatch.setenv("预置目录", str(REPO / "fixtures"))
    from app.seed import 初始化库

    初始化库()
    return d


@pytest.fixture
def same_tag_ok(数据目录):
    """same_tag_ok 装未废正例：签甲 + 一张未废令 + 一把请求键 + 有效幂等证。"""
    from app.modules.同签幂等胀.same_tag_gate import same_tag_ok as _装配

    return _装配


@pytest.fixture
def same_tag_torn(数据目录):
    """same_tag_torn 装撕证残例：正例之上撕掉当前幂等证。"""
    from app.modules.同签幂等胀.same_tag_gate import same_tag_torn as _装配

    return _装配
