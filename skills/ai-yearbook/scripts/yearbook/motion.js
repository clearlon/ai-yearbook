(index) => {
  const frames = [...document.querySelectorAll(".frame")];
  const poster = frames[index].querySelector(".poster"),
    id = poster.dataset.kind;
  frames.forEach((frame, i) => {
    if (i !== index) frame.remove();
  });
  window.scrollTo(0, 0);
  const s = poster.querySelector(".plot"),
    sel = (q) => [...s.querySelectorAll(q)],
    ns = s.namespaceURI;
  const funcs = [],
    att = (e, a) => {
      for (let k in a) e.setAttribute(k, a[k]);
      return e;
    },
    el = (name, obj, into = s) => {
      let e = att(document.createElementNS(ns, name), obj);
      into.append(e);
      return e;
    };
  const clamp = (x) => Math.min(1, Math.max(0, x)),
    smooth = (x) => clamp(x) ** 2 * (3 - 2 * clamp(x)),
    ease = (x) => 1 - (1 - clamp(x)) ** 3;
  const bell = (t, m, r) => (Math.abs(t - m) >= r ? 0 : (1 + Math.cos(((t - m) / r) * Math.PI)) / 2);
  const xy = (e) => {
    if (e.tagName === "svg") return ["x", "y"].map((k) => +e.getAttribute(k) + e.width.baseVal.value / 2);
    let b = e.getBBox();
    return [b.x + b.width / 2, b.y + b.height / 2];
  };
  const text = (y) => sel("text").find((e) => +e.getAttribute("y") === y);
  const pulse = (e, t0, r, amount = 0.05, col = "#b7a6ff") => {
    if (!e) return;
    const [x, y] = xy(e),
      orig = e.getAttribute("transform") || "";
    funcs.push((t) => {
      const a = bell(t, t0, r),
        sc = 1 + amount * a;
      e.setAttribute(
        "transform",
        a ? "translate(" + x + " " + y + ") scale(" + sc + ") translate(" + -x + " " + -y + ") " + orig : orig,
      );
      e.style.filter = a ? "drop-shadow(0px 0px " + 7 * a + "px " + col + "88)" : "none";
    });
  };
  const shine = (x, y, w, h, tm, dur, c) => {
    const clip = el("clipPath", { id: "clip" + funcs.length });
    el("rect", { x, y, width: w, height: h, rx: 8 }, clip);
    const group = el("g", { "clip-path": "url(#" + clip.id + ")" });
    const grad = el("linearGradient", { id: "gradient" + funcs.length, x1: 0, x2: 1, y1: 0, y2: 0.12 });
    [0, 0.5, 1].forEach((off, i) =>
      el("stop", { offset: off, "stop-color": c, "stop-opacity": i === 1 ? 0.18 : 0 }, grad),
    );
    const gleam = el("rect", { y, width: w * 0.5, height: h, fill: "url(#" + grad.id + ")" }, group);
    funcs.push((t) => {
      let u = (t - tm) / dur;
      att(gleam, { x: x + w * (1.5 * u - 0.5), opacity: bell(u, 0.5, 0.5) });
    });
  };
  const mark = poster.querySelector(".brand-mark svg");
  funcs.push((t) => {
    let a = t <= 1.5 ? 0 : smooth((t - 1.5) / 1.44);
    mark.style.transform = "rotate(" + 360 * a + "deg)";
  });
  const iconRow = sel(":scope > svg,:scope > image");
  if (id === "cover" || id === "heat") {
    const cells = id === "cover" ? sel("#activity rect") : sel('rect[width="11"]');

    cells.forEach((e, i) => {
      let [x, y] = xy(e),
        base = e.getAttribute("fill"),
        c = base.match(/\w\w/g).map((v) => parseInt(v, 16));
      if (["#343448", "#222238"].includes(base)) return;
      const p = id === "cover" ? (x / 450) * 0.87 + ((y - 47) / 153) * 0.13 : i / cells.length;
      const d =
        id === "cover" ? ((y - 47) / 153) * 0.25 + (x / 450) * 0.75 : (x / 450) * 0.7 + ((y - 160) / 307) * 0.3;
      funcs.push((t) => {
        const u = ease((t - p * 1.04) / 0.35),
          front = bell(t, p * 1.04 + 0.17, 0.18),
          a = bell(t, 1.74 + d * 0.95, 0.24);
        const strength = front * 0.64 + a * 0.8,
          sc = 0.7 + 0.3 * u + 0.09 * front + 0.08 * a;
        att(e, {
          opacity: 0.24 + 0.76 * u,
          fill: strength
            ? "rgb(" + c.map((v, j) => Math.round(v + ([228, 248, 255][j] - v) * strength)).join(",") + ")"
            : base,
          transform:
            sc === 1 ? "" : "translate(" + x + " " + y + ") scale(" + sc + ") translate(" + -x + " " + -y + ")",
        });
      });
    });
    if (id === "cover") {
      iconRow.forEach((e, i) => pulse(e, 1.81 + (i * 0.85) / iconRow.length, 0.255, 0.14));
      sel('text[y="407"]').forEach((e, i) => pulse(e, 0.42 + i * 0.3, 0.32, 0.038));
    } else {
      sel("text")
        .filter((e) => /^\d+ 月$/.test(e.textContent))
        .forEach((e, i) => pulse(e, 0.16 + i * 0.092, 0.16, 0.08));
    }
  }
  if (id === "compare" || id === "night") {
    const paths = sel('path[stroke-width="3"]');
    for (const line of paths) {
      const ghost = line.cloneNode(true);
      line.before(ghost);
      const length = line.getTotalLength();
      const tip = el("circle", { fill: "#ffffff", stroke: line.getAttribute("stroke"), "stroke-width": 2, r: 4 });
      funcs.push((t) => {
        const u = smooth(t / 1.34),
          pt = line.getPointAtLength(u * length);
        att(line, { "stroke-dasharray": length * u + " " + (length + 1) });
        att(ghost, { opacity: 0.15 * (1 - u) });
        att(tip, { cx: pt.x, cy: pt.y, opacity: bell(t, 0.67, 0.67) });
      });
    }
    const points = sel('circle[r="5"],rect[transform]').filter((e) => xy(e)[1] > 210);
    const end = Math.max(...points.map((e) => xy(e)[0])),
      peak = Math.min(...points.map((e) => xy(e)[1]));
    points.forEach((e) => {
      const [x, y] = xy(e),
        p = (x - 49) / 383;
      const target = id === "night" ? y === peak : x === end;
      funcs.push((t) => e.setAttribute("opacity", 0.18 + 0.82 * smooth((t - p * 0.97) / 0.35)));
      if (target) {
        const c = e.getAttribute("fill");
        for (let k = 0; k < 2; k++) {
          let ring = el("circle", { cx: x, cy: y, stroke: c, "stroke-width": 1.65, fill: "none" });
          funcs.push((t) => {
            let u = clamp((t - 1.57 - k * 0.31) / 0.95);
            att(ring, { r: 6 + 18 * ease(u), opacity: 0.97 * Math.sin(Math.PI * u) * (1 - u) });
          });
        }
      }
    });
    if (id === "compare") {
      pulse(text(108), 2.07, 0.5, 0.066);
      shine(0, 457, 450, 59, 1.67, 1.15, "#b7a6ff");
    } else {
      pulse(text(156), 2.05, 0.52, 0.046);
      pulse(iconRow[0], 2.36, 0.47, 0.08, "#cae4ff");
    }
  }
  if (["history", "review", "fees", "volume", "hours"].includes(id)) {
    const bottom = { history: 490, review: 387, fees: +s.dataset.zero, volume: 458, hours: 457 }[id];
    const rects = sel("rect").filter(
      (e) => e.getBBox().width <= 25 && e.getBBox().y > 230 && e.getBBox().y <= bottom && e.getBBox().height > 0,
    );

    rects.forEach((e) => {
      let [x, y] = xy(e),
        idx = Math.floor(x / 37.5);

      funcs.push((t) => {
        let u = ease((t - 0.071 * idx) / 0.57),
          k = 0.04 + 0.96 * u;
        att(e, {
          transform: k === 1 ? "" : "translate(0 " + bottom + ") scale(1 " + k + ") translate(0 " + -bottom + ")",
          opacity: 0.28 + 0.72 * u,
        });
        const a = bell(t, 1.76 + idx * 0.085, 0.21);
        e.style.filter = a
          ? "brightness(" + (1 + 0.52 * a) + ") drop-shadow(0px 0px " + 4 * a + "px #b7a6ff59)"
          : "none";
      });
    });
    if (id === "history") {
      iconRow.forEach((e, j) =>
        pulse(e, j < 4 ? 0.28 + j * 0.27 : 1.78 + ((j - 4) * 0.9) / (iconRow.length - 4), 0.26, 0.13),
      );
      sel('rect[width="218"][height="62"]').forEach((e, i) => {
        let b = e.getBBox();
        shine(b.x, b.y, b.width, b.height, 0.03 + i * 0.265, 0.55, "#cfc4ff");
      });
    }
    if (id === "review") {
      sel("text")
        .filter((e) => +e.getAttribute("y") > 275 && +e.getAttribute("y") < 385)
        .forEach((e) =>
          funcs.push((t) => att(e, { opacity: smooth((t - (xy(e)[0] / 450) * 0.8 - 0.26) / 0.28) })),
        );
      pulse(text(144), 1.04, 0.35, 0.045, "#ff7a90");
      pulse(text(209), 2.12, 0.43, 0.05, "#ff7a90");
      shine(0, 169, 450, 60, 1.62, 1.13, "#ff7a90");
    }
    if (id === "fees") {
      pulse(text(131), 1.03, 0.4, 0.032);
      sel('text[text-anchor="end"]')
        .filter((e) => xy(e)[1] > 400)
        .forEach((e, i) => pulse(e, 1.83 + i * 0.14, 0.26, 0.052));
    }
  }
  if (["last", "rank", "length"].includes(id)) {
    const rs = sel(':scope > rect[height="10"]').filter((e, i) => i % 2 === 1);
    rs.forEach((e, i) => {
      let b = e.getBBox();
      funcs.push((t) => att(e, { width: b.width * (0.035 + 0.965 * ease((t - i * 0.12) / 0.82)) }));
      shine(b.x, b.y, b.width, 10, 1.6 + i * 0.14, 0.78, "#ffffff");
    });
    pulse(text(207), 0.88, 0.48, 0.04, "#cae4ff");
    iconRow.forEach((e, j) =>
      pulse(e, j === 0 ? 2.16 : 1.78 + (j - 1) * 0.24, j === 0 ? 0.6 : 0.22, 0.09, "#cae4ff"),
    );
  }
  if (id === "style") {
    const circles = sel("circle[stroke-dasharray]"),
      len = 2 * Math.PI * 93;
    circles.forEach((e, i) => {
      const l = parseFloat(e.getAttribute("stroke-dasharray")),
        off = -parseFloat(e.getAttribute("stroke-dashoffset")),
        base = e.getAttribute("stroke-dasharray");
      let bg = e.cloneNode(true);
      e.before(bg);
      funcs.push((t) => {
        let u = clamp((len * smooth(t / 1.35) - off) / (l || 1));
        att(bg, { opacity: 0.16 * (1 - u) });
        att(e, {
          "stroke-dasharray": u === 1 ? base : l * u + " " + (len - l * u),
          "stroke-width": 24 + 4 * bell(t, 1.87 + i * 0.115, 0.22),
        });
      });
    });
    pulse(text(297), 1.91, 0.38, 0.075);
    sel('circle[r="5"]').forEach((e, i) => pulse(e, 1.87 + i * 0.115, 0.22, 0.39));
  }
  window.paint = (frame) => {
    for (const f of funcs) f(frame / 30);
  };
};
