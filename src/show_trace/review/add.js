"use strict";
const $ = (id) => document.getElementById(id),
  read = (id) => JSON.parse($(id).textContent),
  { runs, review } = read("trace-data"),
  arms = read("extra"),
  pictures = read("images");
const e = (tag, cls = "", text = "") => {
  let x = document.createElement(tag);
  x.className = cls;
  x.textContent = text;
  return x;
};
function button(title, fn, cls = "") {
  const b = e("button", cls, title);
  b.onclick = fn;
  return b;
}
const rich = review.rich,
  notes = review.notes,
  indices = runs.map((_, i) => i);
const tabs = [
    "试玩对照",
    "开发轨迹",
    "版本差异",
    "完整成稿",
    "异常记录",
    "原始事件",
  ],
  names = runs.map((x) => x.title);
let tab = rich ? 0 : 1,
  who = innerWidth <= 840 || runs.length === 1 ? 0 : -1,
  query = "",
  sel = arms.map((a) => a.hit - 1),
  frames = [null, null, null],
  filter = 0;
let sourceView = false,
  activity = false;
const group = () => (who < 0 ? indices : [who]),
  sample = (i) => [...arms[i].trials, ...arms[i].formal][sel[i]];
if (!rich) $("summaryBtn").remove();
const hits = rich ? arms.map((a) => a.trials[a.hit - 1].start + a.when) : [],
  scores = arms.map((a) => Math.min(...a.formal.map((t) => t.raw)));
if (rich) {
  const end = Math.max(...arms.map((a) => a.secs));
  $("lead").textContent = notes[0];
  const heading = e("div", "score head");
  for (const s of [
    "开发组",
    "首次有效",
    "长测低分",
    "试玩次数",
    "交稿用时",
    "试玩时间轴",
  ])
    heading.append(e("span", "", s));
  $("scores").append(heading);
  arms.forEach((a, i) => {
    const row = e("div", "score"),
      lane = e("div", "lane");
    row.append(
      e("strong", "", names[i]),
      e(
        "span",
        hits[i] === Math.min(...hits) ? "best" : "",
        hits[i].toFixed(1) + " s",
      ),
      e("span", scores[i] === Math.max(...scores) ? "best" : "", scores[i]),
      e("span", "", a.trials.length),
      e("span", "", Math.round(a.secs) + " s"),
      lane,
    );
    a.trials.forEach((t) => {
      const b = button("", () => jump(i, t.step), t.num === a.hit ? "hit" : "");
      b.title =
        names[i] +
        " · 试玩 " +
        t.num +
        " · " +
        t.start.toFixed(1) +
        "s · 峰值 " +
        (t.best ?? "缺读数");
      b.setAttribute("aria-label", b.title);
      b.style.left = (100 * t.start) / end + "%";
      b.style.width = (100 * (t.end - t.start)) / end + "%";
      lane.append(b);
    });
    $("scores").append(row);
  });
  $("summaryBtn").onclick = () => {
    $("scores").hidden = !$("scores").hidden;
    $("summaryBtn").setAttribute("aria-expanded", String(!$("scores").hidden));
  };
}
$("lead").textContent = notes[0];
let compare = who,
  reader = 0,
  errors = runs.length === 1 ? 0 : -1;
const mode = (n) => (n === 0 ? "compare" : n === 4 ? "errors" : "reader");
function go(n, focus) {
  if (tab === 0) compare = who;
  else if (tab === 4) errors = who;
  else reader = who;
  who =
    focus ??
    (mode(n) === mode(tab)
      ? who
      : n === 0
        ? compare
        : n === 4
          ? errors
          : reader);
  tab = n;
  activity = false;
  sourceView = false;
  query = "";
  filter = 0;
  render();
}
const foldedSteps = new Map(),
  detailState = new Map();
function syncBulk() {
  const root = $("main"),
    b = document.querySelector(".bulk");
  if (!b || tab !== 1 || filter === 4) return;
  b.textContent = root.querySelector(".step.folded,details:not([open])")
    ? "展开全部"
    : "收起全部";
}
const observationSize = new ResizeObserver((entries) => {
  for (const entry of entries)
    entry.target.parentElement?.style.setProperty(
      "--obs-height",
      entry.contentRect.height + "px",
    );
});
function wireThread(thread) {
  const parent = thread.firstElementChild,
    rows = [...thread.querySelectorAll(".step")];
  for (const row of rows) {
    const sub = row.querySelector(".observation");
    const isRoot = row === parent && rows.length > 1;
    const children = isRoot ? rows.slice(1) : [];
    const count = children.length;
    const branch = isRoot || !!sub;
    const head = row.querySelector(".stephead"),
      icon = row.querySelector(".avatar");
    const content = [...row.children].filter(
      (el) => el !== head && el !== icon && !el.classList.contains("foldRail"),
    );
    const key = filter + "-" + row.id;
    const title =
      head.querySelector("b").textContent +
      " " +
      head.querySelector("span").textContent;
    const toggle = () => setOpen(row.classList.contains("folded"));
    const toggler = button(icon.textContent, toggle, "avatar");
    icon.replaceWith(toggler);
    const hint = button(
      "",
      () => {
        toggle();
        if (!sub) toggler.focus({ preventScroll: true });
      },
      sub ? "resultToggle" : branch ? "showReplies" : "branchHint",
    );
    if (sub) sub.prepend(hint);
    else if (branch) row.append(hint);
    else head.append(hint);
    const rails = [];
    function highlight(active) {
      for (const el of rails) el.classList.toggle("lit", active);
    }
    for (const el of [hint, toggler]) {
      el.onpointerenter = () => highlight(true);
      el.onpointerleave = () => highlight(false);
    }
    row.querySelectorAll("details").forEach((detail, k) => {
      const id = row.id + "-" + k;
      if (!query && detailState.has(id)) detail.open = detailState.get(id);
      detail.ontoggle = () => {
        if (!detail.isConnected) return;
        if (!query) detailState.set(id, detail.open);
        syncBulk();
      };
    });
    function setOpen(open, initial = false) {
      if (!initial && !query) {
        foldedSteps.set(key, !open);
      }
      row.classList.toggle("folded", !open);
      if (isRoot) thread.classList.toggle("collapsed", !open);
      else if (sub) sub.lastElementChild.hidden = !open;
      else for (const el of content) el.hidden = !open;
      const action =
        (open ? "收起" : "展开") +
        (count ? count + " 个步骤" : sub ? "执行结果" : "本步内容");
      hint.hidden = !sub && open;
      if (sub) {
        hint.textContent = sub.dataset.label;
        if (!open && sub.dataset.preview)
          hint.append(e("span", "resultPreview", sub.dataset.preview));
      } else hint.textContent = count ? "展开 " + count + " 个步骤" : "+ 展开";
      highlight(false);
      for (const el of rails)
        el.setAttribute("aria-label", title + "，" + action);
      for (const el of [toggler, hint]) {
        el.title = action;
        el.setAttribute("aria-label", title + "，" + action);
        el.setAttribute("aria-expanded", String(open));
      }
      if (!initial) syncBulk();
    }
    row.setOpen = setOpen;
    setOpen(!!query || !(foldedSteps.get(key) ?? !!sub?.dataset.preview), true);
    if (!branch) continue;
    const collapse = () => {
      if (row.classList.contains("folded")) {
        hint.click();
        return;
      }
      setOpen(false);
      const bar = document.querySelector(".sticky");
      const top =
        getComputedStyle(bar).position === "sticky"
          ? bar.getBoundingClientRect().bottom
          : 0;
      const y = row.getBoundingClientRect().top;
      if (y < top) window.scrollBy(0, y - top - 8);
      toggler.focus({ preventScroll: true });
    };
    function rail(x, cls) {
      const el = button("", collapse, "foldRail " + cls);
      el.tabIndex = -1;
      rails.push(el);
      el.setAttribute("aria-label", toggler.getAttribute("aria-label"));
      el.onpointerenter = () => highlight(true);
      el.onpointerleave = () => highlight(false);
      x.append(el);
    }
    rail(row, "stem");
    if (sub) {
      observationSize.observe(sub);
    }
    for (const x of children) {
      const last = !x.nextElementSibling;
      rail(x, "innerRail" + (last ? " lastRail" : ""));
      rail(x, "elbow");
    }
  }
}
function jump(i, n) {
  go(1, i);
  const x = $("s" + i + "-" + n);
  if (x) {
    x.closest(".thread").firstElementChild.setOpen(true);
    x.setOpen(true);
    x.querySelectorAll("details").forEach((d) => (d.open = true));
    x.classList.add("located");
    x.scrollIntoView({ block: "center" });
  }
}
function switches(opts, current, fn) {
  const wrap = e("div", "switch");
  opts.forEach((s, j) =>
    wrap.append(button(s, () => fn(j), j === current ? "on" : "")),
  );
  return wrap;
}
function fold(summary, body) {
  const d = e("details", "disclosure");
  d.append(e("summary", "", summary), body);
  return d;
}
function note(open) {
  document.body.classList.toggle("closed", !open);
  $("noteBtn").setAttribute("aria-expanded", String(open));
}
note(innerWidth >= 1140);
resizeSidebar();
$("noteBtn").onclick = () => note(document.body.classList.contains("closed"));
$("closeNote").onclick = () => note(false);
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && !$("zoom").open && innerWidth < 1140) note(false);
});
function annotations() {
  let a = $("observations");
  a.replaceChildren();
  const order = who < 0 ? indices : [who, ...indices.filter((i) => i !== who)];
  for (const i of order) {
    const t = arms[i].trials[arms[i].hit - 1],
      block = e("section", who === i ? "current" : "");
    if (!rich) {
      const r = runs[i],
        f = r.findings[0];
      block.append(
        e("b", "", names[i]),
        e(
          "p",
          "",
          notes[i + 1] ||
            r.format +
              " · " +
              r.steps.length +
              " 步 · " +
              r.findings.length +
              " 条异常",
        ),
      );
      if (f)
        block.append(
          button(
            "定位首条异常 ↗",
            () => {
              if (innerWidth < 1140) note(false);
              jump(i, f.step_index);
            },
            "jump",
          ),
        );
      a.append(block);
      continue;
    }
    const b = button(
      names[i] + "　↗",
      () => {
        if (innerWidth < 1140) note(false);
        jump(i, t.step);
      },
      "jump",
    );
    b.title = "定位首次有效试玩命令";
    block.append(b, e("p", "", notes[i + 1]));
    a.append(block);
  }
}
function render() {
  document.body.dataset.page = tab;
  annotations();
  $("tabs").replaceChildren(
    ...tabs
      .map((s, n) =>
        button(
          s +
            (n === 4
              ? " " + runs.reduce((v, r) => v + r.findings.length, 0)
              : ""),
          () => {
            go(n);
            window.scrollTo(0, 0);
          },
          tab === n ? "on" : "",
        ),
      )
      .filter((_, n) => rich || [1, 4, 5].includes(n)),
  );
  const c = $("controls");
  const pick = e("div", "groupPick");
  pick.setAttribute("role", "group");
  pick.setAttribute("aria-label", "开发组");
  const choices = [
    tab === 4 ? "全部组" : runs.length === 3 ? "三组对照" : "两组对照",
    ...names,
  ];
  choices.forEach((name, k) => {
    if (!k && (runs.length === 1 || (tab === 1 && filter === 4))) return;
    const b = button(name, () => {
      who = k - 1;
      render();
      $("controls")
        .querySelector(".groupPick [aria-pressed=true]")
        .focus({ preventScroll: true });
    });
    b.setAttribute("aria-pressed", String(k === who + 1));
    pick.append(b);
  });
  c.replaceChildren(pick);
  if (tab === 0 || tab === 2) {
    c.append(
      switches(
        tab === 0
          ? [
              "首次达标",
              "末次试玩",
              ...arms[0].formal.map((f) => "长测 " + f.seed),
            ]
          : ["首次达标", "末次试玩", "交稿改动"],
        [0, 1, 2, 3].find((k) =>
          arms.every(
            (a, i) =>
              sel[i] ===
              [
                a.hit - 1,
                a.trials.length - 1,
                a.trials.length,
                a.trials.length + 1,
              ][k],
          ),
        ),
        (j) => {
          sel = arms.map(
            (a) =>
              [
                a.hit - 1,
                a.trials.length - 1,
                a.trials.length,
                a.trials.length + 1,
              ][j],
          );
          frames.fill(null);
          render();
        },
      ),
    );
  } else if (tab === 1)
    c.append(
      switches(
        rich
          ? ["全部", "模型说明", "命令", "试玩", "文件目录"]
          : ["全部", "模型说明", "命令"],
        filter,
        (j) => {
          filter = j;
          if (j === 4 && who < 0) who = 0;
          render();
        },
      ),
    );
  if (tab === 2)
    c.append(
      switches(["改动", "本版全文"], Number(sourceView), (j) => {
        sourceView = !!j;
        render();
      }),
    );
  if ([1, 3, 5].includes(tab) && filter !== 4) {
    const q = e("input", "end");
    q.type = "search";
    q.placeholder = tab === 3 ? "搜索功能或代码" : "搜索标签、命令和输出";
    q.value = query;
    q.oninput = () => {
      query = q.value.toLowerCase();
      paint();
    };
    c.append(q);
  }
  {
    const more = button(
      "展开全部",
      () => {
        const list = [...$("main").querySelectorAll("details")];
        const steps = [...$("main").querySelectorAll(".thread .step")];
        const open =
          list.some((d) => !d.open) ||
          steps.some((x) => x.classList.contains("folded"));
        steps.forEach((x) => x.setOpen(open, true));
        if (!query)
          for (const x of steps) {
            const k = filter + "-" + x.id;
            foldedSteps.set(k, !open);
          }
        list.forEach((d) => (d.open = open));
        more.textContent = open ? "收起全部" : "展开全部";
      },
      "bt bulk",
    );
    c.append(more);
  }
  paint();
}
function paint() {
  measureBlocks.disconnect();
  observationSize.disconnect();
  const root = $("main");
  root.replaceChildren();
  const bulk = document.querySelector(".bulk");
  if (bulk) {
    bulk.textContent = "展开全部";
    bulk.hidden = true;
    queueMicrotask(() => {
      bulk.hidden =
        (tab === 1 && filter === 4) ||
        !root.querySelector("details,.thread .avatar");
      syncBulk();
    });
  }
  if (tab === 1 && filter === 4) {
    bulk.hidden = true;
    fileBrowser(root, who);
    return;
  }
  const wrap = e("div", who < 0 ? "grid" : "single");
  wrap.style.setProperty("--count", group().length);
  root.append(wrap);
  if (tab === 4) {
    wrap.className = "single incidents";
    if (!group().some((i) => runs[i].findings.length)) {
      wrap.append(e("p", "dim", "未标记异常"));
      return;
    }
  }
  for (const i of group()) {
    let a = arms[i],
      r = runs[i],
      col = e("section", "column"),
      head = e("div", "coltitle");
    head.append(
      e("b", "", names[i]),
      e(
        "span",
        "number",
        tab === 0
          ? "长测 " + a.formal.map((f) => f.raw).join(" / ")
          : tab === 3
            ? a.src.trimEnd().split("\n").length + " lines"
            : r.steps.length + " steps",
      ),
    );
    if (tab === 4) {
      if (!r.findings.length) continue;
      head.lastChild.textContent = r.findings.length + " 条异常";
    }
    if (tab === 0) {
      head.lastChild.textContent =
        "首次有效 " + hits[i].toFixed(1) + "s　长测低分 " + scores[i];
      head.lastChild.title =
        "两局长测得分 " + a.formal.map((f) => f.raw).join(" / ");
    }
    col.append(head);
    wrap.append(col);
    if (tab === 0 || tab === 2) {
      const x = sample(i),
        strip = e("div", "strip");
      strip.append(e("span", "label", "试玩"));
      a.trials.forEach((t, k) =>
        strip.append(
          button(
            t.num,
            () => {
              sel[i] = k;
              frames[i] = null;
              render();
            },
            k === sel[i] ? "on" : a.hit === t.num ? "hit" : "",
          ),
        ),
      );
      if (tab === 2)
        strip.append(
          button(
            "交稿",
            () => {
              sel[i] = a.trials.length;
              render();
            },
            x.seed ? "on" : "",
          ),
        );
      col.append(strip);
      if (tab === 0) screen(col, i, x);
      else {
        col.append(
          e(
            "div",
            "filename",
            x.seed
              ? "末次试玩 → 最终交稿"
              : (x.num === 1 ? "空文件" : "试玩 " + (x.num - 1)) +
                  " → 试玩 " +
                  x.num,
          ),
        );
        annotated(col, i, x, !sourceView);
      }
    } else if (tab === 3) {
      const matches = a.trials.filter((t) => t.match).map((x) => x.num);
      col.append(
        e(
          "div",
          "filename",
          "solution.py　·　" +
            (matches.length
              ? "逻辑匹配试玩 " + matches.join("、")
              : "成稿逻辑未在试玩中运行"),
        ),
      );
      annotated(col, i, a);
    } else if (tab === 1) {
      col.classList.add("traceThread");
      let thread;
      r.steps.forEach((s, j) => {
        const item = s.item || {},
          t = a.trials.find((x) => x.step === j + 1);
        if (
          (filter === 1 && item.type !== "agent_message") ||
          (filter === 2 && item.type !== "command_execution") ||
          (filter === 3 && !t)
        )
          return;
        if (
          query &&
          !s.actionLabel?.toLowerCase().includes(query) &&
          !JSON.stringify(item.type ? item : s)
            .toLowerCase()
            .includes(query)
        )
          return;
        const step = record(i, j, t),
          model = item.type === "agent_message";
        if (
          !thread ||
          model ||
          filter !== 0 ||
          query ||
          !thread.querySelector("[data-kind=model]")
        ) {
          thread = e("div", "thread");
          col.append(thread);
        } else step.classList.add("reply");
        const icon = e(
          "span",
          "avatar",
          model
            ? "M"
            : t
              ? "▶"
              : item.type === "command_execution"
                ? "›_"
                : item.type === "file_change"
                  ? "±"
                  : "•",
        );
        icon.setAttribute("aria-hidden", "true");
        step.dataset.kind = model
          ? "model"
          : t
            ? "trial"
            : item.exit_code
              ? "failed"
              : "tool";
        step.prepend(icon);
        thread.append(step);
      });
      col.querySelectorAll(".thread").forEach(wireThread);
      if (!col.querySelector(".step"))
        col.append(e("p", "dim", "未找到匹配步骤"));
    } else if (tab === 4) {
      for (const f of r.findings) {
        col.append(record(i, f.step_index - 1));
      }
    } else {
      if (a.prompt) col.append(fold("开发任务提示", e("pre", "log", a.prompt)));
      (Array.isArray(r.raw) ? r.raw : [r.raw]).forEach((x, j) => {
        if (query && !JSON.stringify(x).toLowerCase().includes(query)) return;
        col.append(
          fold(
            "#" +
              (j + 1) +
              "　" +
              (x?.type || "事件") +
              "　" +
              (x?.item?.type || ""),
            e("pre", "log", JSON.stringify(x, null, 2)),
          ),
        );
      });
    }
  }
  if (tab === 0) {
    const title = e("div", "section row");
    title.append(
      e("span", "", "本版记录"),
      switches(["开发过程", "完整源码", "逐步动作"], activity || 0, (j) => {
        activity = j;
        paint();
        document.querySelector(".section").scrollIntoView({ block: "start" });
      }),
    );
    root.append(title);
    const grid = wrap.cloneNode(false);
    root.append(grid);
    for (const i of group()) {
      const x = sample(i),
        col = e("section", "column"),
        a = arms[i],
        start = x.seed ? a.trials.at(-1).step : a.trials[x.num - 2]?.step || 0,
        stop = x.seed ? runs[i].steps.length : x.step;
      col.append(
        e(
          "div",
          "coltitle",
          names[i] + "　·　" + (x.seed ? "交稿" : "试玩 " + x.num),
        ),
      );
      if (activity === 1) annotated(col, i, x);
      else if (activity === 2) {
        col.append(
          e(
            "div",
            "filename",
            "步号 · 时间 · 观测帧 → 生效帧 · 动作 · 采样读数",
          ),
        );
        col.append(
          e(
            "pre",
            "log",
            x.rows
              .map(
                (v, q) =>
                  "#" +
                  (q + 1) +
                  "  " +
                  v[0] +
                  "s  " +
                  v[1] +
                  " → " +
                  (v[2] ?? "—") +
                  "  " +
                  v[3] +
                  " " +
                  JSON.stringify(v[4]) +
                  "  " +
                  (v[5] ? "" : "拒绝 ") +
                  (v[6] ?? "—") +
                  " " +
                  (v[7] || ""),
              )
              .join("\n"),
          ),
        );
      } else for (let n = start; n < stop; n++) col.append(record(i, n));
      grid.append(col);
    }
  }
  installResize(root);
}
function zoom(img) {
  $("zoom").querySelector("img").src = img.src;
  $("zoom").showModal();
}
$("zoom").onclick = () => $("zoom").close();
function screen(col, i, x) {
  const keys = Object.keys(x.photos),
    a = arms[i],
    meta = e("div", "row metric"),
    photo = e("img", "screen"),
    slide = e("input"),
    control = e("div", "control"),
    action = e("div", "action"),
    caption = e("span", "number");
  meta.append(
    e(
      "span",
      "",
      x.seed
        ? "长测 " + x.seed + " · " + x.duration + "s"
        : "#" +
            x.num +
            "　" +
            x.start.toFixed(1) +
            "s 开始 · " +
            x.duration +
            "s",
    ),
    e("b", "", x.seed ? "得分 " + x.raw : "峰值 " + (x.best ?? "缺读数")),
  );
  slide.type = "range";
  slide.min = 0;
  slide.max = keys.length - 1;
  slide.setAttribute("aria-label", names[i] + " 留存画面");
  const target = x.seed
    ? (x.focus ?? 0)
    : x.num === a.hit
      ? a.when
      : x.duration / 2;
  let dist = keys.map((k) => Math.abs(x.rows[k - 1][0] - target));
  slide.value = frames[i] ?? dist.indexOf(Math.min(...dist));
  function draw() {
    frames[i] = +slide.value;
    const k = keys[frames[i]],
      r = x.rows[k - 1];
    photo.src = "data:image/jpeg;base64," + pictures[x.photos[k]];
    photo.alt = names[i] + " 第 " + k + " 步";
    caption.textContent = r[0].toFixed(1) + "s";
    const details = r[4],
      first = details.steps?.[0] || details;
    const labels = {
      ArrowUp: "上",
      ArrowDown: "下",
      ArrowLeft: "左",
      ArrowRight: "右",
      Space: "空格",
      Enter: "回车",
    };
    const keysHeld = (first.keys || [first.key])
      .filter(Boolean)
      .map((s) => labels[s] || s);
    let desc = [
      ...keysHeld,
      ...(first.buttons || []).map((v) => (v === "left" ? "左键" : v)),
    ];
    if (first.x != null)
      desc.push(
        first.y == null ? "x=" + first.x : "(" + first.x + ", " + first.y + ")",
      );
    if (first.duration_frames != null) desc.push(first.duration_frames + " 帧");
    if (first.duration_ms) desc.push(first.duration_ms + " ms");
    if (
      r[3] === "sequence" &&
      !first.keys?.length &&
      !first.buttons?.length &&
      first.duration_frames === 0
    )
      desc = ["松开输入"];
    let line = e("div");
    line.append(
      e("b", "", r[3]),
      "　" + (r[3] === "skip" ? "保持输入" : desc.join(" ")),
    );
    action.replaceChildren(
      line,
      e(
        "div",
        "",
        "#" +
          k +
          "　观测帧 " +
          r[1] +
          " → 生效帧 " +
          (r[2] ?? "—") +
          "　" +
          r[8] +
          " ms" +
          (r[5] ? "" : " · 拒绝"),
      ),
    );
    action.title = JSON.stringify(details);
  }
  photo.onclick = () => zoom(photo);
  slide.oninput = draw;
  control.append(
    button("‹", () => {
      slide.stepDown();
      draw();
    }),
    slide,
    button("›", () => {
      slide.stepUp();
      draw();
    }),
    caption,
  );
  const links = e("div", "row");
  links.append(
    button(
      "功能与源码",
      () => {
        activity = 1;
        paint();
        document.querySelector(".section").scrollIntoView();
      },
      "link",
    ),
    button(
      "看改动",
      () => openVersion(i, x.num ? x.num - 1 : a.trials.length, false),
      "link",
    ),
    button(
      x.seed ? "交稿记录 ↗" : "定位命令 ↗",
      () => jump(i, x.step || a.trials.at(-1).step),
      "link",
    ),
  );
  col.append(meta, photo, control, action, links);
  guide(col, i, x, "compact");
  draw();
}
function record(i, j, t) {
  const s = runs[i].steps[j],
    it = s.item || {},
    r = e("article", "step"),
    head = e("div", "stephead");
  r.id = "s" + i + "-" + (j + 1);
  t = t || arms[i].trials.find((q) => q.step === j + 1);
  const label = t
    ? "试玩 " + t.num
    : {
        command_execution: "终端",
        agent_message: "模型说明",
        file_change: "文件修改",
      }[it.type] ||
      s.label ||
      it.type ||
      "连接记录";
  head.append(
    e("span", "", "#" + String(j + 1).padStart(2, "0")),
    e("b", "", label),
  );
  if (s.actionLabel) head.append(e("span", "actionLabel", s.actionLabel));
  if (tab === 1) {
    head.prepend(head.querySelector("b"));
    if (it.type === "agent_message")
      head.querySelector("b").textContent =
        it.phase === "final_answer" ? "交稿说明" : "模型说明";
    if (typeof it.command === "string" && it.command) {
      head.querySelector("b").textContent = t
        ? "动作 · 试玩 " + t.num
        : "动作 · " + (it.tool || "终端");
      r.dataset.call = it.id;
    }
  }
  if (t)
    head.append(
      e("span", "", t.start.toFixed(1) + "s · 峰值 " + (t.best ?? "—")),
    );
  if (it.status && it.tool) head.append(e("span", "", it.status));
  if (it.exit_code)
    head.append(e("span", it.exit_code ? "error" : "", "exit " + it.exit_code));
  if (tab === 4) {
    const context = button("查看上下文", () => jump(i, j + 1), "context-jump");
    context.setAttribute(
      "aria-label",
      names[i] + " 第 " + (j + 1) + " 步，查看上下文",
    );
    head.append(context);
  }
  r.append(head);
  if (t) milestonesNote(r, i, t);
  else if (
    rich &&
    typeof it.command === "string" &&
    it.command.includes("solution.py") &&
    /cat\s*>|write_text|sed -i|open\(.*['"]w['"]/.test(it.command)
  ) {
    const target = arms[i].trials.find((x) => x.step > j + 1);
    const ref = target ? target.num - 1 : arms[i].trials.length;
    r.append(
      button(
        target
          ? "查看第 " + target.num + " 次试玩的脚本解读 ↗"
          : "查看交稿脚本解读 ↗",
        () => openVersion(i, ref, true),
        "link",
      ),
    );
  }
  if (typeof it.command === "string" && it.command) {
    if (it.context) r.append(e("p", "", it.context));
    const cmd = it.command.replace(/^\/bin\/zsh -c (['"])([\s\S]*)\1$/, "$2");
    const body = e("div", "terminal");
    body.append(e("pre", "cmd", "$ " + cmd));
    const out = it.aggregated_output || "";
    if (/^\s*\/9j\//.test(out) && /^[a-zA-Z0-9+\/=\s]+$/.test(out)) {
      const img = e("img");
      img.alt = "命令输出的 JPEG";
      img.loading = "lazy";
      img.src = "data:image/jpeg;base64," + out.trim();
      img.onclick = () => zoom(img);
      img.onerror = () => img.replaceWith(e("pre", "out", out));
      body.append(img);
    } else if (out.trim()) body.append(e("pre", "out", out));
    if (tab === 1) {
      const output = e("div", "observation");
      const raw = body.children[1];
      const first = cmd.split("\n")[0];
      r.append(
        cmd.includes("\n") || cmd.length > 120
          ? fold("$ " + first.slice(0, 110) + " …", body.firstChild)
          : body.firstChild,
      );
      output.dataset.label = it.exit_code
        ? "执行失败"
        : raw?.tagName === "IMG"
          ? "观测画面"
          : "执行结果";
      if (
        raw?.tagName === "PRE" &&
        (out.length > 210 || out.trim().split("\n").length > 3)
      ) {
        const lines = out.trim().split("\n");
        const preview = it.exit_code
          ? lines.at(-1)
          : lines.find((l) => l.trim().length > 2) || lines[0];
        output.dataset.preview = preview.slice(0, 88) + " …";
      }
      output.append(raw || e("span", "dim", "无输出"));
      if (s.reviewFrames) r.append(reviewOverlay(s.reviewFrames));
      r.append(output);
      return r;
    }
    const long =
      cmd.length > 125 ||
      cmd.includes("\n") ||
      out.length > 210 ||
      out.trim().split("\n").length > 3;
    if (long) {
      const line = cmd.split("\n")[0];
      const d = fold(
        "$ " +
          line.slice(0, 100) +
          (line.length > 100 || cmd.includes("\n") ? " …" : ""),
        body,
      );
      if (tab === 4) {
        r.append(
          e(
            "pre",
            "cmd",
            "$ " +
              line.slice(0, 100) +
              (line.length > 100 || cmd.includes("\n") ? " …" : ""),
          ),
        );
        const last = out.trim().split("\n").at(-1);
        if (last && !body.querySelector("img"))
          r.append(
            e("pre", "out", last.length > 200 ? "…" + last.slice(-200) : last),
          );
        d.querySelector("summary").textContent = "完整命令与输出";
      } else if (it.exit_code) d.open = true;
      r.append(d);
    } else r.append(body);
  } else {
    const msg =
      it.text || s.message || s.note || JSON.stringify(s.raw ?? s, null, 2);
    if (msg.length > 450)
      r.append(fold(msg.slice(0, 140) + "…", e("p", "", msg)));
    else r.append(e("p", "", msg));
  }
  return r;
}
// Keep each report's reading position private to this browser tab.
const readingKey = "show-trace:v1:" + location.pathname;
const signature = JSON.stringify(runs.map(r => [r.title, r.steps.length]));
const panes = () => [...document.querySelectorAll("pre,.tree,.filePane,#notes,.switch,nav")];
const steps = () => [...document.querySelectorAll(".thread .step")];
const layoutNode = document.querySelector(".layout");
function saveReading() {
  try {
    const offsets = [];
    panes().forEach((el,i) => {
      if (el.scrollTop || el.scrollLeft) offsets.push([i,el.scrollTop,el.scrollLeft]);
    });
    const rows = steps();
    const anchor = rows.find(el => el.getBoundingClientRect().bottom > innerHeight * .4);
    sessionStorage.setItem(readingKey, JSON.stringify({
      signature, tab, who, query, sel, frames, filter, sourceView, activity,
      compare, reader, errors, feedChoice, offsets, x:scrollX, y:scrollY,
      anchor: anchor && [anchor.id,anchor.getBoundingClientRect().top],
      folded:[...foldedSteps], details:[...detailState], heights:[...blockHeights],
      current:rows.map(el => el.classList.contains("folded")),
      opened:[...document.querySelectorAll("details")].map(el => el.open),
      notes:!document.body.classList.contains("closed"), scores:!$("scores")?.hidden,
      tracks:$("main").style.getPropertyValue("--tracks"),
      width:layoutNode.style.getPropertyValue("--notesWidth"),
      file:document.querySelector(".selectedFile")?.title
    }));
  } catch { /* Storage may be disabled for local files. */ }
}
function resumeReading() {
  let s;
  try { s = JSON.parse(sessionStorage.getItem(readingKey)); } catch {}
  if (!s || s.signature !== signature) return render();
  history.scrollRestoration = "manual";
  ({tab,who,query,sel,frames,filter,sourceView,activity,compare,reader,errors} = s);
  Object.assign(feedChoice,s.feedChoice);
  for (const [k,v] of s.folded) foldedSteps.set(k,v);
  for (const [k,v] of s.details) detailState.set(k,v);
  for (const [k,v] of s.heights) blockHeights.set(k,v);
  note(s.notes);
  if (s.scores && $("scores")?.hidden) $("summaryBtn")?.click();
  layoutNode.style.setProperty("--notesWidth",s.width);
  $("main").style.setProperty("--tracks",s.tracks);
  render();
  if (s.file) [...document.querySelectorAll(".fileEntry")].find(b => b.title === s.file)?.click();
  steps().forEach((el,i) => {
    if (el.classList.contains("folded") !== s.current[i]) el.setOpen(!s.current[i],true);
  });
  document.querySelectorAll("details").forEach((el,i) => el.open = s.opened[i]);
  const nodes = panes();
  function position() {
    for (const [i,y,x] of s.offsets) nodes[i]?.scrollTo(x,y);
    const row = s.anchor && $(s.anchor[0]);
    window.scrollTo(s.x,row?.offsetHeight ? scrollY + row.getBoundingClientRect().top - s.anchor[1] : s.y);
  }
  // ResizeObserver reveals the handles after the first layout pass.
  position();
  requestAnimationFrame(() => requestAnimationFrame(position));
}
resumeReading();
window.addEventListener("pagehide",saveReading);
