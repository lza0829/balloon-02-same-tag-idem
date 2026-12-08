import React, { useCallback, useEffect, useMemo, useState } from "react";

const STAGES = [
  { id: "囊眉首", hint: "卸净、灌仓、挂签" },
  { id: "同签幂等", hint: "同签未废二胀整拒 · 幂等证四栏 · 五格同刻并排" },
  { id: "宿页仓", hint: "宿主机页池" },
  { id: "客机囊签", hint: "客机气囊名册" },
  { id: "水位钉板", hint: "目标水位" },
  { id: "胀缩鼓", hint: "胀缩令下发" },
  { id: "归还笺廊", hint: "客机归还页" },
  { id: "可分账", hint: "宿侧可分回写" },
  { id: "囊衡核", hint: "四位同票核对" },
];

async function api(path, opts) {
  const r = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  return r.json();
}

function say(path, r) {
  if (!r) return { text: "无应答", bad: true };
  if (r.ok === false && r.err) return { text: r.err, bad: true };
  if (path === "/囊面卸净") return { text: `囊面已卸净 · 世代 ${r.囊面世代 ?? "—"}` };
  if (path === "/灌入宿页") return { text: r.msg || `宿页仓 ${r.仓号} · 空闲 ${r.空闲页}` };
  if (path === "/挂客机囊签") return { text: r.msg || `已挂囊签 ${r.挂入 ?? ""}`.trim() };
  if (path === "/钉目标水位") return { text: `水位钉 ${r.钉号} · 目标 ${r.目标页} 页` };
  if (path === "/下发胀令") return { text: `胀令 ${r.令号} · 归还 ${r.页数} 页` };
  if (path === "/宿侧可分回写") {
    const pass = r.囊衡核?.通过;
    return {
      text: `回写 ${r.已回写} 页 · 空闲 ${r.空闲页} · ${pass ? "囊衡核通过" : "囊衡核未齐"}`,
      bad: !pass,
    };
  }
  if (path === "/零一主链") {
    const pass = r.囊衡核?.通过;
    return {
      text: pass ? `主链跑通 · 签 ${r.囊衡核?.签号 || ""}` : (r.err || "主链未齐"),
      bad: !pass,
    };
  }
  return { text: "已完成", bad: false };
}

function Sheet({ rows, cols }) {
  if (!rows?.length) return <p className="empty">这一站还没有行</p>;
  return (
    <div className="sheet">
      <table>
        <thead>
          <tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>{cols.map((c) => <td key={c}>{String(row[c] ?? "")}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function fmtBytes(n) {
  const v = Number(n || 0);
  if (v >= 1024 * 1024) return `${(v / 1024 / 1024).toFixed(2)} MiB`;
  if (v >= 1024) return `${(v / 1024).toFixed(1)} KiB`;
  return `${v} B`;
}

function CellCard({ title, value, sub, tone = "", red = false, lit = false }) {
  const cls = ["cell-card", red ? "red" : "", tone ? `tone-${tone}` : "", lit ? "lit" : ""]
    .filter(Boolean)
    .join(" ");
  return (
    <div className={cls}>
      <div className="cell-title">{title}</div>
      <div className="cell-value">{value}</div>
      {sub ? <div className="cell-sub">{sub}</div> : null}
    </div>
  );
}

function 同签Panel({ wu, certs, tag, csvHref }) {
  if (!wu) return <p className="empty">加载中…（先在左侧「布正例」或点「读五格」）</p>;
  const g = wu.五格 || {};
  const mark = g["囊签未废标记"] || {};
  const live = g["胀缩鼓活令张数"] || {};
  const acc = g["可分账字节估"] || {};
  const certSlot = g["囊衡核幂等证位"] || {};
  const badge = g["囊眉首双成徽"] || {};
  const red = wu.整体 === "红";
  return (
    <div className="tongqian">
      <div className={`verdict-banner ${red ? "red" : "green"}`}>
        <strong>{red ? "红 · 整笔对账未过" : "绿 · 五格同刻一致"}</strong>
        {wu.错码 ? <span className="verdict-code">{wu.错码}</span> : null}
        <span className="verdict-tag">签号 {wu.签号 || tag}</span>
      </div>
      <div className="five-grid">
        <CellCard
          title="① 客机囊签 · 未废标记"
          value={mark.未废标记 ? "未废" : "已废"}
          sub={`签态 ${mark.签态 ?? "—"}`}
          tone={mark.未废标记 ? "ok" : "no"}
        />
        <CellCard
          title="② 胀缩鼓 · 活令张数"
          value={String(live.活令张数 ?? "—")}
          sub={(live.活令 || []).map((c) => c.令号).join("、") || "无活令"}
          red={(live.活令张数 || 0) > 1}
        />
        <CellCard
          title="③ 可分账 · 字节估"
          value={fmtBytes(acc.字节估)}
          sub={`${acc.可分页合计 ?? 0} 页 × ${acc.页字节 ?? 4096} B${acc.红估 ? " · 红估" : ""}`}
          red={!!acc.红估}
        />
        <CellCard
          title="④ 囊衡核 · 幂等证位"
          value={certSlot.当前证号 || "空位"}
          sub={`世代 ${certSlot.当前世代 ?? "—"} · 证位 ${certSlot.证位数 ?? 0} · 活令数列 ${certSlot.活令数列 ?? "—"}`}
          tone={certSlot.证位数 ? "ok" : "no"}
        />
        <CellCard
          title="⑤ 囊眉首 · 双成徽"
          value={badge.徽亮 ? "亮红" : "灭"}
          sub={badge.依据 || badge.徽态 || ""}
          red={!!badge.徽亮}
          lit={!!badge.徽亮}
        />
      </div>
      <div className="cert-head">
        <h3>幂等证四栏（签号 · 令号 · 幂胀世代 · 证号）</h3>
        <a className="csv-link" href={csvHref} download="幂等证四栏.csv">导出 CSV</a>
      </div>
      <Sheet rows={certs?.行 || []} cols={["签号", "令号", "幂胀世代", "证号"]} />
      <p className="hint drill-hint">
        真线程对撞：<code>python scripts/同签双开真撞.py</code>　·　半写灌与咬键即杀：
        <code>python scripts/幂胀证半写灌.py</code>
      </p>
    </div>
  );
}

export default function App() {
  const [stage, setStage] = useState("囊眉首");
  const [data, setData] = useState(null);
  const [flash, setFlash] = useState({ text: "", bad: false });

  // 同签幂等工位
  const [tag, setTag] = useState("签甲");
  const [reqKey, setReqKey] = useState("键-签甲-首胀");
  const [wu, setWu] = useState(null);
  const [certs, setCerts] = useState(null);
  const [drillMsg, setDrillMsg] = useState({ text: "", bad: false });

  const keyParams = useCallback((t = tag, extra = {}) => {
    const p = new URLSearchParams({ 签号: t, ...extra });
    return p.toString();
  }, [tag]);

  const loadWu = useCallback(async (t = tag) => {
    const q = new URLSearchParams({ 签号: t });
    const [w, c] = await Promise.all([
      api(`/同签五格?${q.toString()}`),
      api(`/幂等证导出?${q.toString()}`),
    ]);
    setWu(w);
    setCerts(c);
  }, [tag]);

  useEffect(() => {
    if (stage === "同签幂等") loadWu();
  }, [stage, loadWu]);

  const freshKey = () => `键-手测-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;

  const drill = async (path, body, okText) => {
    setDrillMsg({ text: "处理中…", bad: false });
    const r = await api(path, { method: "POST", body: JSON.stringify(body ?? { 签号: tag }) });
    if (r?.ok === false) {
      setDrillMsg({ text: `${r.错码 || "整拒"}｜${r.err || ""}`, bad: true });
    } else {
      setDrillMsg({ text: okText || r.msg || "完成", bad: false });
    }
    await loadWu();
    return r;
  };

  const load = useCallback(async () => {
    const d = await api("/总览");
    setData(d);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (path, body) => {
    const r = await api(path, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    });
    setFlash(say(path, r));
    await load();
  };

  const 核 = data?.囊衡核;
  const stageMeta = STAGES.find((s) => s.id === stage);

  let ops = <p className="hint">本站以表格为主；操作在囊眉首或对应工位。</p>;
  if (stage === "囊眉首") {
    ops = (
      <div className="ops">
        <button className="primary" onClick={() => act("/囊面卸净")}>囊面卸净</button>
        <button onClick={() => act("/灌入宿页")}>灌入宿页</button>
        <button onClick={() => act("/挂客机囊签")}>挂客机囊签</button>
        <button onClick={() => act("/零一主链")}>一键主链</button>
      </div>
    );
  } else if (stage === "水位钉板") {
    ops = (
      <div className="ops">
        <button className="primary" onClick={() => act("/钉目标水位", { 目标页: 512 })}>钉目标水位</button>
      </div>
    );
  } else if (stage === "胀缩鼓") {
    ops = (
      <div className="ops">
        <button className="primary" onClick={() => act("/下发胀令")}>下发胀令</button>
      </div>
    );
  } else if (stage === "可分账") {
    ops = (
      <div className="ops">
        <button className="primary" onClick={() => act("/宿侧可分回写")}>宿侧可分回写</button>
      </div>
    );
  } else if (stage === "同签幂等") {
    const csvHref = `/api/幂等证导出?${keyParams(tag, { 格式: "csv" })}`;
    ops = (
      <div className="ops drill-ops">
        <label className="field">
          <span>签号</span>
          <input value={tag} onChange={(e) => setTag(e.target.value)} placeholder="签甲" />
        </label>
        <label className="field">
          <span>请求键（同键重放用）</span>
          <input value={reqKey} onChange={(e) => setReqKey(e.target.value)} />
        </label>
        <div className="step-group">
          <p className="step-label">手测顺序</p>
          <button className="primary" onClick={() => drill("/同签演练种子", { 签号: tag }, `① 已布未废正例：${tag} 首胀一次，证已落`)}>
            ① 先胀一次（布正例 same_tag_ok）
          </button>
          <button className="danger" onClick={() => { const k = freshKey(); setReqKey(k); drill("/同签开胀", { 签号: tag, 请求键: k }); }}>
            ② 同签再点·新键看红（整拒）
          </button>
          <button onClick={() => drill("/同签开胀", { 签号: tag, 请求键: reqKey }, "③ 同键命中，幂等回绑既有令/证")}>
            ③ 同键重放（回绑，不发新令）
          </button>
          <button onClick={() => loadWu()}>④ 读幂等证 / 刷五格</button>
          <button onClick={() => drill("/幂胀灌半写", { 签号: tag }, "⑤ 已灌入半写键行，五格应判红")}>
            ⑤ 制造半写（灌半写）
          </button>
          <button onClick={() => drill("/幂胀半截清", { 签号: tag }, "⑥ 半截已清，五格恢复一致")}>
            ⑥ 半截清（test_幂胀证半截清）
          </button>
          <button onClick={() => drill("/同签作废", { 签号: tag }, "⑦ 活令已作废，旧证作废")}>
            ⑦ 废令（作废活令）
          </button>
          <button className="primary" onClick={() => { const k = freshKey(); setReqKey(k); drill("/同签开胀", { 签号: tag, 请求键: k }, "⑧ 废后复胀成功，世代 +1，转绿"); }}>
            ⑧ 废令后再胀·新键转绿
          </button>
          <button className="danger" onClick={() => drill("/幂等证撕", { 签号: tag }, "⑨ 幂等证已撕掉，证位变空")}>
            ⑨ 撕幂胀证（same_tag_torn）
          </button>
          <button className="danger" onClick={() => { const k = freshKey(); setReqKey(k); drill("/同签开胀", { 签号: tag, 请求键: k }); }}>
            ⑩ 撕证后再胀·新键看红
          </button>
        </div>
        <a className="csv-link block" href={csvHref} download="幂等证四栏.csv">导出幂胀世代四栏 CSV</a>
      </div>
    );
  }

  const panel = useMemo(() => {
    if (stage === "同签幂等") {
      const csvHref = `/api/幂等证导出?${keyParams(tag, { 格式: "csv" })}`;
      return <同签Panel wu={wu} certs={certs} tag={tag} csvHref={csvHref} />;
    }
    if (!data) return <p className="empty">加载中…</p>;
    if (stage === "囊眉首") {
      return (
        <div className="meters">
          <div className="meter"><span>宿页仓</span><strong>{data.宿页?.length ?? 0}</strong></div>
          <div className="meter"><span>囊签</span><strong>{data.囊签?.length ?? 0}</strong></div>
          <div className="meter"><span>胀令</span><strong>{data.胀缩?.length ?? 0}</strong></div>
          <div className={`meter ${核?.通过 ? "ok" : "no"}`}><span>囊衡核</span><strong>{核?.通过 ? "通过" : "未齐"}</strong></div>
        </div>
      );
    }
    if (stage === "宿页仓") return <Sheet rows={data.宿页} cols={["仓号", "总页", "空闲页", "态"]} />;
    if (stage === "客机囊签") return <Sheet rows={data.囊签} cols={["签号", "机号", "名文", "现囊页", "态"]} />;
    if (stage === "水位钉板") return <Sheet rows={data.水位} cols={["钉号", "签号", "目标页", "态"]} />;
    if (stage === "胀缩鼓") return <Sheet rows={data.胀缩} cols={["令号", "签号", "方向", "页数", "态"]} />;
    if (stage === "归还笺廊") return <Sheet rows={data.归还} cols={["笺号", "令号", "页数", "态"]} />;
    if (stage === "可分账") return <Sheet rows={data.可分} cols={["账号", "签号", "可分页", "已回写", "态"]} />;
    if (stage === "囊衡核") {
      return (
        <div className="meters">
          <div className={`meter ${核?.水位已钉 ? "ok" : "no"}`}><span>水位已钉</span><strong>{核?.水位已钉 ? "是" : "否"}</strong></div>
          <div className={`meter ${核?.胀令已成 ? "ok" : "no"}`}><span>胀令已成</span><strong>{核?.胀令已成 ? "是" : "否"}</strong></div>
          <div className={`meter ${核?.归还已入 ? "ok" : "no"}`}><span>归还已入</span><strong>{核?.归还已入 ? "是" : "否"}</strong></div>
          <div className={`meter ${核?.可分已回写 ? "ok" : "no"}`}><span>可分已回写</span><strong>{核?.可分已回写 ? "是" : "否"}</strong></div>
          <div className={`meter ${核?.通过 ? "ok" : "no"}`}><span>核对</span><strong>{核?.通过 ? "通过" : (核?.原因 || "未齐")}</strong></div>
        </div>
      );
    }
    return null;
  }, [data, stage, 核, wu, certs, tag, keyParams]);

  return (
    <div className="app">
      <header className="brand">
        <h1>气囊</h1>
        <p>目标水位钉 → 气囊胀缩 → 客机页归还 → 宿主机可分回写 → 气囊账与可用页对拍</p>
      </header>
      <nav className="word-nav">
        {STAGES.map((s) => (
          <button key={s.id} className={stage === s.id ? "on" : ""} onClick={() => setStage(s.id)}>
            {s.id}
          </button>
        ))}
      </nav>
      <div className="main">
        <aside className="ops-col">
          <h2>{stage}</h2>
          <p className="hint">{stageMeta?.hint}</p>
          {ops}
          {flash.text ? <div className={`flash ${flash.bad ? "bad" : ""}`}>{flash.text}</div> : null}
          {stage === "同签幂等" && drillMsg.text
            ? <div className={`flash ${drillMsg.bad ? "bad" : "ok-flash"}`}>{drillMsg.text}</div>
            : null}
        </aside>
        <section className="sheet-col">{panel}</section>
      </div>
    </div>
  );
}
