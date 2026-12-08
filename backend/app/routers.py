from __future__ import annotations

import csv
import io
from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel

from app import service
from app.modules.同签幂等胀 import same_tag_gate as 幂胀

api = APIRouter(prefix="/api")


class 水位体(BaseModel):
    签号: str | None = None
    目标页: int = 512


class 签号体(BaseModel):
    签号: str | None = None


class 同签开胀体(BaseModel):
    签号: str
    请求键: str
    页数: int | None = None


class 撕证体(BaseModel):
    签号: str = "签甲"
    证号: str | None = None


@api.get("/健康")
def 健康():
    return {"ok": True, "名": "气囊"}


@api.get("/总览")
def 总览():
    return service.总览()


@api.get("/囊衡核")
def 囊衡核():
    return service.囊衡核()


@api.post("/囊面卸净")
def 囊面卸净():
    return service.囊面卸净()


@api.post("/灌入宿页")
def 灌入宿页():
    return service.灌入宿页()


@api.post("/挂客机囊签")
def 挂客机囊签():
    return service.挂客机囊签()


@api.post("/钉目标水位")
def 钉目标水位(body: 水位体 = 水位体()):
    return service.钉目标水位(body.签号, body.目标页)


@api.post("/下发胀令")
def 下发胀令(body: 签号体 = 签号体()):
    return service.下发胀令(body.签号)


@api.post("/宿侧可分回写")
def 宿侧可分回写(body: 签号体 = 签号体()):
    return service.宿侧可分回写(body.签号)


@api.post("/零一主链")
def 零一主链():
    return service.零一主链()


# --------------------------------------------------------------------------- #
# 同签幂等胀（02-same-tag-idem）
# --------------------------------------------------------------------------- #
@api.post("/同签演练种子")
def 同签演练种子(body: 签号体 = 签号体()):
    """装配未废正例：签甲 + 一张未废令 + 一把请求键 + 一张有效幂等证。"""
    return 幂胀.same_tag_ok(签号=body.签号 or "签甲")


@api.post("/同签开胀")
def 同签开胀(body: 同签开胀体):
    """同签开胀：同签未废前第二次整拒（幂胀·同签双成）；同键回绑既有证。"""
    return 幂胀.同签开胀(body.签号, body.请求键, body.页数)


@api.get("/同签五格")
def 同签五格(签号: str = "签甲"):
    """五格并排同刻读：未废标记 / 活令张数 / 字节估 / 证位 / 双成徽。"""
    return 幂胀.读同签五格(签号)


@api.get("/幂等证导出")
def 幂等证导出(签号: str | None = None, 格式: str = "json"):
    """导出幂等证四栏：签号、令号、幂胀世代、证号。"""
    data = 幂胀.导出幂等证(签号)
    if 格式 == "csv":
        buf = io.StringIO()
        buf.write("﻿")  # 便于 Excel 识别 UTF-8
        w = csv.writer(buf)
        w.writerow(data["列"])
        for r in data["行"]:
            w.writerow([r[c] for c in data["列"]])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": (
                    "attachment; filename=idem-cert-four-columns.csv; "
                    f"filename*=UTF-8''{quote('幂等证四栏.csv')}"
                )
            },
        )
    return data


@api.post("/同签作废")
def 同签作废(body: 签号体 = 签号体()):
    """作废该签当前未废活令，旧证作废；之后另起请求键复胀转绿。"""
    return 幂胀.作废签活令(body.签号 or "签甲")


@api.post("/幂等证撕")
def 幂等证撕(body: 撕证体 = 撕证体()):
    """撕掉当前幂等证（残例）；撕后再胀失败闭仍红。"""
    return 幂胀.撕幂等证(body.签号, body.证号)


@api.post("/幂胀灌半写")
def 幂胀灌半写(body: 签号体 = 签号体()):
    """灌入一行半写键行（演练用，对应 scripts/幂胀证半写灌.py）。"""
    return 幂胀.灌入半写(body.签号 or "签甲")


@api.post("/幂胀半截清")
def 幂胀半截清(body: 签号体 = 签号体()):
    """清掉半写残行，恢复五格一致。"""
    return 幂胀.清理半截(body.签号)
