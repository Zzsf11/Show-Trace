function guide(container, i, x, kind) {
  const a = arms[i],
    v = x.num ? x : a,
    n = v.explain,
    prev = x.num ? a.trials[x.num - 2] : a.trials.at(-1);
  const box = e("div", "guide"),
    badge = e("div", "reviewTag");
  const counts = n.edits.reduce(
    (s, [op, b, c, d, f]) => [s[0] + f - d, s[1] + c - b],
    [0, 0],
  );
  const status = !prev
    ? "首版"
    : n.same
      ? "代码未变"
      : n.logic
        ? "逻辑未变"
        : n.exact.length
          ? "沿用第 " + n.exact[0] + " 版"
          : x.num
            ? "本次修改"
            : "交稿改动";
  badge.append(e("b", "", status));
  if (counts[0] || counts[1])
    badge.append(
      e("span", "added", "+" + counts[0]),
      e("span", "deleted", "−" + counts[1]),
    );
  box.append(badge, e("p", "what", n.change));
  const flow = e("div", "diagram");
  n.flow.forEach((label, j) => {
    if (j) flow.append(e("span", "arrow", "→"));
    flow.append(e("div", "node", label));
  });
  box.append(flow);
  const score = e("div", "outcome");
  const value = (t) =>
    t.duration + "s · " + (t.best == null ? "缺读数" : t.best + " 分");
  if (x.num) {
    if (prev) score.append(e("span", "", value(prev)), e("span", "arrow", "→"));
    score.append(e("strong", "", value(x)));
  } else
    score.append(
      e("span", "", "长测 " + a.formal.map((f) => f.seed).join(" / ")),
      e("strong", "", a.formal.map((f) => f.raw).join(" / ") + " 分"),
    );
  if (kind !== "compact") {
    box.append(score);
    const marks = e("div", "history");
    const peak = Math.max(1, ...a.trials.map((t) => t.best || 0));
    a.trials.forEach((t, k) => {
      const bar = button(
        "",
        () => openVersion(i, k, true),
        "historyItem" + (x.num === t.num ? " selected" : ""),
      );
      const h = e("span", "barHeight");
      h.style.height =
        (t.best === null ? 0 : Math.max(2, Math.round((27 * t.best) / peak))) +
        "px";
      bar.append(
        e("span", "barScore", t.best ?? "–"),
        h,
        e("span", "barNum", "#" + t.num),
      );
      bar.title = "试玩 " + t.num + " · " + value(t) + " · " + t.explain.change;
      bar.setAttribute("aria-label", bar.title);
      marks.append(bar);
    });
    const h = e("div", "historyTitle", "历次试玩峰值");
    box.append(h, marks);
  }
  container.append(box);
}
function plainCode(text, start = 1, styled = false, changes = null) {
  const pre = e("pre", "code");
  text.forEach((l, j) => {
    const cls = styled
      ? l.startsWith("+")
        ? "plus"
        : l.startsWith("-")
          ? "minus"
          : l.startsWith("@@")
            ? "hunk"
            : ""
      : changes?.has(j + start)
        ? "plus"
        : l.trim().startsWith("#")
          ? "comment"
          : "";
    const line = e("span", cls);
    if (!styled) line.append(e("i", "", start + j));
    line.append(l || " ");
    pre.append(line);
  });
  return pre;
}
function annotated(parent, i, x, diff = false) {
  const a = arms[i],
    v = x.num ? x : a,
    n = v.explain,
    lines = v.src.replace(/\n$/, "").split("\n");
  guide(parent, i, x, "full");
  const box = e("div", "chapters");
  parent.append(box);
  const changes = new Set();
  if (tab === 2)
    for (const [op, b, c, d, f] of n.edits)
      for (let k = d; k < f; k++) changes.add(k + 1);
  function chapter(start, end, title, note, pre, opened, changed) {
    const d = e("details", "chapter"),
      summary = e("summary");
    summary.append(
      e("b", "", title),
      e("span", "range", "L" + start + (end > start ? "–" + end : "")),
    );
    d.append(summary, pre);
    d.open = opened;
    const block = e("section", changed ? "part changed" : "part");
    const info = e("p", "reason", note);
    summary.append(info);
    block.append(d);
    box.append(block);
  }
  if (diff) {
    if (!v.diff) {
      box.append(e("p", "nochange", "两版代码一致。"));
      return;
    }
    const chunks = v.diff.split(/^@@ /m).slice(1);
    for (const chunk of chunks) {
      const arr = ("@@ " + chunk.trimEnd()).split("\n"),
        match = arr[0].match(/\+(\d+)(?:,(\d+))?/);
      const start = Number(match[1]),
        end = start + Number(match[2] ?? 1) - 1;
      let pos = start,
        affected = new Set();
      for (const line of arr.slice(1)) {
        if (line.startsWith("+") || line.startsWith("-"))
          affected.add(Math.min(lines.length, Math.max(pos, 1)));
        if (!line.startsWith("-")) pos++;
      }
      const bs = n.blocks.filter(([l], j) =>
        [...affected].some(
          (z) => z >= l && z < (n.blocks[j + 1]?.[0] ?? Infinity),
        ),
      );
      const titles =
        bs.length > 2
          ? "涉及 " + bs.length + " 个功能段"
          : bs.map((b) => b[1]).join(" · ") || "本次修改";
      chapter(
        start,
        end,
        titles,
        bs.length > 2
          ? bs.map((b) => b[1]).join("、")
          : bs.map((b) => b[2]).join(" "),
        plainCode(arr, 1, true),
        arr.length <= 12,
        true,
      );
    }
  } else {
    n.blocks.forEach(([first, name, desc], j) => {
      const last = (n.blocks[j + 1]?.[0] ?? lines.length + 1) - 1,
        part = lines.slice(first - 1, last);
      const hit =
        (!!query && (name + desc).toLowerCase().includes(query)) ||
        (!!query && part.some((l) => l.toLowerCase().includes(query)));
      if (query && !hit) return;
      const changed = [...changes].some((z) => z >= first && z <= last);
      chapter(
        first,
        last,
        name,
        desc,
        plainCode(part, first, false, changes),
        hit || lines.length <= 10,
        changed,
      );
    });
    if (!box.children.length) box.append(e("p", "dim", "未找到匹配的段落"));
  }
}
function openVersion(i, k, source) {
  who = i;
  sel[i] = k;
  frames[i] = null;
  tab = 2;
  sourceView = source;
  query = "";
  render();
  $("tabs").scrollIntoView();
}
function milestonesNote(parent, i, t) {
  const a = arms[i],
    key = t.num ? t.num - 1 : a.trials.length,
    wrap = e("div", "milestone");
  wrap.append(
    e("p", "", t.explain.change),
    button("看改动 ↗", () => openVersion(i, key, false), "link"),
    button("看功能 ↗", () => openVersion(i, key, true), "link"),
  );
  parent.append(wrap);
}
