(() => {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const SITE = "https://leyes-pe.crafter.ing";
  const app = document.getElementById("vt-app");
  if (!app) return;

  const ui = {
    search: document.getElementById("vt-search"),
    kinds: document.getElementById("vt-kinds"),
    tree: document.getElementById("vt-tree"),
    pathLbl: document.getElementById("vt-path-lbl"),
    modeRead: document.getElementById("vt-mode-read"),
    modeRaw: document.getElementById("vt-mode-raw"),
    copyCurl: document.getElementById("vt-copy-curl"),
    openRaw: document.getElementById("vt-open-raw"),
    barcodeWrap: document.getElementById("vt-barcode-wrap"),
    barcodeStat: document.getElementById("vt-barcode-stat"),
    barcode: document.getElementById("vt-barcode"),
    scroll: document.getElementById("vt-scroll"),
    doc: document.getElementById("vt-doc"),
    badges: document.getElementById("vt-doc-badges"),
    title: document.getElementById("vt-title"),
    meta: document.getElementById("vt-doc-meta"),
    body: document.getElementById("vt-doc-body"),
    raw: document.getElementById("vt-raw"),
    rawCode: document.getElementById("vt-raw-code"),
    graph: document.getElementById("vt-graph"),
    graphN: document.getElementById("vt-graph-n"),
    toc: document.getElementById("vt-toc"),
    tocN: document.getElementById("vt-toc-n"),
    tocFilter: document.getElementById("vt-toc-filter"),
    backlinks: document.getElementById("vt-backlinks"),
    blN: document.getElementById("vt-bl-n"),
    outlinks: document.getElementById("vt-outlinks"),
    olN: document.getElementById("vt-ol-n"),
    toast: document.getElementById("vt-toast"),
    drawerBtn: document.getElementById("vt-drawer-btn"),
    mtabs: Array.from(document.querySelectorAll("[data-vt-pane]")),
  };

  const state = {
    notes: [],
    byPath: new Map(),
    backlinks: [],
    cache: new Map(),
    activeIdx: -1,
    activeKind: "all",
    mode: "read",
    observer: null,
  };

  const KIND_LABELS = {
    inicio: "Inicio",
    guia: "Guía para agentes",
    norma: "Norma SPIJ",
    tc: "Tribunal Constitucional",
    rama: "Rama jurídica",
    choque: "Choque Congreso",
    proyecto: "Proyecto de ley",
    hallazgo: "Hallazgo SPIJ",
  };

  const TIER_LABELS = {
    4: "Nivel 4 · Constitución",
    3: "Nivel 3 · Rango de ley",
    2: "Nivel 2 · Decreto Supremo",
    1: "Nivel 1 · Resolución Ministerial",
  };

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }

  function svgEl(tag, attrs = {}, text = "") {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
    if (text) n.textContent = text;
    return n;
  }

  function headingSlug(heading) {
    return heading
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .trim()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "sec";
  }

  function safeHref(url) {
    if (!url) return "";
    if (url.startsWith("/md/") || url.startsWith("/") || url.startsWith("https://")) return url;
    return "";
  }

  function fmtBytes(b) {
    if (b >= 1024 * 1024) return `${(b / (1024 * 1024)).toFixed(2)} MB`;
    if (b >= 1024) return `${(b / 1024).toFixed(1)} KB`;
    return `${b} B`;
  }

  function toast(msg) {
    if (!ui.toast) return;
    ui.toast.textContent = msg;
    ui.toast.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { ui.toast.hidden = true; }, 1900);
  }

  function buildKelsen(tier, sc) {
    const wrap = el("span", `vt-kelsen vt-kelsen--${tier}${sc === "R" ? " vt-kelsen--R" : ""}`);
    wrap.title = (TIER_LABELS[tier] || "") + (sc === "R" ? " · Ámbito regional" : "");
    wrap.setAttribute("aria-hidden", "true");
    for (let i = 1; i <= 4; i++) {
      wrap.append(el("span", `vt-kb vt-kb--${i}${i <= tier ? " is-on" : ""}`));
    }
    return wrap;
  }

  /* Tree Explorer */
  function renderTree() {
    const q = (ui.search ? ui.search.value : "").trim().toLowerCase();
    const kf = state.activeKind;
    const matchKind = (n) => {
      if (kf === "all") return true;
      if (kf === "guia") return n.k === "guia" || n.k === "inicio";
      if (kf === "congreso") return n.k === "choque" || n.k === "proyecto";
      return n.k === kf;
    };
    const matchQ = (n) => !q || `${n.id} ${n.t} ${n.p} ${n.r || ""}`.toLowerCase().includes(q);

    const groups = [
      { key: "guia", label: "Guías y entrada", open: true, match: (n) => n.k === "inicio" || n.k === "guia" },
      { key: "norma", label: "Normas SPIJ", open: true, match: (n) => n.k === "norma" },
      { key: "tc", label: "Tribunal Constitucional", open: true, match: (n) => n.k === "tc" },
      { key: "choque", label: "Congreso · Choques", open: false, match: (n) => n.k === "choque" },
      { key: "proyecto", label: "Congreso · Proyectos", open: false, match: (n) => n.k === "proyecto" },
      { key: "rama", label: "Ramas jurídicas", open: false, match: (n) => n.k === "rama" },
      { key: "hallazgo", label: "Hallazgos publicados", open: false, match: (n) => n.k === "hallazgo" },
    ];

    const frag = document.createDocumentFragment();
    for (const g of groups) {
      const items = state.notes
        .map((n, i) => ({ n, i }))
        .filter(({ n }) => g.match(n) && matchKind(n) && matchQ(n));
      if (!items.length) continue;

      if (g.key === "norma") {
        items.sort((a, b) => (b.n.tier || 0) - (a.n.tier || 0) || a.n.id.localeCompare(b.n.id));
      } else if (g.key === "guia") {
        const order = { index: 0, ontologia: 1, lexicon: 2, readme: 3 };
        items.sort((a, b) => (order[a.n.p] ?? 9) - (order[b.n.p] ?? 9));
      }

      const det = el("details", "vt-grp");
      det.open = Boolean(q || kf !== "all" || g.open);
      const sum = el("summary");
      sum.append(el("span", null, g.label), el("span", null, String(items.length)));
      det.append(sum);

      const ul = el("ul", "vt-grp-ul");
      for (const { n, i } of items) {
        const li = el("li");
        const a = el("a", `vt-item${i === state.activeIdx ? " is-active" : ""}`);
        a.href = `/vault?nota=${encodeURIComponent(n.p)}`;
        a.dataset.idx = String(i);
        if (n.k === "norma") a.append(buildKelsen(n.tier || 3, n.sc || "N"));
        else a.append(el("span", `vt-dot vt-dot--${n.k}`));

        const label = n.k === "norma" ? n.id : (n.p === "index" ? "00 Inicio" : n.t);
        a.append(el("span", "vt-item-t", label));
        if (n.k === "norma" && n.ac) a.append(el("span", "vt-item-sub", `${n.ac}`));
        a.title = `${n.t} (${fmtBytes(n.b)})`;
        a.addEventListener("click", (ev) => {
          if (ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
          ev.preventDefault();
          app.classList.remove("is-drawer");
          if (ui.drawerBtn) ui.drawerBtn.setAttribute("aria-expanded", "false");
          openNote(n.p, "", true);
        });
        li.append(a);
        ul.append(li);
      }
      det.append(ul);
      frag.append(det);
    }
    ui.tree.replaceChildren(frag);
  }

  /* Pure DOM Inline Markdown Parser (createElement + textContent only, strict CSP safe) */
  function appendInline(parent, text) {
    const tokenRe = /\[([^\]]+)\]\(([^)]+)\)|`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*/g;
    let last = 0;
    let m;
    while ((m = tokenRe.exec(text)) !== null) {
      if (m.index > last) parent.append(document.createTextNode(text.slice(last, m.index)));
      if (m[1] !== undefined) {
        const url = safeHref(m[2].trim());
        if (url) {
          const isInternalMd = url.startsWith("/md/") || url === "/ontologia.md" || url === "/lexicon.md";
          const a = el("a", isInternalMd ? "vt-link vt-link--int" : "vt-link", m[1]);
          if (isInternalMd) {
            const [pathPart, hashPart] = url.split("#");
            const slug = pathPart.replace(/^\/md\//, "").replace(/^\//, "").replace(/\.md$/, "");
            a.href = `/vault?nota=${encodeURIComponent(slug)}${hashPart ? `#${hashPart}` : ""}`;
            a.addEventListener("click", (ev) => {
              if (ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
              ev.preventDefault();
              openNote(slug, hashPart || "", true);
            });
          } else {
            a.href = url;
            if (url.startsWith("https://")) {
              a.target = "_blank";
              a.rel = "noopener noreferrer";
            }
          }
          parent.append(a);
        } else {
          parent.append(document.createTextNode(m[1]));
        }
      } else if (m[3] !== undefined) {
        parent.append(el("code", "vt-code-inline", m[3]));
      } else if (m[4] !== undefined) {
        parent.append(el("strong", null, m[4]));
      } else if (m[5] !== undefined) {
        parent.append(el("em", null, m[5]));
      }
      last = tokenRe.lastIndex;
    }
    if (last < text.length) parent.append(document.createTextNode(text.slice(last)));
  }

  function stripFrontmatter(md) {
    if (!md.startsWith("---\n")) return { meta: {}, body: md };
    const end = md.indexOf("\n---\n", 4);
    if (end === -1) return { meta: {}, body: md };
    const meta = {};
    for (const line of md.slice(4, end).split("\n")) {
      const idx = line.indexOf(":");
      if (idx !== -1) {
        meta[line.slice(0, idx).trim()] = line.slice(idx + 1).trim().replace(/^["']|["']$/g, "");
      }
    }
    return { meta, body: md.slice(end + 5) };
  }

  function renderMarkdownBody(mdText, note) {
    const { body } = stripFrontmatter(mdText);
    const lines = body.split("\n");
    const frag = document.createDocumentFragment();
    const tocItems = [];
    const barcodeItems = [];

    // Split into top-level H2 sections for content-visibility: auto performance
    const sections = [];
    let cur = { heading: null, artNum: null, lines: [] };
    for (const line of lines) {
      if (line.startsWith("# ") && !cur.heading && sections.length === 0) continue;
      if (line.startsWith("## ")) {
        if (cur.heading !== null || cur.lines.length) sections.push(cur);
        const h = line.slice(3).trim();
        const am = h.match(/^Artículo\s+(.+)$/);
        cur = { heading: h, artNum: am ? am[1] : null, lines: [] };
      } else {
        cur.lines.push(line);
      }
    }
    if (cur.heading !== null || cur.lines.length) sections.push(cur);

    for (const sec of sections) {
      const isArt = sec.artNum !== null;
      const secText = sec.lines.join("\n");
      const isRep = isArt && secText.includes("*Derogado en el SPIJ.*");
      const hasRemite = secText.includes("Remite a:");
      const id = sec.heading ? headingSlug(sec.heading) : "";

      if (sec.heading) tocItems.push({ id, label: sec.heading, isRep, hasRemite });
      if (isArt) barcodeItems.push({ id, num: sec.artNum, isRep, hasRemite });

      const secEl = el("section", `vt-sec${isArt ? " vt-sec--art" : ""}${isRep ? " vt-sec--rep is-collapsed" : ""}`);
      if (id) secEl.id = id;

      let targetBox = secEl;
      if (isArt) {
        secEl.append(el("div", "vt-art-num", sec.artNum));
        const right = el("div", "vt-art-col");
        const head = el("div", "vt-art-head");
        head.append(el("h2", "vt-art-title", sec.heading));
        if (isRep) {
          head.append(el("span", "vt-chip vt-chip--rep", "Derogado"));
          const btn = el("button", "vt-rep-toggle", "Mostrar");
          btn.type = "button";
          btn.addEventListener("click", () => {
            const open = !secEl.classList.toggle("is-collapsed");
            btn.textContent = open ? "Ocultar" : "Mostrar";
          });
          head.append(btn);
        }
        if (hasRemite) {
          const remCount = (secText.match(/\]\(\/md\//g) || []).length;
          if (remCount) head.append(el("span", "vt-chip vt-chip--ref", `∎ ${remCount} ${remCount === 1 ? "cita" : "citas"}`));
        }
        right.append(head);
        targetBox = el("div", "vt-art-body");
        right.append(targetBox);
        secEl.append(right);
      } else if (sec.heading) {
        secEl.append(el("h2", "vt-h2", sec.heading));
      }

      // Render lines inside targetBox (tables, lists, quotes, Remite a:, paragraphs)
      let i = 0;
      const sl = sec.lines;
      while (i < sl.length) {
        const ln = sl[i];
        if (!ln.trim()) { i++; continue; }
        if (ln.startsWith("### ")) {
          const h3 = el("h3", "vt-h3", ln.slice(4).trim());
          h3.id = headingSlug(ln.slice(4).trim());
          targetBox.append(h3);
          i++;
          continue;
        }
        if (ln.startsWith("|") && i + 1 < sl.length && /^\|[\s:|-]+\|/.test(sl[i + 1])) {
          const tw = el("div", "vt-table-wrap");
          const tbl = el("table", "vt-table");
          const thead = el("thead");
          const trH = el("tr");
          for (const c of ln.split("|").slice(1, -1)) {
            const th = el("th");
            appendInline(th, c.trim());
            trH.append(th);
          }
          thead.append(trH);
          tbl.append(thead);
          const tbody = el("tbody");
          i += 2;
          while (i < sl.length && sl[i].startsWith("|")) {
            const tr = el("tr");
            for (const c of sl[i].split("|").slice(1, -1)) {
              const td = el("td");
              appendInline(td, c.trim());
              tr.append(td);
            }
            tbody.append(tr);
            i++;
          }
          tbl.append(tbody);
          tw.append(tbl);
          targetBox.append(tw);
          continue;
        }
        if (ln.startsWith("> ")) {
          const bq = el("blockquote", "vt-quote");
          const qLines = [];
          while (i < sl.length && sl[i].startsWith("> ")) {
            qLines.push(sl[i].slice(2));
            i++;
          }
          appendInline(bq, qLines.join(" "));
          targetBox.append(bq);
          continue;
        }
        if (ln.startsWith("- ")) {
          const ul = el("ul", "vt-ul");
          while (i < sl.length && sl[i].startsWith("- ")) {
            const li = el("li");
            appendInline(li, sl[i].slice(2));
            ul.append(li);
            i++;
          }
          targetBox.append(ul);
          continue;
        }
        if (ln.startsWith("Remite a:") || ln.startsWith("**Remite a:**")) {
          const box = el("p", "vt-remite");
          box.append(el("span", "vt-qed", "∎"));
          appendInline(box, ln);
          targetBox.append(box);
          i++;
          continue;
        }
        if (ln.trim() === "*Derogado en el SPIJ.*") {
          i++;
          continue;
        }
        // Regular paragraph (statutory text stays verbatim inside textContent / safe inline)
        const p = el("p", "vt-p");
        const buf = [ln];
        i++;
        while (
          i < sl.length &&
          sl[i].trim() &&
          !sl[i].startsWith("### ") &&
          !sl[i].startsWith("- ") &&
          !sl[i].startsWith("> ") &&
          !sl[i].startsWith("|") &&
          !sl[i].startsWith("Remite a:") &&
          !sl[i].startsWith("**Remite a:**")
        ) {
          buf.push(sl[i]);
          i++;
        }
        if (isArt) {
          p.textContent = buf.join("\n");
        } else {
          appendInline(p, buf.join(" "));
        }
        targetBox.append(p);
      }

      // Collect outgoing note slugs referenced inside this section for live graph highlight
      const secTargets = new Set();
      for (const m of secText.matchAll(/\]\(\/md\/([a-z0-9._/-]+)\.md/g)) secTargets.add(m[1]);
      if (secTargets.size) secEl.dataset.targets = Array.from(secTargets).join(",");

      frag.append(secEl);
    }

    ui.body.replaceChildren(frag);
    renderToc(tocItems);
    renderBarcode(barcodeItems, note);
    setupScrollHighlight();
  }

  function renderBarcode(items, note) {
    if (!items.length) {
      ui.barcodeWrap.hidden = true;
      return;
    }
    ui.barcodeWrap.hidden = false;
    const rep = items.filter((x) => x.isRep).length;
    const ref = items.filter((x) => x.hasRemite).length;
    ui.barcodeStat.textContent = `${items.length} arts. · ${rep} derogados · ${ref} con remisiones Lean`;
    // Sample down cleanly if a code has > 280 articles so ticks remain crisp
    const step = items.length > 260 ? Math.ceil(items.length / 260) : 1;
    const frag = document.createDocumentFragment();
    for (let i = 0; i < items.length; i += step) {
      const it = items[i];
      const cls = it.isRep ? "vt-tick vt-tick--rep" : (it.hasRemite ? "vt-tick vt-tick--ref" : "vt-tick");
      const b = el("button", cls);
      b.type = "button";
      b.title = `Artículo ${it.num}${it.isRep ? " (derogado)" : ""}`;
      b.setAttribute("aria-label", `Ir al artículo ${it.num}`);
      b.addEventListener("click", () => scrollToAnchor(it.id));
      frag.append(b);
    }
    ui.barcode.replaceChildren(frag);
  }

  function renderToc(items) {
    ui.tocN.textContent = String(items.length);
    ui.tocFilter.hidden = items.length < 18;
    ui.tocFilter.value = "";
    const draw = (q) => {
      const ql = (q || "").trim().toLowerCase();
      const filtered = ql ? items.filter((x) => x.label.toLowerCase().includes(ql)) : items;
      const frag = document.createDocumentFragment();
      if (!filtered.length) {
        frag.append(el("li", "vt-empty", "Sin encabezados."));
      } else {
        for (const it of filtered.slice(0, 120)) {
          const li = el("li");
          const a = el("a");
          a.href = `#${it.id}`;
          a.append(el("span", null, it.label));
          if (it.isRep) a.append(el("span", "vt-list-w", "der."));
          else if (it.hasRemite) a.append(el("span", "vt-list-w", "∎"));
          a.addEventListener("click", (ev) => {
            ev.preventDefault();
            scrollToAnchor(it.id);
          });
          li.append(a);
          frag.append(li);
        }
      }
      ui.toc.replaceChildren(frag);
    };
    draw("");
    ui.tocFilter.oninput = () => draw(ui.tocFilter.value);
  }

  /* Signature detail #6: Deterministic Radial Local Graph (Backlinks left, Outlinks right) */
  function renderContextAndGraph(idx) {
    const note = state.notes[idx];
    const outs = (note.o || []).map(([ti, w]) => ({ idx: ti, w, n: state.notes[ti] })).sort((a, b) => b.w - a.w);
    const ins = (state.backlinks[idx] || []).map(([si, w]) => ({ idx: si, w, n: state.notes[si] })).sort((a, b) => b.w - a.w);

    ui.blN.textContent = String(ins.length);
    ui.olN.textContent = String(outs.length);
    ui.graphN.textContent = String(ins.length + outs.length);

    const fillList = (ul, rows, emptyMsg) => {
      const frag = document.createDocumentFragment();
      if (!rows.length) {
        frag.append(el("li", "vt-empty", emptyMsg));
      } else {
        for (const r of rows) {
          const li = el("li");
          const a = el("a");
          a.href = `/vault?nota=${encodeURIComponent(r.n.p)}`;
          a.append(el("span", null, r.n.k === "norma" ? r.n.id : r.n.t));
          a.append(el("span", "vt-list-w", r.w > 1 ? `×${r.w}` : "1"));
          a.addEventListener("click", (ev) => {
            if (ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
            ev.preventDefault();
            openNote(r.n.p, "", true);
          });
          li.append(a);
          frag.append(li);
        }
      }
      ul.replaceChildren(frag);
    };
    fillList(ui.backlinks, ins, "Ninguna nota del catálogo cita esta nota.");
    fillList(ui.outlinks, outs, "Sin enlaces salientes a otras notas.");

    /* SVG radial deterministic layout (up to 6 backlinks left + 6 outlinks right) */
    const svg = ui.graph;
    svg.setAttribute("viewBox", "0 0 300 224");
    svg.replaceChildren();
    const W = 300;
    const H = 224;
    const cx = W / 2;
    const cy = H / 2;
    const left = ins.slice(0, 6);
    const right = outs.slice(0, 6);

    const edgeGroup = svgEl("g");
    const nodeGroup = svgEl("g");
    svg.append(edgeGroup, nodeGroup);

    function shapeFor(kind, x, y, r) {
      const cls = `vt-gn-sh--${kind}`;
      if (kind === "hallazgo") return svgEl("rect", { x: x - r, y: y - r, width: r * 2, height: r * 2, class: cls });
      if (kind === "choque" || kind === "proyecto") {
        return svgEl("polygon", { points: `${x},${y - r - 1} ${x + r + 1},${y} ${x},${y + r + 1} ${x - r - 1},${y}`, class: cls });
      }
      if (kind === "tc") {
        const g = svgEl("g");
        g.append(
          svgEl("circle", { cx: x, cy: y, r: r + 2, fill: "none", stroke: "var(--live)", "stroke-width": 1.2 }),
          svgEl("circle", { cx: x, cy: y, r: r - 0.5, class: cls }),
        );
        return g;
      }
      return svgEl("circle", { cx: x, cy: y, r, class: cls });
    }

    function placeSide(list, isLeft) {
      const x = isLeft ? 18 : W - 18;
      const span = Math.min(176, Math.max(44, (list.length - 1) * 34));
      const y0 = cy - span / 2;
      list.forEach((item, i) => {
        const y = list.length === 1 ? cy : y0 + (span * i) / (list.length - 1);
        const mx = (cx + x) / 2;
        const path = svgEl("path", {
          d: `M ${isLeft ? x : cx} ${isLeft ? y : cy} C ${mx} ${isLeft ? y : cy}, ${mx} ${isLeft ? cy : y}, ${isLeft ? cx : x} ${isLeft ? cy : y}`,
          class: "vt-ge",
          "data-target": item.n.p,
        });
        edgeGroup.append(path);

        const g = svgEl("g", { class: "vt-gn", tabindex: "0", role: "link", "aria-label": item.n.t });
        g.append(shapeFor(item.n.k, x, y, 4.5));
        const short = (item.n.k === "norma" ? item.n.id : item.n.id).slice(0, 13);
        g.append(svgEl("text", {
          x: isLeft ? x + 9 : x - 9,
          y: y + 3,
          "text-anchor": isLeft ? "start" : "end",
          class: "vt-gn-lbl",
        }, short));
        g.addEventListener("click", () => openNote(item.n.p, "", true));
        g.addEventListener("keydown", (ev) => { if (ev.key === "Enter") openNote(item.n.p, "", true); });
        nodeGroup.append(g);
      });
    }

    placeSide(left, true);
    placeSide(right, false);

    const cg = svgEl("g", { class: "vt-gn vt-gn--center" });
    cg.append(
      shapeFor(note.k, cx, cy, 7),
      svgEl("text", { x: cx, y: cy + 20, "text-anchor": "middle", class: "vt-gn-lbl" }, note.id.slice(0, 18)),
    );
    nodeGroup.append(cg);
  }

  function setupScrollHighlight() {
    if (state.observer) state.observer.disconnect();
    const secs = Array.from(ui.body.querySelectorAll(".vt-sec[data-targets]"));
    if (!secs.length || typeof IntersectionObserver === "undefined") return;
    state.observer = new IntersectionObserver((entries) => {
      const visible = entries.filter((e) => e.isIntersecting);
      if (!visible.length) return;
      const targets = new Set();
      for (const e of visible) {
        for (const t of (e.target.dataset.targets || "").split(",")) if (t) targets.add(t);
      }
      for (const edge of ui.graph.querySelectorAll(".vt-ge")) {
        edge.classList.toggle("is-hi", targets.has(edge.dataset.target));
      }
    }, { root: ui.scroll, threshold: 0.2 });
    for (const s of secs) state.observer.observe(s);
  }

  function scrollToAnchor(anchorId, instant) {
    if (!anchorId) return;
    const elTarget = document.getElementById(anchorId);
    if (!elTarget) return;
    elTarget.classList.remove("is-collapsed");
    elTarget.scrollIntoView({ behavior: instant ? "instant" : "smooth", block: "start" });
    if (instant) {
      requestAnimationFrame(() => elTarget.scrollIntoView({ behavior: "instant", block: "start" }));
    }
    elTarget.classList.remove("is-target");
    void elTarget.offsetWidth;
    elTarget.classList.add("is-target");
    setTimeout(() => elTarget.classList.remove("is-target"), 2000);
  }

  function applyMode(mode) {
    state.mode = mode === "raw" ? "raw" : "read";
    const isRaw = state.mode === "raw";
    ui.modeRead.setAttribute("aria-pressed", String(!isRaw));
    ui.modeRaw.setAttribute("aria-pressed", String(isRaw));
    ui.body.hidden = isRaw;
    ui.raw.hidden = !isRaw;
  }

  async function openNote(slug, anchor, pushHistory) {
    const idx = state.byPath.has(slug) ? state.byPath.get(slug) : state.byPath.get("index");
    if (idx === undefined) return;
    const note = state.notes[idx];
    state.activeIdx = idx;

    const mdUrl = note.p === "ontologia" ? "/ontologia.md" : (note.p === "lexicon" ? "/lexicon.md" : `/md/${note.p}.md`);
    ui.pathLbl.textContent = `${note.p}.md`;
    ui.openRaw.href = mdUrl;
    ui.doc.dataset.nota = note.p;
    ui.doc.dataset.md = mdUrl;

    // Update active highlight in left tree
    for (const a of ui.tree.querySelectorAll(".vt-item")) {
      a.classList.toggle("is-active", Number(a.dataset.idx) === idx);
    }

    if (pushHistory) {
      const nextUrl = `/vault?nota=${encodeURIComponent(note.p)}${anchor ? `#${anchor}` : ""}`;
      try { history.pushState({ slug: note.p, anchor }, "", nextUrl); } catch { /* ignore */ }
    }

    // Header badges & metadata
    ui.badges.replaceChildren();
    const kTone = note.k === "tc" ? "live" : (note.k === "hallazgo" ? "alert" : (note.k === "choque" ? "amber" : ""));
    ui.badges.append(el("span", `vt-badge${kTone ? ` vt-badge--${kTone}` : ""}`, KIND_LABELS[note.k] || note.k));
    if (note.tier) ui.badges.append(el("span", "vt-badge", TIER_LABELS[note.tier]));
    if (note.sc === "R") ui.badges.append(el("span", "vt-badge vt-badge--amber", "Ámbito regional"));
    if (note.st === "repealed") ui.badges.append(el("span", "vt-badge vt-badge--alert", "Norma derogada"));
    ui.title.textContent = note.t;
    ui.meta.textContent = `${mdUrl} · ${fmtBytes(note.b)} · SHA-256 ${note.h}...`;

    renderContextAndGraph(idx);

    let mdText = state.cache.get(note.p);
    if (mdText === undefined) {
      ui.body.replaceChildren(el("p", "vt-empty", `Cargando ${mdUrl} (${fmtBytes(note.b)})...`));
      try {
        const res = await fetch(mdUrl, { credentials: "same-origin" });
        if (!res.ok) throw new Error(String(res.status));
        mdText = await res.text();
        state.cache.set(note.p, mdText);
      } catch {
        ui.body.replaceChildren(el("p", "vt-empty", `No se pudo cargar ${mdUrl}.`));
        return;
      }
    }

    ui.rawCode.textContent = mdText;
    renderMarkdownBody(mdText, note);
    applyMode(state.mode);

    if (anchor) {
      requestAnimationFrame(() => scrollToAnchor(anchor, true));
    } else {
      ui.scroll.scrollTop = 0;
    }
  }

  /* Bind theme toggle + controls */
  const themeBtn = document.getElementById("theme-btn");
  if (themeBtn) {
    const syncTheme = (t) => {
      document.documentElement.dataset.theme = t;
      themeBtn.setAttribute("aria-pressed", String(t === "dark"));
      themeBtn.setAttribute("aria-label", t === "dark" ? "Activar tema claro" : "Activar tema oscuro");
    };
    syncTheme(document.documentElement.dataset.theme || "light");
    themeBtn.addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      syncTheme(next);
      try { localStorage.setItem("leyes-pe-theme", next); } catch { /* ignore */ }
    });
  }

  /* Bind controls */
  ui.modeRead.addEventListener("click", () => applyMode("read"));
  ui.modeRaw.addEventListener("click", () => applyMode("raw"));
  if (ui.search) ui.search.addEventListener("input", renderTree);
  if (ui.kinds) {
    for (const btn of ui.kinds.querySelectorAll(".vt-kbtn")) {
      btn.addEventListener("click", () => {
        state.activeKind = btn.dataset.kind || "all";
        for (const b of ui.kinds.querySelectorAll(".vt-kbtn")) {
          const on = b === btn;
          b.classList.toggle("is-on", on);
          b.setAttribute("aria-pressed", String(on));
        }
        renderTree();
      });
    }
  }
  ui.copyCurl.addEventListener("click", async () => {
    const mdUrl = ui.doc.dataset.md || "/md/index.md";
    const cmd = `curl -fsSL ${SITE}${mdUrl}`;
    try {
      await navigator.clipboard.writeText(cmd);
      toast(`Copiado: ${cmd}`);
    } catch {
      toast(cmd);
    }
  });
  if (ui.drawerBtn) {
    ui.drawerBtn.addEventListener("click", () => {
      const open = app.classList.toggle("is-drawer");
      ui.drawerBtn.setAttribute("aria-expanded", String(open));
    });
  }
  for (const tab of ui.mtabs) {
    tab.addEventListener("click", () => {
      const isCtx = tab.dataset.vtPane === "ctx";
      app.classList.toggle("is-ctx", isCtx);
      for (const t of ui.mtabs) {
        const on = t === tab;
        t.classList.toggle("is-on", on);
        t.setAttribute("aria-selected", String(on));
      }
    });
  }
  window.addEventListener("popstate", () => {
    const p = new URLSearchParams(location.search).get("nota") || "index";
    openNote(p, location.hash.replace(/^#/, ""), false);
  });

  /* Boot */
  async function boot() {
    const src = app.dataset.src || "/vault-index.json";
    if (!/^\/(?!\/)[\w./?=&-]*$/.test(src)) return;
    try {
      const res = await fetch(src, { credentials: "same-origin" });
      if (!res.ok) throw new Error(String(res.status));
      const idx = await res.json();
      state.notes = idx.notes || [];
      state.backlinks = state.notes.map(() => []);
      state.notes.forEach((n, i) => {
        state.byPath.set(n.p, i);
      });
      state.notes.forEach((n, i) => {
        for (const [ti, w] of (n.o || [])) {
          if (state.backlinks[ti]) state.backlinks[ti].push([i, w]);
        }
      });
      renderTree();
      const params = new URLSearchParams(location.search);
      const wanted = params.get("nota") || "index";
      const anchor = location.hash.replace(/^#/, "");
      openNote(wanted, anchor, false);
    } catch {
      ui.meta.textContent = "No se pudo cargar /vault-index.json.";
    }
  }

  boot();
})();
