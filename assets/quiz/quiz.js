/* LBIR1151 — moteur de quiz autonome (aucune dépendance).
 * Lit data/quiz/questions.json (produit par scripts/moodle_to_json.py).
 *
 * Usage dans une page :
 *   <div class="lb-quiz" data-src="../../data/quiz/questions.json"
 *        data-ids="302548,302549,..." data-key="ch04"></div>
 *   <script src="../../assets/quiz/quiz.js"></script>
 */
(function () {
  "use strict";

  // ---------- utilitaires ----------
  const el = (tag, attrs = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === "class") n.className = v;
      else if (k === "html") n.innerHTML = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids.flat()) if (k != null) n.append(k.nodeType ? k : document.createTextNode(k));
    return n;
  };
  const put = (n, ...k) => n.replaceChildren(...k.flat().filter((x) => x != null && x !== false));
  const shuffle = (a) => {
    a = a.slice();
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  };
  const stripAccents = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "");
  const norm = (s, cs) => {
    s = (s || "").replace(/ /g, " ").replace(/[’`]/g, "'").replace(/\s+/g, " ").trim();
    if (!cs) s = s.toLowerCase();
    return s.replace(/^(le|la|les|un|une|des|du)\s+/i, "").replace(/^l'\s*/i, "");
  };
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* stockage indisponible */ } },
  };
  const plain = (html) => new DOMParser().parseFromString(html || "", "text/html").body.textContent.trim();

  // ---------- rendu par type ----------
  // Chaque fabrique renvoie { node, grade() -> {score (0..1), detail} , reveal() }
  const R = {};

  R.multichoice = (q) => {
    const name = "q" + q.id + Math.random().toString(36).slice(2, 6);
    const answers = q.shuffle === false ? q.answers : shuffle(q.answers);
    const nCorrect = q.answers.filter((a) => a.fraction > 0).length;
    const multi = q.multiple || nCorrect > 1;
    const rows = answers.map((a) => {
      const input = el("input", { type: multi ? "checkbox" : "radio", name });
      const lab = el("label", { class: "lbq-opt" }, input, el("span", { html: a.html }));
      return { a, input, lab };
    });
    const node = el("div", { class: "lbq-opts" },
      multi ? el("p", { class: "lbq-hint" }, "Une ou plusieurs réponses possibles.") : null,
      rows.map((r) => r.lab));
    return {
      node,
      grade() {
        const chosen = rows.filter((r) => r.input.checked);
        let score;
        if (q.allOrNothing || !multi) {
          if (!multi) score = chosen.length ? Math.max(0, chosen[0].a.fraction) / 100 : 0;
          else score = rows.every((r) => r.input.checked === r.a.fraction > 0) ? 1 : 0;
        } else {
          score = chosen.reduce((s, r) => s + r.a.fraction, 0) / 100;
          if (chosen.some((r) => r.a.fraction <= 0)) score -= chosen.filter((r) => r.a.fraction <= 0).length / Math.max(1, rows.length - nCorrect);
          score = Math.max(0, Math.min(1, score));
        }
        return { score, answered: chosen.length > 0 };
      },
      reveal() {
        rows.forEach((r) => {
          r.input.disabled = true;
          if (r.a.fraction > 0) r.lab.classList.add("is-right");
          else if (r.input.checked) r.lab.classList.add("is-wrong");
        });
      },
    };
  };

  R.shortanswer = (q) => {
    const input = el("input", { type: "text", class: "lbq-text", autocomplete: "off", spellcheck: "false", "aria-label": "Votre réponse" });
    const best = q.answers.filter((a) => a.fraction >= 100).map((a) => a.text);
    const note = el("p", { class: "lbq-note" });
    const toRe = (pat, cs) => new RegExp("^" + norm(pat, cs).replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*") + "$", cs ? "" : "i");
    let result;
    return {
      node: el("div", {}, input, note),
      focus: () => input.focus(),
      grade() {
        const v = norm(input.value, q.caseSensitive);
        if (!v) return { score: 0, answered: false };
        for (const a of q.answers) {
          if (toRe(a.text, q.caseSensitive).test(v)) { result = { score: a.fraction / 100, answered: true, matched: a }; return result; }
        }
        // tolérance aux accents oubliés
        if (best.some((b) => stripAccents(norm(b)) === stripAccents(v))) { result = { score: 0.9, answered: true, accent: true }; return result; }
        result = { score: 0, answered: true };
        return result;
      },
      reveal() {
        input.disabled = true;
        input.classList.add(result && result.score >= 0.9 ? "is-right" : "is-wrong");
        const ref = best[0] || (q.answers[0] && q.answers[0].text) || "";
        if (result && result.accent) note.textContent = `Presque : attention aux accents (« ${ref} »).`;
        else if (result && result.score > 0 && result.score < 1) note.textContent = `Accepté, mais l'orthographe attendue est « ${ref} ».`;
        else if (!result || result.score === 0) note.textContent = `Réponse attendue : « ${ref} ».`;
      },
    };
  };

  R.matching = (q) => {
    const rows = shuffle(q.pairs).map((p) => {
      const sel = el("select", { class: "lbq-select" }, el("option", { value: "" }, "…"), shuffle(q.choices).map((c) => el("option", { value: c }, c)));
      const row = el("div", { class: "lbq-match-row" }, el("div", { class: "lbq-match-q", html: p.html }), sel);
      return { p, sel, row };
    });
    return {
      node: el("div", { class: "lbq-match" }, rows.map((r) => r.row)),
      grade() {
        const ok = rows.filter((r) => r.sel.value === r.p.answer).length;
        return { score: ok / rows.length, answered: rows.some((r) => r.sel.value) };
      },
      reveal() {
        rows.forEach((r) => {
          r.sel.disabled = true;
          const good = r.sel.value === r.p.answer;
          r.row.classList.add(good ? "is-right" : "is-wrong");
          if (!good) r.row.append(el("span", { class: "lbq-expected" }, r.p.answer));
        });
      },
    };
  };

  R.ordering = (q) => {
    let order = shuffle(q.items);
    while (q.items.length > 1 && order.every((x, i) => x === q.items[i])) order = shuffle(q.items);
    const list = el("ol", { class: "lbq-order" });
    let locked = false;
    const draw = () => {
      list.replaceChildren(...order.map((it, i) => {
        const up = el("button", { type: "button", class: "lbq-mv", "aria-label": `Monter « ${it} »`, disabled: i === 0 || locked,
          onclick: () => { [order[i - 1], order[i]] = [order[i], order[i - 1]]; draw(); list.children[i - 1].querySelector(".lbq-mv").focus(); } }, "↑");
        const down = el("button", { type: "button", class: "lbq-mv", "aria-label": `Descendre « ${it} »`, disabled: i === order.length - 1 || locked,
          onclick: () => { [order[i + 1], order[i]] = [order[i], order[i + 1]]; draw(); list.children[i + 1].querySelectorAll(".lbq-mv")[1].focus(); } }, "↓");
        const li = el("li", { draggable: !locked, "data-i": i }, el("span", { class: "lbq-order-txt" }, it), el("span", { class: "lbq-mvs" }, up, down));
        li.addEventListener("dragstart", (e) => { e.dataTransfer.setData("text/plain", i); li.classList.add("is-dragging"); });
        li.addEventListener("dragend", () => li.classList.remove("is-dragging"));
        li.addEventListener("dragover", (e) => e.preventDefault());
        li.addEventListener("drop", (e) => {
          e.preventDefault();
          const from = +e.dataTransfer.getData("text/plain");
          const [m] = order.splice(from, 1); order.splice(i, 0, m); draw();
        });
        return li;
      }));
    };
    draw();
    return {
      node: el("div", {}, el("p", { class: "lbq-hint" }, "Glissez les éléments ou utilisez les flèches."), list),
      grade() { return { score: order.filter((x, i) => x === q.items[i]).length / order.length, answered: true }; },
      reveal() {
        locked = true; draw();
        [...list.children].forEach((li, i) => li.classList.add(order[i] === q.items[i] ? "is-right" : "is-wrong"));
        if (order.some((x, i) => x !== q.items[i])) list.after(el("p", { class: "lbq-note" }, "Ordre attendu : " + q.items.join(" → ")));
      },
    };
  };

  // Glisser-déposer : on clique une étiquette puis une zone (ou on la fait glisser).
  function makeBoard(q, base, onPlace) {
    const stage = el("div", { class: "lbq-stage" });
    const img = el("img", { src: base + "/" + q.background, alt: "", draggable: "false" });
    stage.append(img);
    const tray = el("div", { class: "lbq-tray", role: "list" });
    let picked = null;
    const pick = (chip) => {
      if (picked) picked.classList.remove("is-picked");
      picked = picked === chip ? null : chip;
      if (picked) picked.classList.add("is-picked");
    };
    const chip = (label, data) => {
      const c = el("button", { type: "button", class: "lbq-chip", draggable: "true", role: "listitem" }, label);
      c._data = data;
      c.addEventListener("click", () => pick(c));
      c.addEventListener("dragstart", (e) => { picked = c; e.dataTransfer.setData("text/plain", "x"); });
      return c;
    };
    return { stage, img, tray, chip, getPicked: () => picked, clear: () => { if (picked) picked.classList.remove("is-picked"); picked = null; } };
  }

  R.ddimageortext = (q, base) => {
    const b = makeBoard(q, base);
    const drags = q.drags;
    const usedIn = new Map(); // drag no -> zone
    const zones = q.drops.map((d) => {
      const z = el("button", { type: "button", class: "lbq-drop", "aria-label": "Zone vide" });
      z._drop = d; z._val = null;
      b.stage.append(z);
      const place = () => {
        const c = b.getPicked(); if (!c || locked) { if (z._val && !locked) setZone(z, null); return; }
        setZone(z, c._data); b.clear();
      };
      z.addEventListener("click", place);
      z.addEventListener("dragover", (e) => e.preventDefault());
      z.addEventListener("drop", (e) => { e.preventDefault(); place(); });
      return z;
    });
    let locked = false;
    const chips = shuffle(drags.filter((g) => q.drops.some(() => true))).map((g) => b.chip(g.text, g));
    b.tray.append(...chips);
    function setZone(z, g) {
      if (g && !g.infinite) zones.forEach((o) => { if (o !== z && o._val === g) setZone(o, null); });
      z._val = g;
      z.textContent = g ? g.text : "";
      z.classList.toggle("is-filled", !!g);
      z.setAttribute("aria-label", g ? "Zone : " + g.text : "Zone vide");
      chips.forEach((c) => c.classList.toggle("is-used", !c._data.infinite && zones.some((o) => o._val === c._data)));
    }
    const layout = () => {
      const W = b.img.naturalWidth || 600, H = b.img.naturalHeight || 400;
      zones.forEach((z) => { z.style.left = (z._drop.x / W * 100) + "%"; z.style.top = (z._drop.y / H * 100) + "%"; });
      const longest = Math.max(...drags.map((g) => g.text.length));
      b.stage.style.setProperty("--zone-w", Math.min(34, Math.max(14, longest * 1.25 + 4)) + "%");
    };
    b.img.addEventListener("load", layout); layout();
    return {
      node: el("div", { class: "lbq-dd" }, el("p", { class: "lbq-hint" }, "Choisissez une étiquette, puis cliquez sur la case où elle va. Cliquez une case remplie pour la vider."), b.tray, b.stage),
      grade() {
        const ok = zones.filter((z) => z._val && z._val.no === z._drop.choice).length;
        return { score: ok / zones.length, answered: zones.some((z) => z._val) };
      },
      reveal() {
        locked = true;
        zones.forEach((z) => {
          const good = z._val && z._val.no === z._drop.choice;
          z.classList.add(good ? "is-right" : "is-wrong");
          z.disabled = true;
          if (!good) { const exp = drags.find((g) => g.no === z._drop.choice); z.textContent = ""; z.append(el("s", {}, z._val ? z._val.text : "—"), " ", el("span", {}, exp ? exp.text : "")); }
        });
        chips.forEach((c) => (c.disabled = true));
      },
    };
  };

  const inZone = (z, x, y) => {
    if (z.shape === "rectangle") return x >= z.x && x <= z.x + z.w && y >= z.y && y <= z.y + z.h;
    if (z.shape === "circle") return (x - z.x) ** 2 + (y - z.y) ** 2 <= z.r ** 2;
    let c = false; const p = z.points;
    for (let i = 0, j = p.length - 1; i < p.length; j = i++)
      if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) c = !c;
    return c;
  };

  R.ddmarker = (q, base) => {
    const b = makeBoard(q, base);
    const markers = []; // {drag, x, y, node}
    let locked = false;
    const chips = q.drags.map((g) => b.chip(g.text, g));
    b.tray.append(...chips);
    const refresh = () => chips.forEach((c) => c.classList.toggle("is-used", markers.filter((m) => m.drag === c._data).length >= c._data.count));
    const place = (clientX, clientY) => {
      const c = b.getPicked(); if (!c || locked) return;
      const r = b.img.getBoundingClientRect();
      const W = b.img.naturalWidth, H = b.img.naturalHeight;
      const x = (clientX - r.left) / r.width * W, y = (clientY - r.top) / r.height * H;
      const same = markers.filter((m) => m.drag === c._data);
      if (same.length >= c._data.count) { same[0].node.remove(); markers.splice(markers.indexOf(same[0]), 1); }
      const node = el("button", { type: "button", class: "lbq-marker", title: "Retirer" }, c._data.text);
      node.style.left = (x / W * 100) + "%"; node.style.top = (y / H * 100) + "%";
      const m = { drag: c._data, x, y, node };
      node.addEventListener("click", (e) => { e.stopPropagation(); if (locked) return; node.remove(); markers.splice(markers.indexOf(m), 1); refresh(); });
      markers.push(m); b.stage.append(node); b.clear(); refresh();
    };
    b.stage.addEventListener("click", (e) => place(e.clientX, e.clientY));
    b.stage.addEventListener("dragover", (e) => e.preventDefault());
    b.stage.addEventListener("drop", (e) => { e.preventDefault(); place(e.clientX, e.clientY); });
    return {
      node: el("div", { class: "lbq-dd" }, el("p", { class: "lbq-hint" }, "Choisissez une étiquette, puis cliquez sur l'image à l'endroit du tissu. Le point de repère est le coin supérieur gauche de l'étiquette. Toutes les étiquettes ne sont pas forcément utiles."), b.tray, b.stage),
      grade() {
        let ok = 0;
        q.zones.forEach((z) => { if (markers.some((m) => m.drag.no === z.choice && inZone(z, m.x, m.y))) ok++; });
        const wrong = markers.filter((m) => !q.zones.some((z) => z.choice === m.drag.no && inZone(z, m.x, m.y))).length;
        return { score: Math.max(0, (ok - wrong * 0.5) / q.zones.length), answered: markers.length > 0 };
      },
      reveal() {
        locked = true; chips.forEach((c) => (c.disabled = true));
        const W = b.img.naturalWidth, H = b.img.naturalHeight;
        markers.forEach((m) => m.node.classList.add(q.zones.some((z) => z.choice === m.drag.no && inZone(z, m.x, m.y)) ? "is-right" : "is-wrong"));
        q.zones.filter((z) => z.shape === "rectangle").forEach((z) => {
          const g = q.drags.find((d) => d.no === z.choice);
          const box = el("div", { class: "lbq-zone" }, el("span", {}, g ? g.text : ""));
          Object.assign(box.style, { left: z.x / W * 100 + "%", top: z.y / H * 100 + "%", width: z.w / W * 100 + "%", height: z.h / H * 100 + "%" });
          b.stage.append(box);
        });
      },
    };
  };

  // Menus déroulants intégrés au texte (gapselect et combined)
  function inlineSelects(html, specFor) {
    const wrap = el("div", { class: "lbq-gaps" });
    const gaps = [];
    const parts = html.split(/(\[\[[^\]]+\]\])/);
    wrap.innerHTML = parts.map((p, i) => (/^\[\[/.test(p) ? `<span data-gap="${i}"></span>` : p)).join("");
    parts.forEach((p, i) => {
      if (!/^\[\[/.test(p)) return;
      const spec = specFor(p.slice(2, -2));
      const host = wrap.querySelector(`[data-gap="${i}"]`);
      if (!spec) { host.textContent = "…"; return; }
      if (spec.type === "check") {
        const rows = spec.answers.map((a) => { const inp = el("input", { type: "checkbox" }); return { a, inp, lab: el("label", { class: "lbq-opt" }, inp, el("span", { html: a.html })) }; });
        host.replaceWith(el("div", { class: "lbq-opts" }, rows.map((r) => r.lab)));
        gaps.push({ check: rows });
        return;
      }
      const sel = el("select", { class: "lbq-select" }, el("option", { value: "" }, "…"), shuffle(spec.options).map((o) => el("option", { value: o }, o)));
      host.replaceWith(sel);
      gaps.push({ sel, correct: spec.correct });
    });
    return {
      node: wrap,
      grade() {
        let s = 0;
        gaps.forEach((g) => {
          if (g.sel) s += g.sel.value === g.correct ? 1 : 0;
          else s += g.check.every((r) => r.inp.checked === r.a.fraction > 0) ? 1 : 0;
        });
        return { score: gaps.length ? s / gaps.length : 0, answered: gaps.some((g) => (g.sel ? g.sel.value : g.check.some((r) => r.inp.checked))) };
      },
      reveal() {
        gaps.forEach((g) => {
          if (g.sel) {
            g.sel.disabled = true;
            const ok = g.sel.value === g.correct;
            g.sel.classList.add(ok ? "is-right" : "is-wrong");
            if (!ok) g.sel.after(el("span", { class: "lbq-expected" }, g.correct));
          } else g.check.forEach((r) => { r.inp.disabled = true; if (r.a.fraction > 0) r.lab.classList.add("is-right"); else if (r.inp.checked) r.lab.classList.add("is-wrong"); });
        });
      },
    };
  }

  R.gapselect = (q) => {
    const w = inlineSelects(q.text, (k) => {
      const o = q.options[+k - 1]; if (!o) return null;
      return { type: "select", correct: o.text, options: q.options.filter((x) => x.group === o.group).map((x) => x.text) };
    });
    w.replacesText = true;
    return w;
  };

  R.combined = (q) => {
    const w = inlineSelects(q.text, (k) => {
      const key = k.split(":")[0]; const s = q.subs[key];
      if (!s) return null;
      if (s.type === "select") return { type: "select", correct: s.options[0], options: s.options };
      if (s.type === "check") return s;
      return null;
    });
    w.replacesText = true;
    return w;
  };

  R.wordselect = (q) => {
    const wrap = el("div", { class: "lbq-words", html: q.text });
    const [o, c] = [q.delims[0], q.delims[1]];
    const re = new RegExp("\\" + o + "([^\\" + c + "]+)\\" + c);
    const tokens = [];
    // jetons = spans colorés « feuilles » (sans span coloré à l'intérieur)
    [...wrap.querySelectorAll("span[style*='color']")].filter((s) => !s.querySelector("span[style*='color']")).forEach((s) => {
      const raw = s.textContent.trim();
      if (!raw || /^rgb\(51/.test(s.style.color)) return;
      const m = raw.match(re);
      const label = m ? m[1] : raw;
      const btn = el("button", { type: "button", class: "lbq-word", "aria-pressed": "false" }, label);
      btn.addEventListener("click", () => { if (btn.disabled) return; btn.setAttribute("aria-pressed", btn.getAttribute("aria-pressed") === "true" ? "false" : "true"); });
      tokens.push({ btn, correct: !!m });
      s.replaceWith(btn);
    });
    const nOk = tokens.filter((t) => t.correct).length;
    const node = el("div", {}, q.intro ? el("div", { class: "lbq-hint", html: q.intro }) : null, wrap);
    return {
      node, replacesText: true,
      grade() {
        const sel = tokens.filter((t) => t.btn.getAttribute("aria-pressed") === "true");
        const good = sel.filter((t) => t.correct).length, bad = sel.length - good;
        return { score: Math.max(0, (good - bad * 0.5) / nOk), answered: sel.length > 0 };
      },
      reveal() {
        tokens.forEach((t) => {
          t.btn.disabled = true;
          const on = t.btn.getAttribute("aria-pressed") === "true";
          if (t.correct) t.btn.classList.add(on ? "is-right" : "is-missed");
          else if (on) t.btn.classList.add("is-wrong");
        });
      },
    };
  };

  // ---------- déroulé du quiz ----------
  async function mount(root) {
    const src = root.dataset.src;
    const base = src.replace(/\/[^/]+$/, "");
    const key = "lbir1151:quiz:" + (root.dataset.key || "default");
    let all;
    try { all = await (await fetch(src)).json(); }
    catch (e) { root.textContent = "Les questions n'ont pas pu être chargées. Ouvrez le site via un serveur web (par ex. « quarto preview »)."; return; }
    const ids = (root.dataset.ids || "").split(",").map((s) => s.trim()).filter(Boolean);
    const pool = (ids.length ? ids.map((i) => all[i]) : Object.values(all)).filter((q) => q && !q.unsupported && R[q.type]);

    const head = el("div", { class: "lbq-head" });
    const body = el("div", { class: "lbq-body" });
    put(root, head, body);

    function intro() {
      const rec = store.get(key, null);
      put(head, );
      put(body, 
        el("p", { class: "lbq-lead" }, `${pool.length} questions, tirées dans un ordre aléatoire. Vous voyez la correction après chaque réponse.`),
        rec ? el("p", { class: "lbq-best" }, `Votre meilleur score : ${rec.best} / ${rec.n} (dernière tentative le ${new Date(rec.date).toLocaleDateString("fr-BE")}).`) : null,
        el("div", { class: "lbq-actions" },
          el("button", { type: "button", class: "lbq-btn lbq-primary", onclick: () => run(shuffle(pool)) }, rec ? "Recommencer le quiz" : "Commencer le quiz"),
          pool.length > 10 ? el("button", { type: "button", class: "lbq-btn", onclick: () => run(shuffle(pool).slice(0, 10)) }, "Série courte de 10") : null)
      );
    }

    function run(list) {
      let i = 0, total = 0;
      const results = [];
      const bar = el("div", { class: "lbq-bar" }, el("span"));
      const count = el("span", { class: "lbq-count" });
      put(head, count, bar);
      const step = () => {
        const q = list[i];
        count.textContent = `Question ${i + 1} sur ${list.length}`;
        bar.firstChild.style.width = (i / list.length * 100) + "%";
        const w = R[q.type](q, base);
        const text = (q.text || "").replace(/\{IMG\}/g, base);
        const fb = el("div", { class: "lbq-feedback", role: "status", "aria-live": "polite" });
        const check = el("button", { type: "button", class: "lbq-btn lbq-primary" }, "Vérifier");
        const next = el("button", { type: "button", class: "lbq-btn lbq-primary", hidden: true }, i + 1 < list.length ? "Question suivante" : "Voir mon score");
        const card = el("article", { class: "lbq-card" },
          w.replacesText ? null : el("div", { class: "lbq-q", html: text }),
          w.node, fb, el("div", { class: "lbq-actions" }, check, next));
        put(body, card);
        card.querySelectorAll("img").forEach((im) => { if (im.getAttribute("src")) im.setAttribute("src", im.getAttribute("src").replace(/\{IMG\}/g, base)); });
        card.setAttribute("tabindex", "-1");
        card.focus({ preventScroll: true });
        if (w.focus) w.focus();
        check.addEventListener("click", () => {
          const g = w.grade();
          if (!g.answered) { fb.className = "lbq-feedback is-empty"; fb.textContent = "Répondez avant de vérifier."; return; }
          w.reveal();
          total += g.score; results.push({ q, score: g.score });
          const pct = Math.round(g.score * 100);
          fb.className = "lbq-feedback " + (g.score >= 0.99 ? "is-right" : g.score > 0 ? "is-partial" : "is-wrong");
          put(fb, [el("strong", {}, g.score >= 0.99 ? "Correct." : g.score > 0 ? `Partiellement correct (${pct} %).` : "Incorrect."),
            q.feedback ? el("div", { html: q.feedback }) : null].filter(Boolean));
          check.hidden = true; next.hidden = false; next.focus();
        });
        next.addEventListener("click", () => { i++; i < list.length ? step() : end(); });
      };
      const end = () => {
        bar.firstChild.style.width = "100%";
        const score = Math.round(total * 10) / 10;
        const prev = store.get(key, null);
        store.set(key, { best: Math.max(score, prev && prev.n === list.length ? prev.best : 0), n: list.length, last: score, date: Date.now() });
        const missed = results.filter((r) => r.score < 0.99);
        count.textContent = "Terminé";
        put(body, el("article", { class: "lbq-card lbq-end" },
          el("p", { class: "lbq-score" }, el("strong", {}, String(score)), ` / ${list.length}`),
          missed.length ? el("div", {}, el("p", {}, "À revoir :"), el("ul", {}, missed.map((r) => el("li", {}, plain(r.q.text).slice(0, 140) || r.q.name)))) : el("p", {}, "Aucune erreur. Bravo !"),
          el("div", { class: "lbq-actions" },
            missed.length ? el("button", { type: "button", class: "lbq-btn lbq-primary", onclick: () => run(shuffle(missed.map((r) => r.q))) }, `Refaire les ${missed.length} questions ratées`) : null,
            el("button", { type: "button", class: "lbq-btn", onclick: intro }, "Retour"))));
      };
      step();
    }
    intro();
  }

  // ---------- cartes mémoire ----------
  function mountCards(root) {
    const cards = JSON.parse(root.querySelector("script[type='application/json']").textContent);
    let deck = shuffle(cards), i = 0, flipped = false;
    const face = el("button", { type: "button", class: "lbf-card", "aria-live": "polite" });
    const count = el("span", { class: "lbq-count" });
    const draw = () => {
      const c = deck[i];
      put(face, flipped ? el("div", { class: "lbf-back", html: c.back }) : el("div", { class: "lbf-front" }, c.front));
      face.classList.toggle("is-flipped", flipped);
      face.setAttribute("aria-label", flipped ? "Définition. Cliquez pour revoir le terme." : `Terme : ${c.front}. Cliquez pour voir la définition.`);
      count.textContent = `Carte ${i + 1} sur ${deck.length}`;
    };
    face.addEventListener("click", () => { flipped = !flipped; draw(); });
    const go = (d) => { i = (i + d + deck.length) % deck.length; flipped = false; draw(); };
    put(root, el("div", { class: "lbq-head" }, count),
      face,
      el("div", { class: "lbq-actions" },
        el("button", { type: "button", class: "lbq-btn", onclick: () => go(-1) }, "Précédente"),
        el("button", { type: "button", class: "lbq-btn lbq-primary", onclick: () => go(1) }, "Suivante"),
        el("button", { type: "button", class: "lbq-btn", onclick: () => { deck = shuffle(cards); i = 0; flipped = false; draw(); } }, "Mélanger")));
    draw();
  }

  const boot = () => {
    document.querySelectorAll(".lb-quiz").forEach(mount);
    document.querySelectorAll(".lb-cards").forEach(mountCards);
  };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", boot) : boot();
})();
