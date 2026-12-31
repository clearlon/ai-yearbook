function render(d, meta) {
  const escapeText = (s) => String(s).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  const f = (n) => n.toLocaleString("en-US"),
    sum = (a) => a.reduce((x, y) => x + y, 0),
    total = sum(d.days),
    percent = (n, t = total) => ((100 * n) / t).toFixed(1) + "%",
    times = (n, fn) => Array.from({ length: n }, (_, i) => fn(i)).join("");
  const W = "#f3f2fb",
    T = "#c9c6e6",
    H = "#aaa7c7",
    V = "#b7a6ff",
    PL = "#cfc4ff",
    P = "#8f7dff",
    U = "#5ed6f2",
    M = "#5fe3b6",
    Y = "#f6cf6a",
    K = "#fb8fcb",
    R = "#ff7a90",
    D = "#111122",
    grid = "#ffffff1f",
    A = [V, U, M, Y, K, "#9485ff", "#cae4ff", "#f3a47b", "#9593c2"];
  const t = (x, y, val, s = 18, c = W, b = 500, a = "start", ls = 0, attr = "") =>
    `<text x="${x}" y="${y}" font-size="${s}" fill="${c}" font-weight="${b}" text-anchor="${a}" letter-spacing="${ls}" ${attr}>${escapeText(val)}</text>`;
  const n = (x, y, val, s = 55, c = PL, a = "start") => t(x, y, val, s, c, 680, a, -0.045 * s);
  const box = (x, y, w, h, c, r = 0, attr = "") =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${c}" ${attr}/>`;
  const dot = (x, y, r, c, a = "") => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}" ${a}/>`;
  const path = (v, c, k = 1, a = "") =>
    `<path d="${v}" fill="none" stroke="${c}" stroke-width="${k}" stroke-linejoin="round" stroke-linecap="round" ${a}/>`;
  const sep = (y) => path(`M0 ${y} H450`, grid);
  const lbl = (x, y, v, c = H, s = 15, a = "start") => t(x, y, v, s, c, 520, a);
  const hd = (x, y, s, z = 31, c = W) => t(x, y, s, z, c, 660, "start", -0.65);
  const chip = (x, y, s, c = V, w = 104) =>
    box(x, y - 21, w, 30, c + "1a", 9) + t(x + w / 2, y, s, 14.5, c, 570, "middle");
  const datum = (x, y, title, v, c = PL, size = 38) =>
    lbl(x, y, title, H, 16) + n(x - 1, y + size + 9, v, size, c);
  const triple = (y, labels, vs, cs = [V, U, M]) =>
    sep(y) +
    times(
      3,
      (i) =>
        datum([0, 161, 320][i], y + 33, labels[i], vs[i], cs[i], 32) +
        (i ? path("M" + [0, 142, 301][i] + " " + (y + 21) + "v56", grid) : ""),
    );
  const ordered = (o) => Object.entries(o).sort((a, b) => b[1] - a[1]);
  const labelColor = (k) => (k === "cursor" ? "#aaacb2" : meta[k].color);
  function def(id, stops) {
    return (
      '<linearGradient id="' +
      id +
      '" x2="0" y2="1">' +
      stops.map(([o, c]) => '<stop offset="' + o + '" stop-color="' + c + '"/>').join("") +
      "</linearGradient>"
    );
  }
  const defs =
    '<svg width="0" height="0" style="position:absolute"><defs>' +
    def("purple", [
      [0, "#b7a6ff"],
      [1, "#6452df"],
    ]) +
    def("ice", [
      [0, "#91eaf9"],
      [1, "#408cab"],
    ]) +
    def("area", [
      [0, "#987cff55"],
      [1, "#987cff00"],
    ]) +
    def("bluearea", [
      [0, "#5ed6f23d"],
      [1, "#5ed6f200"],
    ]) +
    "</defs></svg>";
  function bars(
    values,
    y,
    h,
    { labels = mn, colors = [], show = [], size = 14, max = Math.max(...values), labelStep = 1 } = {},
  ) {
    let w = 450 / values.length,
      ww = Math.min(41, w * 0.65),
      s = "";
    for (let i = 0; i <= 3; i++) s += path("M0 " + (y + (h * i) / 3) + "H450", grid, 1, 'stroke-dasharray="4 6"');
    values.forEach((v, i) => {
      const x = w * (i + 0.5),
        z = (v / (max || 1)) * h;
      let c = colors[i] || "url(#purple)";
      if (v) s += box(x - ww / 2, y + h - z, ww, z, c, Math.min(z / 2, 5));
      if (i % labelStep === 0) s += lbl(x, y + h + 26, labels[i], H, size, "middle");
      if (show.includes(i)) s += t(x, y + h - z - 10, f(v), size, W, 620, "middle");
    });
    return s;
  }
  function ranks(
    items,
    y,
    gap,
    {
      offset = 127,
      right = 370,
      colors = A,
      max = items[0][1],
      label = (v) => f(v),
      size = 17,
      logos = false,
    } = {},
  ) {
    return items
      .map(([key, v], i) => {
        let top = y + i * gap,
          fg = logos ? meta[key].color : colors[i % colors.length],
          w = right - offset;
        return (
          (logos ? icon(key, 0, top - 13, 26) : "") +
          t(logos ? 35 : 0, top + 6, logos ? meta[key].name : key, size, T, 540) +
          box(offset, top - 5, w, 10, "#ffffff10", 5) +
          box(offset, top - 5, (w * v) / max, 10, fg, 5) +
          t(449, top + 6, label(v), size + 1, W, 610, "end")
        );
      })
      .join("");
  }
  function donut(a, cx, cy, r, sw) {
    let off = 0,
      tot = sum(a.map((p) => p[0])),
      per = 2 * Math.PI * r;
    return a
      .map(([v, c]) => {
        let len = (per * v) / tot;
        const s = dot(
          cx,
          cy,
          r,
          "none",
          `stroke="${c}" stroke-width="${sw}" stroke-dasharray="${Math.max(0, len - 3)} ${per}" stroke-dashoffset="${-off}" transform="rotate(-90 ${cx} ${cy})"`,
        );
        off += len;
        return s;
      })
      .join("");
  }
  function calendar(y) {
    let s = "",
      step = 12.3;
    const scale = ["#222238", "#3a3297", "#5748ce", "#7b69f6", "#b7a6ff"];
    let i = 0;
    for (let m = 0; m < 12; m++) {
      let x = 2 + 114 * (m % 4),
        yy = y + 111 * Math.floor(m / 4);
      let offset = (new Date(Date.UTC(d.year, m, 1)).getUTCDay() + 6) % 7;
      s += lbl(x, yy, m + 1 + " 月", T, 14.5);
      for (let j = 0; j < new Date(Date.UTC(d.year, m + 1, 0)).getUTCDate() && i < d.days.length; j++, i++) {
        let v = d.days[i],
          c = scale[v === 0 ? 0 : v < 15 ? 1 : v < 40 ? 2 : v < 85 ? 3 : 4];
        s += box(x + ((j + offset) % 7) * 13.8, yy + 11 + Math.floor((j + offset) / 7) * step, 11, 10, c, 2);
      }
    }
    return s;
  }
  const mn = Array.from({ length: 12 }, (_, i) => i + 1);
  const ids = ordered(d.sources).map(([k]) => k);
  const last = ordered(d.nightAgents);
  const months = d.months.map((m) => sum(Object.values(m)));
  const active = d.days.filter(Boolean).length;
  const name = (k) => meta[k].name;
  const icon = (k, x, y, r) => {
    const id = "phase-icon-" + k;
    const shape = document.getElementById(id)
      ? '<use href="#' + id + '"/>'
      : box(0, 0, 24, 24, meta[k].color, 6) + t(12, 17, name(k)[0], 15, D, 750, "middle");
    return (
      '<svg x="' +
      x +
      '" y="' +
      y +
      '" width="' +
      r +
      '" height="' +
      r +
      '" color="' +
      W +
      '" viewBox="0 0 24 24">' +
      shape +
      "</svg>"
    );
  };
  function card(key, english, content, foot, through = d.through) {
    const page = document.getElementById("page").content.cloneNode(true);
    page.querySelector(".poster").dataset.kind = key;
    page.querySelector(".range").textContent =
      (d.demo ? "演示数据 · " : "") + d.year + " 年度报告　01.01 – " + through.slice(5).replace("-", ".");
    page.querySelector(".plot").innerHTML =
      t(0, 13, english, 13, "#9f93fe", 700, "start", 2.45) + content + sep(535) + lbl(0, 565, foot, H, 14.5);
    document.querySelector("main").append(page);
  }
  document.body.insertAdjacentHTML("afterbegin", defs);
  // Each year is a set of heatmap glyphs. Assign calendar days in reading order.
  function yearGrid() {
    const top = ["001111100", "011111110", "111111111"],
      bottom = top.slice().reverse();
    const side = "111000111",
      full = "111111111",
      left = "111000000",
      right = "000000111";
    const run = (x, n) => Array(n).fill(x);
    const digits = [
      [...top, ...run(side, 8), ...bottom],
      ["000111000", "001111000", "011111000", "111111000", ...run("000111000", 7), ...run(full, 3)],
      [
        "011111110",
        "011111111",
        full,
        side,
        right,
        "000011111",
        "000111110",
        "001111100",
        "011111000",
        "111110000",
        "111100000",
        full,
        full,
        full,
      ],
      [...top, side, right, right, "001111110", "001111110", right, right, side, ...bottom],
      [
        "000011110",
        "000111110",
        "001111110",
        "011110110",
        "111100110",
        "111000110",
        "111000110",
        full,
        full,
        full,
        ...run("000001110", 4),
      ],
      [full, full, full, left, left, "111111110", full, full, right, right, side, ...bottom],
      [
        "001111110",
        "011111111",
        full,
        side,
        left,
        left,
        "111111110",
        full,
        full,
        side,
        side,
        full,
        "011111110",
        "011111110",
      ],
      [
        full,
        full,
        full,
        right,
        "000001111",
        "000011110",
        "000111100",
        "001111000",
        "011110000",
        ...run("011100000", 5),
      ],
      [...top, side, side, side, "011111110", "011111110", side, side, side, ...bottom],
      [...top, side, side, full, full, "011111111", right, right, side, ...bottom],
    ];
    const points = [];
    [...String(d.year)].forEach((num, k) => {
      for (let x = 0; x < 9; x++)
        digits[num].forEach((row, y) => {
          if (row[x] === "1") points.push([11 * k + x, y]);
        });
    });
    const palette = ["#343448", "#5c4ddd", "#7e6af9", "#a195ff", "#cec3ff"];
    const yearLength = new Date(Date.UTC(d.year, 1, 29)).getUTCMonth() === 1 ? 366 : 365;
    const step = 452 / 42;
    return (
      '<g id="activity">' +
      points
        .map(([x, y], i) => {
          // The digit shapes vary in area. Split a tile when two dates share it.
          const start = Math.floor((i * yearLength) / points.length);
          const count = Math.floor(((i + 1) * yearLength) / points.length) - start;
          const width = step / Math.max(1, count);
          return times(Math.max(1, count), (j) => {
            const v = count && d.days[start + j];
            return box(
              step * x + width * j,
              47 + step * y,
              width - 1.65,
              step - 1.65,
              palette[!v ? 0 : v < 15 ? 1 : v < 40 ? 2 : v < 85 ? 3 : 4],
              2,
            );
          });
        })
        .join("") +
      "</g>"
    );
  }
  {
    let a = yearGrid() + hd(-2, 272, "我和 AI 的 " + active + " 天", 53) + lbl(0, 317, d.motto, T, 21) + sep(349);
    const metrics = [
      [0, f(total), "发给 AI 的消息 / 条", V],
      [183, f(d.midnight), "聊到凌晨 / 晚", U],
      [339, d.latest?.clock || "—", "最晚发言", V],
    ];
    for (const [x, v, l, c] of metrics) a += n(x, 407, v, 38, c) + lbl(x, 440, l, T, 16);
    const width = Math.min(52, 450 / ids.length),
      r = Math.min(34, width - 2);
    ids.forEach((k, i) => (a += icon(k, 225 + width * (i - (ids.length - 1) / 2) - r / 2, 494 - r / 2, r)));
    const note =
      ids.length === 1
        ? "这一年，我和 " + name(ids[0]) + " 聊了 " + f(total) + " 条消息。"
        : last.length && last[0][1] !== last[1]?.[1] && d.sources[ids[0]] !== d.sources[ids[1]]
          ? "聊得最多的是 " + name(ids[0]) + "，最常陪到最后的是" + name(last[0][0]) + "。"
          : "这一年，我和 " + ids.length + " 个 Agent 聊过天。";
    card("cover", "MY YEAR WITH AI", a, note);
  }
  // Missing months create gaps, not interpolated activity.
  function trend(values, max, color, diamond = false, offset = 0) {
    let points = [],
      s = "";
    function flush() {
      if (points.length >= 2) s += path("M" + points.join("L"), color, 3);
      points = [];
    }
    values.forEach((v, i) => {
      if (v == null) {
        flush();
        return;
      }
      points.push(51 + i * 34.6 + " " + (406 - ((v - offset) * 179) / (max - offset)));
    });
    flush();
    values.forEach((v, i) => {
      if (v == null) return;
      const x = 51 + i * 34.6,
        y = 406 - ((v - offset) * 179) / (max - offset),
        edge = 'stroke="#19192c" stroke-width="1.5"';
      s += diamond
        ? box(x - 5, y - 5, 10, 10, color, 1, 'transform="rotate(45 ' + x + " " + y + ')" ' + edge)
        : dot(x, y, 5, color, edge);
    });
    return s;
  }
  function axes(ticks, end) {
    return (
      times(ticks.length, (i) => {
        const y = 406 - (i * 179) / (ticks.length - 1);
        return (
          path("M51 " + y + "H433", grid, 1, 'stroke-dasharray="5 5"') + lbl(40, y + 5, ticks[i], H, 14, "end")
        );
      }) + times(12, (i) => lbl(51 + i * 34.6, 430, i + 1, i === end ? W : H, 14, "middle"))
    );
  }
  if (d.comparison) {
    const { ai, wx, through } = d.comparison,
      i = ai.length - 1;
    const step = Math.max(1, Math.ceil(Math.max(...wx, ...ai) / 3 / 100) * 100);
    let a = hd(0, 59, i + 1 + " 月，我发给 AI 的消息，", 30);
    a += wx[i]
      ? hd(0, 106, "是发给人类的", 30) + n(192, 108, (ai[i] / wx[i]).toFixed(2) + " 倍", 43, V)
      : hd(0, 106, "一共有 " + f(ai[i]) + " 条。", 30);
    a += lbl(
      0,
      147,
      d.compareNote || "今年有 " + ai.filter((v, j) => v > wx[j]).length + " 个月，发给 AI 的消息更多。",
      T,
      18,
    );
    a +=
      dot(6, 192, 5, M) +
      t(21, 198, "微信 · 和人聊天", 17, M) +
      box(193, 187, 10, 10, V, 1, 'transform="rotate(45 198 192)"') +
      t(214, 198, "AI", 17, V) +
      lbl(450, 198, "每月发送条数", H, 15, "end");
    a +=
      box(37 + i * 34.6, 218, 28, 220, "#b7a6ff15", 8) +
      axes([0, step, 2 * step, 3 * step].map(f), i) +
      trend(wx, step * 3, M) +
      trend(ai, step * 3, V, true);
    a +=
      box(0, 457, 450, 59, "#0b0b1b99", 14) +
      t(16, 494, i + 1 + " 月", 18) +
      t(102, 494, "微信", 16, M) +
      n(145, 495, f(wx[i]), 25, M) +
      t(272, 494, "AI", 17, V) +
      n(303, 495, f(ai[i]), 25, V);
    card("compare", "WECHAT × AGENT", a, "与人聊天仅统计微信私聊和群聊中我发出的文字", through);
  } else {
    const peak = Math.max(...months);
    card(
      "volume",
      "MONTHLY ACTIVITY",
      hd(0, 62, "这一年，我给 AI 发了") +
        n(0, 151, f(total) + " 条消息", 51, V) +
        lbl(0, 211, months.indexOf(peak) + 1 + " 月最忙，发了 " + f(peak) + " 条。", T, 20) +
        bars(months, 270, 188, { colors: months.map((v) => (v === peak ? U : "url(#purple)")) }),
      "按自然月统计本人发言，剔除后台任务和估算时间",
    );
  }
  {
    const leading = d.months.map((m) => {
      const q = ordered(m);
      return q.filter(([, v]) => v === q[0][1]).map(([k]) => k);
    });
    const winners = [...new Set(leading.flat())];

    const selected = winners.length <= 4 ? winners : ids.filter((k) => winners.includes(k)).slice(0, 4);
    const rest = ids.filter((k) => !selected.includes(k));
    const wins = selected.map((k) => leading.flatMap((leaders, i) => (leaders.includes(k) ? [i + 1] : [])));
    const leadMonths = Math.max(...wins.map((a) => a.length));
    const leader = wins.findIndex((a) => a.length === leadMonths);
    const tie = leading.some((a) => a.length > 1);
    const m = wins[leader];
    const consecutive = m.length > 1 && m.at(-1) - m[0] + 1 === m.length && !tie;
    const summary =
      name(selected[leader]) +
      (consecutive
        ? " 连续 " + leadMonths + " 个月领先。"
        : " 有 " + leadMonths + " 个月位居第一" + (tie ? "（含并列）。" : "。"));
    let a =
      hd(0, 58, "主力 Agent 变迁") +
      chip(316, 54, "共 " + ids.length + " 个 Agent", V, 134) +
      lbl(0, 93, d.historyNote || summary, T, 18);
    selected.forEach((k, i) => {
      const single = selected.length === 1;
      const x = (i % 2) * 231,
        width = single ? 450 : 218;
      const y = 113 + Math.floor(i / 2) * 71 + (selected.length <= 2 ? 36 : 0) + (!rest.length ? 28 : 0);
      const m = wins[i],
        span = m.length === 1 ? m[0] : m.at(-1) - m[0] + 1 === m.length ? m[0] + " – " + m.at(-1) : m.join("、");
      a +=
        box(x, y, width, 62, meta[k].color + "15", 9) +
        box(x, y, width, 3, meta[k].color, 1) +
        lbl(x + 12, y + 24, span + " 月", H, 14) +
        t(x + 12, y + 49, name(k), 19, labelColor(k), 620) +
        icon(k, x + width - 48, y + 16, 33);
    });
    const width = Math.min(92, 460 / Math.max(1, rest.length));
    rest.forEach((k, i) => {
      const x = (450 - width * rest.length) / 2 + width * i,
        r = Math.min(30, width - 6);
      a +=
        box(x + 2, 261, width - 4, 49, meta[k].color + "13", 8) +
        box(x + 2, 261, width - 4, 3, meta[k].color, 1) +
        icon(k, x + (width - r) / 2, 286 - r / 2, r);
    });
    a += lbl(0, 347, "每月发言量  /  条", T, 16) + lbl(450, 347, "颜色对应上方 Agent", H, 14, "end");
    for (let i = 0; i <= 3; i++) a += path("M0 " + (367 + 41 * i) + "H450", grid, 1, 'stroke-dasharray="5 5"');
    d.months.forEach((m, i) => {
      let x = 18.75 + i * 37.5,
        y = 490;
      for (let k of ids) {
        const h = ((m[k] || 0) * 123) / Math.max(...months);
        y -= h;
        if (h) a += box(x - 12, y, 24, h, meta[k].color, Math.min(1.6, h / 4));
      }
      a += lbl(x, 514, i + 1, H, 14, "middle");
    });
    card(
      "history",
      "AGENT HISTORY",
      a,
      winners.length > 4 ? "列出累计发言最多的四位月度主力" : "每月收到我消息最多的 Agent 为当月主力",
    );
  }
  if (d.latest) {
    const { clock, agent, day } = d.latest;
    const when = new Date(day + "T00:00Z"),
      period = +clock.slice(0, 2) < 6 ? "凌晨" : "";
    let a =
      hd(
        0,
        60,
        (when.getUTCFullYear() !== d.year ? "次年 " : "") +
          (when.getUTCMonth() + 1) +
          " 月 " +
          when.getUTCDate() +
          " 日" +
          period +
          "，我还在和" +
          name(agent) +
          "聊",
        27,
      ) +
      n(-4, 156, clock, 84, PL) +
      icon(agent, 360, 95, 65);
    const min = Math.floor(Math.min(...d.nightTimes.filter((v) => v !== null)) / 14400) * 14400;
    const start = Math.min(72000, min);
    const ticks = Array.from(
      { length: 5 },
      (_, j) => String(Math.floor((start + ((86400 - start) * j) / 4) / 3600 + 6) % 24).padStart(2, "0") + ":00",
    );
    a +=
      lbl(0, 200, "每月最晚发言时间", T, 17) +
      lbl(450, 200, "北京时间", H, 15, "end") +
      axes(ticks, -1) +
      trend(d.nightTimes, 86400, V, false, start);
    a +=
      sep(451) +
      n(0, 512, f(d.midnight), 52, U) +
      lbl(117, 489, "个夜晚", T, 19) +
      lbl(117, 518, d.midnight ? "过了零点，我还在给 AI 发消息。" : "没有记录到凌晨发言。", T, 17);
    card("night", "LAST ACTIVITY", a, "早上 6 点划分活跃日，凌晨发言显示实际日期");
  } else {
    card(
      "volume",
      "AFTER MIDNIGHT",
      hd(0, 65, "新年第一天，凌晨就聊上了。") +
        n(0, 155, f(total) + " 条消息", 52, V) +
        bars(d.hours.slice(0, 6), 250, 208, { labels: ["0 时", "1 时", "2 时", "3 时", "4 时", "5 时"] }),
      "仅有元旦清晨的记录，按看板口径归入上一年的夜晚",
    );
  }
  if (d.review) {
    const r = d.review,
      count = sum(r.byMonth);
    let a =
      hd(0, 61, "今年和 AI 聊天，我破防了几次？", 30) +
      n(-3, 144, f(count) + " 次", 60, R) +
      lbl(225, 112, "每 1000 条提问中，", T, 18) +
      lbl(225, 143, "约有 " + ((count / r.n) * 1000).toFixed(2) + " 次破防。", T, 18);
    if (r.phrase)
      a +=
        box(0, 169, 450, 60, "#ff7a9012", 12) +
        t(16, 206, (r.tied ? "并列" : "") + "最常说的一句", 18, T, 550) +
        t(442, 209, "「" + r.phrase + "」", 26, R, 670, "end");
    else a += lbl(0, 209, "已复核 " + f(r.n) + " 条提问。", T, 20);
    a +=
      lbl(0, 264, "每月识别出的破防次数", T, 17) +
      bars(r.byMonth, 299, 88, {
        colors: r.byMonth.map((v) => (v && v === Math.max(...r.byMonth) ? R : "url(#purple)")),
        show: mn.map((n) => n - 1),
      });
    a += triple(
      433,
      ["不耐烦", "发火", "爆粗口"],
      r.levels.map((v) => f(v) + " 次"),
      [Y, R, K],
    );
    card("review", "FRUSTRATION INDEX", a, "仅计已复核事件，同一事件中相同短语只计一次");
  } else {
    const peak = Math.max(...d.hours);
    card(
      "hours",
      "ACTIVE HOURS",
      hd(0, 61, "一天里，我什么时候话最多？") +
        n(0, 148, d.hours.indexOf(peak) + " 点", 64, U) +
        lbl(0, 200, "这一小时里，累计发出 " + f(peak) + " 条消息。", T, 19) +
        bars(d.hours, 275, 182, {
          labels: d.hours.map((_, i) => i),
          labelStep: 3,
          colors: d.hours.map((v) => (v === peak ? U : "url(#purple)")),
        }),
      "北京时间，横轴为 0 至 23 时，每小时一组",
    );
  }
  if (last.length) {
    const [k, c] = last[0];
    let a =
      hd(0, 59, "聊得最多的是 " + name(ids[0]) + "，", 29) + hd(0, 101, "最常陪到最后的是" + name(k) + "。", 29);
    if (last[1]?.[1] === c || d.sources[ids[0]] === d.sources[ids[1]])
      a = hd(0, 59, "每天最后一条消息，") + hd(0, 101, "我最常发给谁？");
    if (ids[0] === k && ids.length === 1)
      a = hd(0, 59, "每天的最后一条消息，") + hd(0, 101, "都发给了 " + name(k) + "。");
    a +=
      icon(k, 357, 145, 79) +
      n(-2, 207, c, 72, meta[k].color) +
      lbl(144, 205, "天", T, 23) +
      lbl(0, 255, "这 " + c + " 天里，我最后一个聊的 AI 都是" + name(k) + "。", T, 19);
    a +=
      sep(289) +
      lbl(0, 329, "最后一条消息发给了谁", T, 17) +
      lbl(448, 329, "按天统计", H, 15, "end") +
      ranks(last.slice(0, 4), 371, 42, {
        logos: true,
        offset: 151,
        right: 370,
        size: 16,
        label: (v) => v + " 天",
      });
    card("last", "LAST MESSAGE", a, sum(last.map((x) => x[1])) + " 个活跃日，早上 6 点换日，每天只计一次");
  } else {
    card(
      "rank",
      "AGENT RANKING",
      hd(0, 61, "我最常和谁聊天？") +
        ranks(ordered(d.sources).slice(0, 6), 143, 60, { logos: true, offset: 151, right: 370, size: 16 }),
      "仅统计本人发言，单位为条",
    );
  }
  {
    let best = 0,
      streak = 0,
      end = 0;
    d.days.forEach((v, i) => {
      streak = v ? streak + 1 : 0;
      if (streak > best) {
        best = streak;
        end = i;
      }
    });
    function day(i) {
      let dt = new Date(Date.UTC(d.year, 0, i + 1));
      return dt.getUTCMonth() + 1 + " 月 " + dt.getUTCDate() + " 日";
    }
    const note =
      best === 1
        ? "第一次是在 " + day(end) + "。"
        : day(end - best + 1) + " 至 " + day(end) + "，连续 " + best + " 天没断过。";
    let a = hd(0, 59, "我有 " + active + " 天，都在和 AI 聊天。", 29) + lbl(0, 101, note, T, 18);
    a +=
      calendar(150) +
      lbl(0, 511, "月内从周一排到周日", H, 15) +
      lbl(286, 511, "少", H, 14) +
      lbl(448, 511, "多", H, 14, "end");
    ["#222238", "#3a3297", "#5748ce", "#7b69f6", "#b7a6ff"].forEach(
      (c, i) => (a += box(309 + 24 * i, 497, 19, 17, c, 3)),
    );
    card("heat", "ACTIVITY HEATMAP", a, "每个方格代表一天，颜色越亮聊得越多");
  }
  {
    const q = ordered(d.moves),
      [k, v] = q[0];
    let a =
      hd(0, 60, q[1]?.[1] === v ? "我的提问画像" : "我最常做的事，是" + k + "。", 30) +
      lbl(0, 102, "我发出的 " + f(total) + " 条消息里，有 " + f(v) + " 条属于「" + k + "」。", T, 19);
    a +=
      donut(
        q.map(([, v], i) => [v, A[i]]),
        116,
        292,
        93,
        24,
      ) +
      n(116, 297, percent(v), 36, W, "middle") +
      lbl(116, 327, k, V, 17, "middle");
    q.forEach(
      ([name, v], i) =>
        (a +=
          dot(270, 185 + i * 36, 5, A[i]) +
          t(286, 191 + i * 36, name, 17, T) +
          t(447, 191 + i * 36, percent(v), 17, W, 620, "end")),
    );
    a +=
      sep(455) +
      lbl(
        0,
        501,
        q
          .slice(0, 2)
          .map(([key, x]) => key + " " + f(x) + " 条")
          .join("，") + "。",
        T,
        20,
      );
    card("style", "QUESTION STYLE", a, "按看板的语气规则估计，每条发言只计一种类型");
  }
  if (d.fees && !d.fees.missing) {
    const { cash, monthly, agents, deposit, estimated } = d.fees;
    const yuan = (v) =>
      (v < 0 ? "−" : "") +
      "¥" +
      (Math.abs(v) / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const sorted = ordered(agents);
    if (sorted.length > 6)
      sorted.splice(5, sorted.length - 5, ["其余合计", sum(sorted.slice(5).map((x) => x[1]))]);
    const [top, amount] = sorted[0];
    const shades = { Codex: P, Kimi: K, Cursor: "#8a8d95", WorkBuddy: U, DeepSeek: "#579afa", 火山引擎: Y };
    let a = hd(0, 59, "这一年，我为 AI 花了多少钱？", 29.5) + n(-2, 131, yuan(cash), 60, PL);
    a += lbl(
      0,
      171,
      cash > 0 && amount <= cash
        ? "其中 " + percent(amount, cash) + " 花在了 " + top + " 上。"
        : "按付款月统计实际净支出。",
      T,
      19,
    );
    const high = Math.max(0, ...monthly),
      low = Math.min(0, ...monthly),
      scale = 104 / (high - low || 1);
    a += lbl(0, 219, "每月支出  /  元", T, 16);
    if (high > 0) a += lbl(450, 219, monthly.indexOf(high) + 1 + " 月最高，" + yuan(high), U, 16, "end");
    const zero = 345 + scale * low;
    a += sep(zero);
    monthly.forEach((v, i) => {
      const x = (i + 0.5) * 37.5;
      if (v)
        a += box(
          x - 12,
          zero - Math.max(v, 0) * scale,
          24,
          Math.abs(v) * scale,
          v < 0 ? R : v === high ? U : "url(#purple)",
          4,
        );
      if (v === null) a += lbl(x, zero - 4, "–", H, 14, "middle");
      a += lbl(x, 371, i + 1, H, 14, "middle");
    });
    a += sep(389);
    sorted.forEach(([agent, v], i) => {
      const x = (i % 2) * 238,
        y = 419 + Math.floor(i / 2) * 41;
      a +=
        box(x, y - 6, 11, 11, shades[agent] || A[i], 3.5) +
        t(x + 19, y + 6, agent, 16, T, 550) +
        t(x + 212, y + 6, yuan(v), 17, W, 630, "end");
    });
    a += path("M225 407v104", grid);
    card(
      "fees",
      "AGENT COSTS",
      a,
      "含充值 " + yuan(deposit) + "，外币按月均汇率折算" + (estimated ? "，部分为估算" : ""),
    );
    document.querySelector("main .frame:last-child .plot").dataset.zero = zero;
  } else {
    const labels = ["1 – 10", "11 – 40", "41 – 100", "101 – 300", "超过 300"];
    const long = d.lengths.at(-1);
    card(
      "length",
      "MESSAGE LENGTH",
      hd(0, 62, "我给 AI 的消息，有多长？") +
        n(0, 152, percent(long), 63, V) +
        lbl(0, 203, "的消息超过了 300 个字符。", T, 19) +
        ranks(
          labels.map((k, i) => [k, d.lengths[i]]),
          266,
          53,
          { offset: 110, right: 350, size: 17, max: Math.max(...d.lengths), label: (v) => f(v) + " 条" },
        ),
      "按字符数分组，包含中英文、数字、符号和空格",
    );
  }
  // Fit varying source names, languages and large numbers without wrapping.
  for (const svg of document.querySelectorAll(".plot")) {
    const texts = [...svg.querySelectorAll("text")];
    const areas = [...svg.querySelectorAll(":scope > svg,:scope > rect")].filter(
      (e) => e.tagName === "svg" || +e.getAttribute("height") === 10,
    );
    for (const e of texts) {
      const x = +e.getAttribute("x"),
        y = +e.getAttribute("y");
      if (e.getAttribute("text-anchor") !== "start") continue;
      let right = 450;
      for (const other of texts) {
        const dx = +other.getAttribute("x") - x;
        if (dx <= 0 || Math.abs(+other.getAttribute("y") - y) > 10) continue;
        right = Math.min(right, (other.getAttribute("text-anchor") === "end" ? other.getBBox().x : x + dx) - 8);
      }
      for (const r of areas)
        if (
          +r.getAttribute("x") > x &&
          y >= +r.getAttribute("y") &&
          y <= +r.getAttribute("y") + +r.getAttribute("height") + 3
        )
          right = Math.min(right, +r.getAttribute("x") - 6);
      const width = e.getComputedTextLength();
      if (width > right - x && right > x + 22)
        e.setAttribute("font-size", (+e.getAttribute("font-size") * (right - x)) / width);
    }
  }
}
