(() => {
  "use strict";

  const root = document.getElementById("cd-app");
  if (!root) return;

  const INDEX_URL = root.getAttribute("data-src") || "/congreso-diffs.json";

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  };

  let indexDoc = null;
  let activeSlug = null;
  let activeTab = "versions";
  let filterQuery = "";
  const cache = new Map();

  function qualityLabel(q) {
    if (q === "native") return "Nativo";
    if (q === "ocr") return "OCR";
    return "PDFs";
  }

  function opLabel(op) {
    if (op === "modified") return "Modificado";
    if (op === "added") return "Agregado";
    if (op === "removed") return "Eliminado";
    if (op === "ocr_unconfirmed") return "OCR no concluyente";
    if (op === "amend") return "Modifica";
    if (op === "add") return "Incorpora";
    if (op === "repeal") return "Deroga";
    return op;
  }

  function opBadgeClass(op) {
    if (op === "added" || op === "add") return "cd-badge cd-badge--native";
    if (op === "removed" || op === "repeal") return "cd-badge cd-badge--alert";
    if (op === "ocr_unconfirmed") return "cd-badge cd-badge--ocr";
    return "cd-badge";
  }

  function renderOpsInto(container, ops) {
    for (let i = 0; i < ops.length; i++) {
      const op = ops[i];
      const kind = op[0];
      const val = op[1];
      if (i > 0) container.append(document.createTextNode(" "));
      if (kind === "eq") {
        container.append(document.createTextNode(val));
      } else if (kind === "skip") {
        container.append(el("span", "cd-skip", `… ${val} palabras sin cambios …`));
      } else if (kind === "del") {
        const d = el("del", "cd-del");
        const sr = el("span", "sr-only", "Eliminado: ");
        d.append(sr, document.createTextNode(`− ${val}`));
        container.append(d);
      } else if (kind === "ins") {
        const ins = el("ins", "cd-ins");
        const sr = el("span", "sr-only", "Agregado: ");
        ins.append(sr, document.createTextNode(`+ ${val}`));
        container.append(ins);
      }
    }
  }

  function wrapLines(ctx, text, maxW, maxLines) {
    const words = String(text || "").split(/\s+/).filter(Boolean);
    const lines = [];
    let cur = "";
    for (const w of words) {
      const test = cur ? `${cur} ${w}` : w;
      if (ctx.measureText(test).width > maxW && cur) {
        lines.push(cur);
        cur = w;
        if (lines.length >= maxLines) break;
      } else {
        cur = test;
      }
    }
    if (cur && lines.length < maxLines) lines.push(cur);
    if (lines.length === maxLines && words.length > 0) {
      const joined = lines.join(" ");
      if (joined.length < String(text || "").length - 4) {
        lines[lines.length - 1] = lines[lines.length - 1].replace(/[.,;:\s]+$/, "") + "…";
      }
    }
    return lines;
  }

  async function downloadSquareCard(payload) {
    if (document.fonts && document.fonts.ready) {
      await document.fonts.ready;
    }
    const cs = getComputedStyle(document.documentElement);
    const paper = cs.getPropertyValue("--paper").trim() || "#FAF9F6";
    const paper2 = cs.getPropertyValue("--paper-2").trim() || "#F2EFE9";
    const ink = cs.getPropertyValue("--ink").trim() || "#141413";
    const ink2 = cs.getPropertyValue("--ink-2").trim() || "#3A3935";
    const mute = cs.getPropertyValue("--mute").trim() || "#6E6B63";
    const hair = cs.getPropertyValue("--hair").trim() || "#DFDBD2";
    const alert = cs.getPropertyValue("--alert").trim() || "#9E2A2B";
    const alertWash = cs.getPropertyValue("--alert-wash").trim() || "#F9E6E6";
    const live = cs.getPropertyValue("--live").trim() || "#1B5E4A";
    const liveWash = cs.getPropertyValue("--live-wash").trim() || "#E4F1EC";
    const amber = cs.getPropertyValue("--amber").trim() || "#8A5A12";
    const amberWash = cs.getPropertyValue("--amber-wash").trim() || "#F7EEDB";

    const W = 1080;
    const H = 1080;
    const cv = document.createElement("canvas");
    cv.width = W;
    cv.height = H;
    const ctx = cv.getContext("2d");

    ctx.fillStyle = paper;
    ctx.fillRect(0, 0, W, H);

    // Top accent bar & editorial masthead
    ctx.fillStyle = alert;
    ctx.fillRect(64, 56, W - 128, 4);

    ctx.fillStyle = mute;
    ctx.font = '500 18px "Geist Mono", monospace';
    ctx.fillText(`LEYES-PE · ANTES VS. DESPUÉS · ${payload.pl}`, 64, 96);

    ctx.fillStyle = ink;
    ctx.font = '600 40px "Newsreader", Georgia, serif';
    const titleLines = wrapLines(ctx, payload.titulo, W - 128, 3);
    let y = 152;
    for (const ln of titleLines) {
      ctx.fillText(ln, 64, y);
      y += 48;
    }

    const vd = payload.version_diff;
    y += 12;
    ctx.fillStyle = paper2;
    ctx.fillRect(64, y, W - 128, 92);
    ctx.strokeStyle = hair;
    ctx.lineWidth = 1.5;
    ctx.strokeRect(64, y, W - 128, 92);

    ctx.fillStyle = mute;
    ctx.font = '500 16px "Geist Mono", monospace';
    const pairLbl = vd ? `${vd.from_label}  →  ${vd.to_label}` : `${payload.camara} · ${payload.estado}`;
    ctx.fillText(pairLbl.slice(0, 82), 88, y + 34);

    ctx.fillStyle = ink;
    ctx.font = '500 22px "Geist", sans-serif';
    const sumText = vd ? vd.summary : `${(payload.spij_amendments || []).length} modificaciones frente al SPIJ.`;
    ctx.fillText(sumText.slice(0, 74), 88, y + 70);
    y += 116;

    // Highlighted signal shifts
    const scs = (vd && vd.signal_changes) ? vd.signal_changes.slice(0, 3) : [];
    if (scs.length) {
      let sx = 64;
      for (const sc of scs) {
        ctx.font = '500 17px "Geist Mono", monospace';
        const txt = sc.label.slice(0, 42);
        const tw = Math.min(ctx.measureText(txt).width + 28, W - 128);
        if (sx + tw > W - 64) {
          sx = 64;
          y += 44;
        }
        ctx.fillStyle = amberWash;
        ctx.fillRect(sx, y, tw, 34);
        ctx.fillStyle = amber;
        ctx.fillText(txt, sx + 14, y + 23);
        sx += tw + 12;
      }
      y += 58;
    }

    // Featured diff unit (pick first modified/added with clear del/ins)
    const units = (vd && vd.units) ? vd.units : [];
    const star = units.find((u) => u.id === "ART:5.2" || u.id === "ART:13.6" || u.id === "DCM:SEGUNDA") || units[0];
    if (star && y < 860) {
      ctx.fillStyle = ink;
      ctx.font = '600 22px "Geist", sans-serif';
      ctx.fillText(`Cambio verificado · ${star.label} (${opLabel(star.op)})`, 64, y + 18);
      y += 38;

      const delParts = star.ops.filter((o) => o[0] === "del").map((o) => o[1]).join(" … ");
      const insParts = star.ops.filter((o) => o[0] === "ins").map((o) => o[1]).join(" … ");

      if (delParts && y < 780) {
        ctx.fillStyle = alertWash;
        ctx.fillRect(64, y, W - 128, 138);
        ctx.fillStyle = alert;
        ctx.font = '600 15px "Geist Mono", monospace';
        ctx.fillText("ANTES (TEXTO PREVIO)", 86, y + 30);
        ctx.font = '400 22px "Newsreader", Georgia, serif';
        const dl = wrapLines(ctx, `− ${delParts}`, W - 172, 3);
        dl.forEach((l, idx) => ctx.fillText(l, 86, y + 64 + idx * 28));
        y += 154;
      }
      if (insParts && y < 840) {
        ctx.fillStyle = liveWash;
        ctx.fillRect(64, y, W - 128, 138);
        ctx.fillStyle = live;
        ctx.font = '600 15px "Geist Mono", monospace';
        ctx.fillText("DESPUÉS (TEXTO ACTUAL)", 86, y + 30);
        ctx.font = '400 22px "Newsreader", Georgia, serif';
        const il = wrapLines(ctx, `+ ${insParts}`, W - 172, 3);
        il.forEach((l, idx) => ctx.fillText(l, 86, y + 64 + idx * 28));
        y += 154;
      }
    }

    // Footer with SHA-256 & source
    ctx.strokeStyle = hair;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(64, H - 104);
    ctx.lineTo(W - 64, H - 104);
    ctx.stroke();

    const lastVer = payload.versions[payload.versions.length - 1];
    ctx.fillStyle = ink2;
    ctx.font = '500 17px "Geist Mono", monospace';
    ctx.fillText(
      `PDF SPLey ${lastVer ? lastVer.archivo_id : ""} · SHA-256 ${lastVer && lastVer.sha256 ? lastVer.sha256.slice(0, 12) : "n/d"}`,
      64,
      H - 66
    );
    ctx.fillStyle = mute;
    ctx.font = '400 16px "Geist", sans-serif';
    ctx.fillText("leyes-pe.crafter.ing/congreso · Crafter Research (MIT) · Información técnica, no asesoría legal.", 64, H - 36);

    const blob = await new Promise((res, rej) =>
      cv.toBlob((b) => (b ? res(b) : rej(new Error("toBlob"))), "image/png")
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `leyes-pe-diff-${payload.slug}-1x1.png`;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }

  function renderVersionsTab(panel, payload) {
    const vd = payload.version_diff;
    if (!vd) {
      panel.append(el("p", "cd-empty", "Este expediente cuenta con una sola versión operativa en el SPLey; revise la pestaña Frente a ley vigente (SPIJ)."));
      return;
    }
    if (vd.quality === "ocr") {
      panel.append(
        el(
          "p",
          "cd-note-box",
          "Aviso: al menos una versión fue leída por OCR. Las unidades no localizadas en OCR se marcan como «OCR no concluyente» y nunca como eliminadas."
        )
      );
    } else if (vd.quality === "unusable") {
      panel.append(el("p", "cd-empty", vd.summary));
      return;
    }

    const q = filterQuery.trim().toLowerCase();
    const units = (vd.units || []).filter((u) => {
      if (!q) return true;
      if (u.label.toLowerCase().includes(q) || u.id.toLowerCase().includes(q)) return true;
      return (u.ops || []).some((o) => typeof o[1] === "string" && o[1].toLowerCase().includes(q));
    });

    if (!units.length) {
      panel.append(el("p", "cd-empty", q ? "Sin coincidencias para esa búsqueda en las unidades cambiadas." : "Sin cambios textuales detectados entre estas dos versiones."));
      return;
    }

    const list = el("div", "cd-units");
    // Open the first 3 key units by default for immediate scanability
    const priorityIds = new Set(["ART:5.2", "ART:13.6", "ART:13.9", "DCM:SEGUNDA"]);
    let opened = 0;

    for (const u of units) {
      const det = el("details", "cd-unit");
      if (priorityIds.has(u.id) || (opened < 2 && !units.some((x) => priorityIds.has(x.id)))) {
        det.open = true;
        opened += 1;
      }
      const sum = el("summary");
      const left = el("span");
      left.append(el("span", "cd-unit-lbl", u.label), el("span", "cd-unit-id", u.id));
      sum.append(left, el("span", opBadgeClass(u.op), opLabel(u.op)));

      const body = el("div", "cd-unit-body");
      renderOpsInto(body, u.ops || []);
      det.append(sum, body);
      list.append(det);
    }

    if (vd.truncated) {
      list.append(
        el(
          "p",
          "cd-note-box",
          "Vista acotada al presupuesto web de 48 KB conservando las disposiciones modificatorias, transitorias y los cambios mayores."
        )
      );
    }
    panel.append(list);
  }

  function renderSpijTab(panel, payload) {
    const ams = payload.spij_amendments || [];
    if (!ams.length) {
      panel.append(
        el(
          "p",
          "cd-empty",
          "No se detectaron cláusulas operativas de modificación o derogación expresa con destino identificable en la fórmula legal."
        )
      );
      return;
    }
    const list = el("div", "cd-am-list");
    for (const am of ams) {
      const card = el("article", "cd-am");
      const head = el("div", "cd-am-head");
      const h = el("h4", "cd-am-title", `${am.norm_id} (${am.norm_name}) · Art. ${am.article}`);
      head.append(h, el("span", opBadgeClass(am.op), opLabel(am.op)));
      card.append(head);

      if (am.note) {
        card.append(el("p", "cd-note-box", am.note));
      }

      if (am.in_catalog && am.ops && am.ops.length) {
        const diffBox = el("div", "cd-unit-body");
        renderOpsInto(diffBox, am.ops);
        card.append(diffBox);
      } else if (am.in_catalog && am.before) {
        const cols = el("div", "cd-am-cols");
        const bBox = el("div", "cd-am-box");
        bBox.append(el("p", "cd-am-box-k", "Antes · SPIJ vigente"));
        bBox.append(el("p", "cd-am-box-t", am.before));

        const aBox = el("div", "cd-am-box");
        aBox.append(el("p", "cd-am-box-k", "Después · Propuesta SPLey"));
        aBox.append(el("p", "cd-am-box-t", am.after || am.clause));

        cols.append(bBox, aBox);
        card.append(cols);
      } else {
        const aBox = el("div", "cd-am-box");
        aBox.append(el("p", "cd-am-box-k", am.op === "add" ? "Artículo nuevo propuesto · SPLey" : "Texto propuesto · SPLey"));
        aBox.append(el("p", "cd-am-box-t", am.after || am.clause));
        card.append(aBox);
      }

      const foot = el("p", "cd-qa-foot");
      if (am.vault_url) {
        const lnk = el("a", "", "Abrir texto vigente en la bóveda /vault ↗");
        lnk.href = am.vault_url;
        foot.append(lnk);
      }
      if (am.spij_url) {
        if (am.vault_url) foot.append(document.createTextNode(" · "));
        const sp = el("a", "", "Consultar norma vigente en el SPIJ oficial ↗");
        sp.href = am.spij_url;
        sp.target = "_blank";
        sp.rel = "noopener noreferrer";
        foot.append(sp);
      }
      if (foot.childNodes.length) card.append(foot);
      list.append(card);
    }
    panel.append(list);
  }

  function renderSignalsAndQaTab(panel, payload) {
    const qas = payload.qa || [];
    if (qas.length) {
      const h = el("h4", "cd-kicker", "Preguntas del debate · verificadas palabra por palabra contra el PDF oficial");
      panel.append(h);
      const qList = el("div", "cd-qa-list");
      for (const q of qas) {
        const art = el("article", "cd-qa");
        art.append(el("h5", "cd-qa-q", q.question));
        art.append(el("p", "cd-qa-a", `${q.article}: ${q.answer}`));
        art.append(el("blockquote", "cd-qa-quote", `«${q.quote}»`));
        const foot = el("p", "cd-qa-foot");
        const a = el("a", "", `PDF oficial SPLey ${q.archivo_id}`);
        a.href = q.pdf_url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        foot.append(document.createTextNode("Fuente literal: "), a, document.createTextNode(` · SHA-256 ${q.pdf_sha256.slice(0, 12)}`));
        art.append(foot);
        qList.append(art);
      }
      panel.append(qList);
    }

    const sig = payload.signals || {};
    const groups = [
      ["Fechas en la fórmula legal", (sig.dates || []).map((x) => `${x.iso} · ${x.raw}`)],
      ["Plazos numéricos", (sig.plazos || []).map((x) => x.raw)],
      ["Topes y multas en UIT", (sig.uits || []).map((x) => x.raw)],
      ["Delegaciones a Reglamento / D.S.", (sig.delegaciones || []).map((x) => x.span.slice(0, 120))],
      ["Derogatorias expresas", (sig.derogatorias || []).map((x) => x.raw)],
      ["Entidades públicas citadas", (sig.entidades || []).map((x) => `${x.entity} (${x.count})`)],
    ].filter(([, items]) => items.length > 0);

    if (groups.length) {
      panel.append(el("h4", "cd-kicker", "Señales deterministas extraídas de la fórmula legal (sin paráfrasis IA)"));
      const grid = el("div", "cd-sig-grid");
      for (const [title, items] of groups) {
        const card = el("div", "cd-sig-card");
        card.append(el("h4", "", title));
        const ul = el("ul", "cd-sig-ul");
        for (const txt of items.slice(0, 8)) {
          ul.append(el("li", "", txt));
        }
        card.append(ul);
        grid.append(card);
      }
      panel.append(grid);
    }
  }

  function renderPanel(payload) {
    const existing = root.querySelector(".cd-panel");
    const panel = el("section", "cd-panel");
    panel.setAttribute("aria-label", `Evolución de ${payload.pl}`);

    // Header
    const head = el("header", "cd-head");
    const main = el("div", "cd-head-main");
    main.append(el("p", "cd-kicker", `${payload.pl} · ${payload.camara} · ${payload.estado}`));
    main.append(el("h3", "cd-title", payload.titulo));
    const sum = payload.version_diff
      ? payload.version_diff.summary
      : `${(payload.spij_amendments || []).length} cláusulas operativas frente al SPIJ.`;
    main.append(el("p", "cd-summary", sum));
    head.append(main);

    const actions = el("div", "cd-actions");
    const btnPng = el("button", "btn-cite", "Descargar tarjeta PNG 1:1");
    btnPng.type = "button";
    btnPng.addEventListener("click", () => {
      downloadSquareCard(payload).catch(() => {});
    });
    const lnkMd = el("a", "btn-cite", "Ver .md");
    lnkMd.href = `/md/congreso/diffs/${payload.slug}.md`;
    const lnkGit = el("a", "btn-cite", "Historial Git ↗");
    lnkGit.href = `https://github.com/crafter-research/congreso-pe/tree/main/2026-2031/${encodeURIComponent(payload.pl)}`;
    lnkGit.target = "_blank";
    lnkGit.rel = "noopener noreferrer";
    const lnkSpley = el("a", "btn-cite", "SPLey ↗");
    lnkSpley.href = payload.portal_url;
    lnkSpley.target = "_blank";
    lnkSpley.rel = "noopener noreferrer";
    actions.append(btnPng, lnkMd, lnkGit, lnkSpley);
    head.append(actions);
    panel.append(head);

    // Chronological Version Timeline Strip
    const tl = el("ol", "cd-timeline");
    const vd = payload.version_diff;
    for (const v of payload.versions || []) {
      const isActive = vd && (v.archivo_id === vd.from_id || v.archivo_id === vd.to_id);
      const li = el("li", isActive ? "cd-ver cd-ver--active" : "cd-ver");
      li.append(el("span", "cd-ver-stage", `${v.stage_label} · ${v.fecha || "s/f"}`));
      const meta = el("span", "cd-ver-meta");
      const a = el("a", "", `PDF ${v.archivo_id}`);
      a.href = v.pdf_url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      meta.append(a, el("span", "", v.method || ""), el("span", "", v.sha256 ? v.sha256.slice(0, 10) : ""));
      li.append(meta);
      tl.append(li);
    }
    panel.append(tl);

    // Signal-change chips
    if (vd && vd.signal_changes && vd.signal_changes.length) {
      const strip = el("ul", "cd-sig-strip");
      for (const sc of vd.signal_changes) {
        strip.append(el("li", "cd-sig-chip", sc.label));
      }
      panel.append(strip);
    }

    // Sub-tabs + search
    const bar = el("div", "cd-bar");
    const tabs = el("div", "cd-tabs");
    tabs.setAttribute("role", "tablist");
    const tabDefs = [
      ["versions", `Entre versiones (${vd ? (vd.units || []).length : 0})`],
      ["spij", `Frente al SPIJ (${(payload.spij_amendments || []).length})`],
      ["qa", `Señales y debate (${(payload.qa || []).length})`],
    ];
    for (const [tid, tlbl] of tabDefs) {
      const b = el("button", "cd-tab", tlbl);
      b.type = "button";
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", activeTab === tid ? "true" : "false");
      b.addEventListener("click", () => {
        activeTab = tid;
        renderPanel(payload);
      });
      tabs.append(b);
    }
    bar.append(tabs);

    if (activeTab === "versions") {
      const inp = el("input", "cd-search");
      inp.type = "search";
      inp.placeholder = "Filtrar artículo o término (ej. 13.9, MINEM, 2027)…";
      inp.setAttribute("aria-label", "Filtrar cambios dentro del proyecto");
      inp.value = filterQuery;
      inp.addEventListener("input", () => {
        filterQuery = inp.value;
        const body = panel.querySelector(".cd-tab-body");
        if (body) {
          body.replaceChildren();
          renderVersionsTab(body, payload);
        }
      });
      bar.append(inp);
    }
    panel.append(bar);

    const body = el("div", "cd-tab-body");
    if (activeTab === "versions") renderVersionsTab(body, payload);
    else if (activeTab === "spij") renderSpijTab(body, payload);
    else renderSignalsAndQaTab(body, payload);
    panel.append(body);

    if (existing) existing.replaceWith(panel);
    else root.append(panel);
  }

  async function selectBill(slug) {
    activeSlug = slug;
    filterQuery = "";
    for (const btn of root.querySelectorAll(".cd-pick")) {
      btn.setAttribute("aria-pressed", btn.dataset.slug === slug ? "true" : "false");
    }
    if (!cache.has(slug)) {
      const res = await fetch(`/diffs/${slug}.json`);
      if (!res.ok) return;
      cache.set(slug, await res.json());
    }
    renderPanel(cache.get(slug));
  }

  function renderPicker() {
    root.replaceChildren();
    const picker = el("div", "cd-picker");
    picker.setAttribute("role", "group");
    picker.setAttribute("aria-label", "Proyectos con evolución de versiones o modificaciones al SPIJ");

    for (const it of indexDoc.items || []) {
      const btn = el("button", "cd-pick");
      btn.type = "button";
      btn.dataset.slug = it.slug;
      btn.setAttribute("aria-pressed", it.slug === activeSlug ? "true" : "false");

      const top = el("div", "cd-pick-top");
      top.append(el("span", "cd-pick-id", it.pl));
      const qCls = it.quality === "native" ? "cd-badge cd-badge--native" : it.quality === "ocr" ? "cd-badge cd-badge--ocr" : "cd-badge";
      top.append(el("span", qCls, qualityLabel(it.quality)));

      btn.append(top, el("span", "cd-pick-title", it.titulo));

      const meta = el("div", "cd-pick-meta");
      meta.append(el("span", "cd-badge", `${it.versions} vers.`));
      if (it.modified || it.added || it.removed) {
        meta.append(el("span", "cd-badge", `~${it.modified} +${it.added} -${it.removed}`));
      }
      if (it.spij_hits) {
        meta.append(el("span", "cd-badge", `${it.spij_hits} SPIJ`));
      }
      if (it.qa_count) {
        meta.append(el("span", "cd-badge cd-badge--native", `${it.qa_count} FAQ`));
      }
      btn.append(meta);
      btn.addEventListener("click", () => selectBill(it.slug));
      picker.append(btn);
    }
    root.append(picker);
  }

  async function init() {
    try {
      const res = await fetch(INDEX_URL);
      if (!res.ok) return;
      indexDoc = await res.json();
      const items = indexDoc.items || [];
      if (!items.length) return;

      const wantedPl = new URLSearchParams(location.search).get("pl");
      const matched = wantedPl && items.find((x) => x.pl.toLowerCase() === wantedPl.toLowerCase());
      activeSlug = matched ? matched.slug : items[0].slug;
      renderPicker();
      await selectBill(activeSlug);
    } catch {
      root.replaceChildren(el("p", "cd-empty", "No se pudo cargar el índice de diffs legislativos."));
    }
  }

  init();
})();
