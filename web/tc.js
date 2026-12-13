(() => {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const elSvg = (tag, attrs = {}, text = "") => {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
    if (text) n.textContent = text;
    return n;
  };

  /* 1. Filter & search for the 12 verified rulings */
  const rulingsGrid = document.getElementById("tc-grid");
  const rulingBtns = Array.from(document.querySelectorAll("[data-tc-filter]"));
  const rulingSearch = document.getElementById("tc-search");
  let activeGroup = "all";

  function applyRulingFilter() {
    if (!rulingsGrid) return;
    const q = (rulingSearch ? rulingSearch.value : "").trim().toLowerCase();
    for (const card of rulingsGrid.querySelectorAll(".tc-card")) {
      const okGroup = activeGroup === "all" || card.dataset.tcGroup === activeGroup;
      const okQuery = !q || (card.dataset.tcSearch || "").includes(q);
      card.hidden = !(okGroup && okQuery);
    }
  }

  for (const btn of rulingBtns) {
    btn.addEventListener("click", () => {
      activeGroup = btn.dataset.tcFilter || "all";
      for (const b of rulingBtns) {
        const on = b === btn;
        b.classList.toggle("is-on", on);
        b.setAttribute("aria-pressed", String(on));
      }
      applyRulingFilter();
    });
  }
  if (rulingSearch) rulingSearch.addEventListener("input", applyRulingFilter);

  /* 2. Filter & search for the 57 precedents table */
  const precTable = document.getElementById("tcp-table");
  const precBtns = Array.from(document.querySelectorAll("[data-prec-filter]"));
  const precSearch = document.getElementById("prec-search");
  let activePrecCat = "all";

  function applyPrecFilter() {
    if (!precTable) return;
    const q = (precSearch ? precSearch.value : "").trim().toLowerCase();
    for (const row of precTable.querySelectorAll("tbody tr")) {
      const cats = (row.dataset.precCats || "").split(" ");
      const okCat = activePrecCat === "all" || cats.includes(activePrecCat);
      const okQuery = !q || (row.dataset.precSearch || "").includes(q);
      row.hidden = !(okCat && okQuery);
    }
  }

  for (const btn of precBtns) {
    btn.addEventListener("click", () => {
      activePrecCat = btn.dataset.precFilter || "all";
      for (const b of precBtns) {
        const on = b === btn;
        b.classList.toggle("is-on", on);
        b.setAttribute("aria-pressed", String(on));
      }
      applyPrecFilter();
    });
  }
  if (precSearch) precSearch.addEventListener("input", applyPrecFilter);

  /* 3. Copy CLI command button */
  for (const btn of document.querySelectorAll(".tc-cli .cli-copy")) {
    btn.addEventListener("click", async () => {
      const cmd = btn.getAttribute("data-copy") || "";
      if (!cmd) return;
      try {
        await navigator.clipboard.writeText(cmd);
        const prev = btn.textContent;
        btn.textContent = "Copiado";
        setTimeout(() => { btn.textContent = prev; }, 1400);
      } catch {
        /* clipboard unavailable */
      }
    });
  }

  function showTip(tip, stage, ev, title, body) {
    if (!tip || !stage) return;
    tip.replaceChildren();
    const st = document.createElement("strong");
    st.textContent = title;
    const sp = document.createElement("span");
    sp.textContent = body;
    tip.append(st, sp);
    tip.hidden = false;
    tip.setAttribute("aria-hidden", "false");
    const rect = stage.getBoundingClientRect();
    const x = Math.min(Math.max(10, ev.clientX - rect.left + 12), Math.max(10, rect.width - 295));
    const y = Math.max(8, ev.clientY - rect.top - 58);
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
  }

  function hideTip(tip) {
    if (!tip) return;
    tip.hidden = true;
    tip.setAttribute("aria-hidden", "true");
  }

  function flashEl(el) {
    if (!el) return;
    el.classList.remove("is-flash");
    void el.offsetWidth;
    el.classList.add("is-flash");
    setTimeout(() => el.classList.remove("is-flash"), 2000);
  }

  /* 4. Interactive broadsheet arc diagram: 12 TC rulings <-> SPIJ target norms */
  function drawArcMap(tc) {
    const svg = document.getElementById("tcm-svg");
    const tip = document.getElementById("tcm-tip");
    if (!svg) return;
    const stage = svg.parentElement;

    const W = 760;
    const H = 320;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.replaceChildren();

    const groups = [
      { key: "expulsa", label: "EXPULSAN TEXTO", tone: "alert" },
      { key: "precedente", label: "PRECEDENTES", tone: "amber" },
      { key: "other", label: "CONTROL / INTERPRETATIVAS", tone: "live" },
    ];
    const buckets = {
      expulsa: tc.rulings.filter((r) => r.group === "expulsa"),
      precedente: tc.rulings.filter((r) => r.group === "precedente"),
      other: tc.rulings.filter((r) => r.group !== "expulsa" && r.group !== "precedente"),
    };

    const padX = 16;
    const gapGroup = 18;
    const totalRulings = tc.rulings.length || 1;
    const usableW = W - padX * 2 - gapGroup * 2;
    const topY = 50;
    const pillH = 26;

    const rulingPos = new Map();
    let curX = padX;
    for (const g of groups) {
      const list = buckets[g.key];
      const wGroup = (usableW * list.length) / totalRulings;
      svg.append(
        elSvg("text", { x: curX, y: 18, class: "tcm-group-lbl" }, `${g.label} ${list.length}`),
        elSvg("line", { x1: curX, y1: 24, x2: curX + wGroup, y2: 24, class: "tcm-rule-line" }),
      );
      const step = wGroup / Math.max(1, list.length);
      list.forEach((r, idx) => {
        const cx = curX + step * (idx + 0.5);
        rulingPos.set(r.id, { x: cx, y: topY + pillH, r });
      });
      curX += wGroup + gapGroup;
    }

    const normTargets = [
      { id: "LEY-27785", label: "Ley 27785" },
      { id: "LEY-30057", label: "Ley 30057" },
      { id: "CON-1993", label: "Const. 1993" },
      { id: "LEY-31307", label: "Ley 31307" },
      { id: "LEY-28301", label: "LOTC 28301" },
      { id: "LEY-30220", label: "Ley 30220" },
      { id: "DS-003-97-TR", label: "LPCL 728" },
      { id: "OUTSIDE", label: "Otras / TUO" },
    ];
    const normMap = new Map(normTargets.map((n) => [n.id, { ...n, count: 0, rulings: [] }]));

    const links = [];
    for (const r of tc.rulings) {
      const targets = (r.corpusNorms || []).filter((id) => normMap.has(id));
      const use = targets.length ? targets : ["OUTSIDE"];
      for (const nid of use) {
        const nm = normMap.get(nid);
        nm.count += 1;
        nm.rulings.push(r.id);
        links.push({ ruling: r, normId: nid });
      }
    }

    const activeNorms = normTargets.map((n) => normMap.get(n.id)).filter((n) => n.count > 0);
    const botY = 244;
    const boxH = 48;
    const boxGap = 8;
    const boxW = (W - padX * 2 - boxGap * (activeNorms.length - 1)) / activeNorms.length;
    const normPos = new Map();
    activeNorms.forEach((n, idx) => {
      const x = padX + idx * (boxW + boxGap);
      normPos.set(n.id, { x, cx: x + boxW / 2, y: botY, w: boxW, n });
    });

    const arcLayer = elSvg("g", { class: "tcm-arcs" });
    const nodeLayer = elSvg("g", { class: "tcm-nodes" });
    svg.append(arcLayer, nodeLayer);

    const arcEls = [];
    for (const lk of links) {
      const p1 = rulingPos.get(lk.ruling.id);
      const p2 = normPos.get(lk.normId);
      if (!p1 || !p2) continue;
      const dy = (p2.y - p1.y) * 0.52;
      const d = `M ${p1.x.toFixed(1)} ${p1.y.toFixed(1)} C ${p1.x.toFixed(1)} ${(p1.y + dy).toFixed(1)}, ${p2.cx.toFixed(1)} ${(p2.y - dy).toFixed(1)}, ${p2.cx.toFixed(1)} ${p2.y.toFixed(1)}`;
      const path = elSvg("path", {
        d,
        class: `tcm-arc tcm-arc--${lk.ruling.tone}`,
        "data-r": lk.ruling.id,
        "data-n": lk.normId,
      });
      arcLayer.append(path);
      arcEls.push(path);
    }

    const nodeEls = [];
    function highlight(matchFn) {
      svg.classList.add("is-dim");
      for (const a of arcEls) a.classList.toggle("is-hi", matchFn(a.dataset.r, a.dataset.n));
      for (const nd of nodeEls) {
        const hit = nd.dataset.r
          ? arcEls.some((a) => a.classList.contains("is-hi") && a.dataset.r === nd.dataset.r)
          : arcEls.some((a) => a.classList.contains("is-hi") && a.dataset.n === nd.dataset.n);
        nd.classList.toggle("is-hi", hit);
      }
    }
    function clearHi() {
      svg.classList.remove("is-dim");
      for (const a of arcEls) a.classList.remove("is-hi");
      for (const nd of nodeEls) nd.classList.remove("is-hi");
      hideTip(tip);
    }

    for (const [rid, pos] of rulingPos.entries()) {
      const r = pos.r;
      const g = elSvg("g", {
        class: `tcm-node tcm-pill--${r.tone}`,
        "data-r": rid,
        tabindex: "0",
        role: "button",
        "aria-label": `${r.cita}: ${r.caso}`,
      });
      const bw = 54;
      const bx = pos.x - bw / 2;
      const mId = rid.match(/^0*(\d+)-\d{2}(\d{2})-/);
      const shortId = mId ? `${mId[1]}-${mId[2]}` : rid.replace(/^0+/, "").replace(/-(PI|PA)$/, "");
      g.append(
        elSvg("rect", { x: bx, y: topY, width: bw, height: pillH, rx: 2, class: "tcm-pill-bg" }),
        elSvg("rect", { x: bx, y: topY, width: bw, height: 3.5, class: `tcm-pill-bar--${r.tone}` }),
        elSvg("text", { x: pos.x, y: topY + 18, "text-anchor": "middle", class: "tcm-pill-id" }, shortId),
      );
      const info = `${r.badge} · ${r.caso}`;
      g.addEventListener("mouseenter", (ev) => {
        highlight((ar) => ar === rid);
        showTip(tip, stage, ev, r.cita, info);
      });
      g.addEventListener("mousemove", (ev) => showTip(tip, stage, ev, r.cita, info));
      g.addEventListener("mouseleave", clearHi);
      g.addEventListener("focus", () => highlight((ar) => ar === rid));
      g.addEventListener("blur", clearHi);
      g.addEventListener("click", () => {
        activeGroup = "all";
        for (const b of rulingBtns) {
          const on = b.dataset.tcFilter === "all";
          b.classList.toggle("is-on", on);
          b.setAttribute("aria-pressed", String(on));
        }
        if (rulingSearch) rulingSearch.value = "";
        applyRulingFilter();
        const card = document.getElementById(`tc-${rid}`);
        if (card) {
          card.scrollIntoView({ behavior: "smooth", block: "center" });
          flashEl(card);
        }
      });
      nodeLayer.append(g);
      nodeEls.push(g);
    }

    for (const [nid, pos] of normPos.entries()) {
      const n = pos.n;
      const g = elSvg("g", {
        class: "tcm-node",
        "data-n": nid,
        tabindex: "0",
        role: "button",
        "aria-label": `${n.label}: ${n.count} fallos verificados`,
      });
      const isAlert = n.rulings.some((id) => tc.rulings.find((x) => x.id === id && x.tone === "alert"));
      g.append(
        elSvg("rect", { x: pos.x, y: pos.y, width: pos.w, height: boxH, rx: 1, class: "tcm-norm-box" }),
        elSvg("line", { x1: pos.x, y1: pos.y, x2: pos.x + pos.w, y2: pos.y, class: "tcm-norm-top" }),
        elSvg("text", { x: pos.cx, y: pos.y + 22, "text-anchor": "middle", class: `tcm-norm-n${isAlert ? "" : " tcm-norm-n--calm"}` }, String(n.count)),
        elSvg("text", { x: pos.cx, y: pos.y + 39, "text-anchor": "middle", class: "tcm-norm-lbl" }, n.label),
      );
      const body = `${n.count} ${n.count === 1 ? "fallo verificado" : "fallos verificados"} en Lean 4`;
      g.addEventListener("mouseenter", (ev) => {
        highlight((_ar, an) => an === nid);
        showTip(tip, stage, ev, nid === "OUTSIDE" ? "Normas fuera del catálogo SPIJ" : `${nid} · ${n.label}`, body);
      });
      g.addEventListener("mousemove", (ev) => showTip(tip, stage, ev, nid === "OUTSIDE" ? "Normas fuera del catálogo SPIJ" : `${nid} · ${n.label}`, body));
      g.addEventListener("mouseleave", clearHi);
      g.addEventListener("focus", () => highlight((_ar, an) => an === nid));
      g.addEventListener("blur", clearHi);
      g.addEventListener("click", () => {
        if (nid !== "OUTSIDE" && rulingSearch) {
          rulingSearch.value = nid;
          applyRulingFilter();
          const sec = document.getElementById("fallos");
          if (sec) sec.scrollIntoView({ behavior: "smooth", block: "start" });
        }
      });
      nodeLayer.append(g);
      nodeEls.push(g);
    }

    /* Download PNG 1200x675 button */
    const pngBtn = document.getElementById("tcm-png");
    if (pngBtn) {
      pngBtn.addEventListener("click", () => exportMapPng(tc));
    }
  }

  /* 5. Interactive 57-precedent timeline (2004-2025) + 5 overrule/specifies curves */
  function drawPrecedentTimeline(tc) {
    const svg = document.getElementById("tcp-svg");
    const tip = document.getElementById("tcp-tip");
    if (!svg) return;
    const stage = svg.parentElement;

    const W = 980;
    const H = 225;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.replaceChildren();

    const padL = 28;
    const padR = 28;
    const minY = 2004;
    const maxY = 2026;
    const axisY = 178;

    const toDateVal = (iso) => {
      if (!iso || iso.length < 4) return 2015;
      const y = Number(iso.slice(0, 4));
      const m = Number(iso.slice(5, 7) || 6);
      const d = Number(iso.slice(8, 10) || 15);
      return y + (m - 1) / 12 + (d - 1) / 365;
    };
    const xOf = (val) => padL + ((Math.min(maxY, Math.max(minY, val)) - minY) / (maxY - minY)) * (W - padL - padR);

    svg.append(elSvg("line", { x1: padL, y1: axisY, x2: W - padR, y2: axisY, class: "tcp-axis" }));
    for (let yr = 2004; yr <= 2026; yr += 2) {
      const x = xOf(yr);
      svg.append(
        elSvg("line", { x1: x, y1: axisY, x2: x, y2: axisY + 6, class: "tcp-tick" }),
        elSvg("text", { x, y: axisY + 19, "text-anchor": "middle", class: "tcp-year" }, String(yr)),
      );
    }

    const cutoffX = xOf(toDateVal("2021-07-24"));
    svg.append(
      elSvg("line", { x1: cutoffX, y1: 18, x2: cutoffX, y2: axisY, class: "tcp-cutoff" }),
      elSvg("text", { x: cutoffX + 6, y: 28, class: "tcp-cutoff-lbl" }, "24/07/2021 · 5 votos (Ley 31307)"),
    );

    const sorted = [...tc.precedents].sort((a, b) => toDateVal(a.pub_date) - toDateVal(b.pub_date));
    const placed = new Map();
    const cols = new Map();
    for (const p of sorted) {
      const x = xOf(toDateVal(p.pub_date));
      const bucket = Math.round(x / 13);
      const row = cols.get(bucket) || 0;
      cols.set(bucket, row + 1);
      const y = axisY - 16 - row * 15;
      placed.set(p.id, { x, y, p });
    }

    const edgeLayer = elSvg("g");
    const dotLayer = elSvg("g");
    svg.append(edgeLayer, dotLayer);

    const edgeEls = [];
    for (const e of tc.edges || []) {
      const a = placed.get(e.older);
      const b = placed.get(e.newer);
      if (!a || !b) continue;
      const midX = (a.x + b.x) / 2;
      const lift = Math.min(92, 34 + Math.abs(b.x - a.x) * 0.22);
      const topArcY = Math.max(18, Math.min(a.y, b.y) - lift);
      const path = elSvg("path", {
        d: `M ${b.x.toFixed(1)} ${b.y.toFixed(1)} Q ${midX.toFixed(1)} ${topArcY.toFixed(1)} ${a.x.toFixed(1)} ${a.y.toFixed(1)}`,
        class: `tcp-edge tcp-edge--${e.kind}`,
        "data-older": e.older,
        "data-newer": e.newer,
      });
      edgeLayer.append(path);
      edgeEls.push(path);
    }

    const dotEls = [];
    function hiPrec(pid) {
      svg.classList.add("is-dim");
      const related = new Set([pid]);
      for (const ed of edgeEls) {
        const hit = ed.dataset.older === pid || ed.dataset.newer === pid;
        ed.classList.toggle("is-hi", hit);
        if (hit) {
          related.add(ed.dataset.older);
          related.add(ed.dataset.newer);
        }
      }
      for (const dt of dotEls) dt.classList.toggle("is-hi", related.has(dt.dataset.id));
    }
    function clearPrec() {
      svg.classList.remove("is-dim");
      for (const ed of edgeEls) ed.classList.remove("is-hi");
      for (const dt of dotEls) dt.classList.remove("is-hi");
      hideTip(tip);
    }

    for (const [pid, pos] of placed.entries()) {
      const p = pos.p;
      const isOver = p.status === "dejado_sin_efecto" || p.partial_overrule;
      const isAmber = !isOver && (p.status === "precisado" || p.quorum_verificado === false);
      const cls = isOver ? "tcp-dot--alert" : (isAmber ? "tcp-dot--amber" : "tcp-dot--live");
      const hasEdge = edgeEls.some((ed) => ed.dataset.older === pid || ed.dataset.newer === pid);
      const c = elSvg("circle", {
        cx: pos.x.toFixed(1),
        cy: pos.y.toFixed(1),
        r: hasEdge ? 6 : 4.6,
        class: `tcp-dot ${cls}`,
        "data-id": pid,
        tabindex: "0",
        role: "button",
        "aria-label": `${p.cita || pid}: ${p.caso || ""}`,
      });
      const body = `${p.caso || p.materia || ""} (${p.pub_date || "s. f."})`;
      c.addEventListener("mouseenter", (ev) => {
        hiPrec(pid);
        showTip(tip, stage, ev, p.cita || pid, body);
      });
      c.addEventListener("mousemove", (ev) => showTip(tip, stage, ev, p.cita || pid, body));
      c.addEventListener("mouseleave", clearPrec);
      c.addEventListener("focus", () => hiPrec(pid));
      c.addEventListener("blur", clearPrec);
      c.addEventListener("click", () => {
        activePrecCat = "all";
        for (const b of precBtns) {
          const on = b.dataset.precFilter === "all";
          b.classList.toggle("is-on", on);
          b.setAttribute("aria-pressed", String(on));
        }
        if (precSearch) precSearch.value = "";
        applyPrecFilter();
        const row = document.getElementById(`prec-${pid}`);
        if (row) {
          row.scrollIntoView({ behavior: "smooth", block: "center" });
          flashEl(row);
        }
      });
      dotLayer.append(c);
      dotEls.push(c);
    }
  }

  /* 6. Export clean 1200x675 editorial PNG of the TC arc map */
  function exportMapPng(tc) {
    const W = 1200;
    const H = 675;
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.fillStyle = "#FAF9F6";
    ctx.fillRect(0, 0, W, H);

    ctx.fillStyle = "#141413";
    ctx.fillRect(48, 28, W - 96, 2);
    ctx.fillRect(48, 34, W - 96, 1);

    ctx.fillStyle = "#9E2A2B";
    ctx.font = "600 13px 'Geist Mono', monospace";
    ctx.fillText("CONTROL CONSTITUCIONAL EN LEAN 4  ·  TRIBUNAL CONSTITUCIONAL", 48, 66);
    ctx.fillStyle = "#6B6962";
    ctx.textAlign = "right";
    ctx.fillText("LEYES-PE", W - 48, 66);
    ctx.textAlign = "left";

    ctx.fillStyle = "#141413";
    ctx.font = "600 44px 'Newsreader', Georgia, serif";
    ctx.fillText(`${tc.stats.rulingsVerified} fallos del TC y ${tc.stats.precedentsCatalog} precedentes en Lean 4`, 48, 122);
    ctx.fillStyle = "#3E3D39";
    ctx.font = "400 19px 'Geist', sans-serif";
    ctx.fillText(`${tc.stats.theoremsTotal} teoremas (0 sorry) · ${tc.stats.spijLiveInconstNotes} notas de inconstitucionalidad en ${tc.stats.spijLiveInconstNorms} normas vigentes del SPIJ.`, 48, 155);

    const svg = document.getElementById("tcm-svg");
    if (svg) {
      const clone = svg.cloneNode(true);
      clone.setAttribute("xmlns", NS);
      clone.setAttribute("width", "1104");
      clone.setAttribute("height", "420");
      const style = document.createElementNS(NS, "style");
      style.textContent = `
        text { font-family: monospace; fill: #3E3D39; }
        .tcm-group-lbl { font-size: 9.5px; font-weight: 600; fill: #6B6962; }
        .tcm-rule-line { stroke: #D5D1C8; stroke-width: 1; }
        .tcm-arc { fill: none; stroke-width: 1.9; opacity: 0.8; }
        .tcm-arc--alert { stroke: #9E2A2B; }
        .tcm-arc--amber { stroke: #9A6324; }
        .tcm-arc--live { stroke: #1B5E4A; }
        .tcm-arc--mute { stroke: #6B6962; }
        .tcm-pill-bg { fill: #FAF9F6; stroke: #B8B3A8; }
        .tcm-pill--alert .tcm-pill-bg { stroke: #9E2A2B; }
        .tcm-pill--amber .tcm-pill-bg { stroke: #9A6324; }
        .tcm-pill--live .tcm-pill-bg { stroke: #1B5E4A; }
        .tcm-pill-bar--alert { fill: #9E2A2B; }
        .tcm-pill-bar--amber { fill: #9A6324; }
        .tcm-pill-bar--live { fill: #1B5E4A; }
        .tcm-pill-bar--mute { fill: #6B6962; }
        .tcm-pill-id { font-size: 9.5px; font-weight: 600; fill: #141413; }
        .tcm-norm-box { fill: #FAF9F6; stroke: #B8B3A8; }
        .tcm-norm-top { stroke: #141413; stroke-width: 1.5; }
        .tcm-norm-n { font-family: Georgia, serif; font-size: 16px; font-weight: 600; fill: #9E2A2B; }
        .tcm-norm-n--calm { fill: #141413; }
        .tcm-norm-lbl { font-size: 9.2px; fill: #3E3D39; }
      `;
      clone.prepend(style);
      const xml = new XMLSerializer().serializeToString(clone);
      const img = new Image();
      img.onload = () => {
        ctx.drawImage(img, 48, 182, 1104, 420);
        ctx.fillStyle = "#141413";
        ctx.fillRect(48, H - 56, W - 96, 1);
        ctx.font = "600 18px 'Newsreader', Georgia, serif";
        ctx.fillText("leyes-pe", 48, H - 28);
        ctx.fillStyle = "#525049";
        ctx.font = "400 13px 'Geist Mono', monospace";
        ctx.fillText("leyes-pe.crafter.ing/tc", 136, H - 28);
        ctx.textAlign = "right";
        ctx.fillText("Fuentes: Tribunal Constitucional (tc.gob.pe) y SPIJ · Corte 10/12/2026", W - 48, H - 28);
        const a = document.createElement("a");
        a.download = "leyes-pe-tc-mapa.png";
        a.href = canvas.toDataURL("image/png");
        a.click();
      };
      img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(xml)}`;
    }
  }

  /* Init visualizations on /tc */
  const main = document.querySelector("main.tc-main");
  if (main) {
    const src = main.dataset.src || "/tc.json";
    if (/^\/(?!\/)[\w./?=&-]*$/.test(src)) {
      fetch(src, { credentials: "same-origin" })
        .then((r) => (r.ok ? r.json() : null))
        .then((tc) => {
          if (!tc || !Array.isArray(tc.rulings)) return;
          drawArcMap(tc);
          drawPrecedentTimeline(tc);
        })
        .catch(() => {});
    }
  }
})();
