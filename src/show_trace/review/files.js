const feedChoice = [-1, -1, -1];
function fileBrowser(root, i) {
  const a = arms[i],
    layout = e("div", "browserFiles"),
    tree = e("div", "tree"),
    pane = e("div", "filePane");
  const left = e("div", "fileLeft");
  left.append(tree);
  layout.append(left, pane);
  root.append(layout);
  const descriptions = {
    "author.jsonl": "开发轨迹",
    "context.json": "开发环境",
    "handoff.json": "交稿校验",
    "result.json": "开发结果",
    "trials.json": "试玩汇总",
    "steps.jsonl.gz": "逐步动作",
    "episode.json": "本局结果",
    "final.jpg": "结束画面",
    "agent.log": "运行日志",
    "run.json": "运行配置",
    "gap-game.json": "评测配置",
    "stderr.log": "错误输出",
    "trial-errors.log": "试玩错误",
    "run.log": "运行记录",
  };
  function show(path, btn, input) {
    left.querySelector(".selectedFile")?.classList.remove("selectedFile");
    pane.scrollTop = 0;
    btn.classList.add("selectedFile");
    const f = a.files[path],
      title = e("div", "fileTitle"),
      body = e("div", "fileBody");
    const name = path.split("/").at(-1),
      num = Number(path.match(/^trial-(\d+)\//)?.[1]),
      t = a.trials[num - 1];
    title.append(
      e("b", "", path),
      e(
        "span",
        "number",
        input
          ? "预置输入"
          : f.size < 1024
            ? f.size + " B"
            : (f.size / 1024).toFixed(1) + " KB",
      ),
    );
    pane.replaceChildren(title, body);
    const links = e("div", "fileLinks");
    const link = (label, fn) => links.append(button(label, fn, "bt"));
    if (input) {
      body.append(
        e("p", "", "开发前已提供，清单记录了文件名和 SHA-256 校验值。"),
        e("pre", "log", a.inputs[path]),
      );
      return;
    }
    if (t) {
      link("看试玩", () => {
        sel[i] = num - 1;
        frames[i] = null;
        go(0, i);
        $("main").scrollIntoView();
      });
      link("定位命令 ↗", () => jump(i, t.step));
    }
    if (
      path === "final/solution.py" ||
      (t && path === "trial-" + num + "/source/solution.py")
    ) {
      link("看改动", () =>
        openVersion(i, t ? num - 1 : a.trials.length, false),
      );
      link("开发轨迹 ↗", () => go(1, i));
      body.append(links);
      feedChoice[i] = t ? num - 1 : a.trials.length;
      annotated(body, i, t || a);
      return;
    }
    if (name === "author.jsonl") {
      link("开发轨迹 ↗", () => go(1, i));
      link("原始事件 ↗", () => go(5, i));
    }
    if (links.childElementCount) body.append(links);
    if (f.img) {
      const img = e("img", "fileImage");
      img.src = "data:image/jpeg;base64," + pictures[f.img];
      img.alt = path;
      img.onclick = () => zoom(img);
      body.append(img);
    } else if (f.text) {
      if (f.partial) body.append(e("p", "dim", "预览前 8 KB"));
      body.append(e("pre", "log", f.text));
    } else if (name === "context.json")
      body.append(
        e("p", "", "预置输入清单"),
        e("pre", "log", JSON.stringify(a.inputs, null, 2)),
      );
    else if (name !== "author.jsonl")
      body.append(e("p", "dim", f.size ? "仅展示文件信息" : "空文件"));
  }
  function populate(parent, paths, input = false, prefix = "") {
    const keys = [
      ...new Set(paths.map((p) => p.slice(prefix.length).split("/")[0])),
    ];
    const rank = (k) =>
      k === "final" || k === "source"
        ? 0
        : k.startsWith("trial-") && /^trial-\d+$/.test(k)
          ? 1
          : paths.some((p) => p.startsWith(prefix + k + "/"))
            ? 2
            : 3;
    keys.sort(
      (a, b) =>
        rank(a) - rank(b) || a.localeCompare(b, "en", { numeric: true }),
    );
    for (const key of keys) {
      const path = prefix + key,
        children = paths.filter((p) => p.startsWith(path + "/"));
      if (children.length) {
        const d = e("details"),
          s = e("summary", "", key + "/");
        const trial = path.match(/^trial-(\d+)$/);
        if (trial)
          s.append(
            e("small", "", (a.trials[+trial[1] - 1]?.best ?? "—") + " 分"),
          );
        if (path === "final") s.append(e("small", "", "交稿"));
        if (key === "frames") s.append(e("small", "", children.length + " 帧"));
        d.open = path === "final" || key === "source";
        const branch = e("div", "branch");
        d.append(s, branch);
        parent.append(d);
        populate(branch, children, input, path + "/");
      } else {
        const b = button(
          key,
          (event) => {
            show(path, b, input);
            if (innerWidth < 760 && event.isTrusted) pane.scrollIntoView();
          },
          "fileEntry",
        );
        b.title = path;
        if (descriptions[key]) b.append(e("small", "", descriptions[key]));
        parent.append(b);
      }
    }
  }
  tree.append(e("div", "treeLabel", "开发归档"));
  populate(tree, Object.keys(a.files));
  tree.append(e("div", "treeLabel", "预置输入 · 清单"));
  populate(tree, Object.keys(a.inputs), true);

  const t = a.trials[feedChoice[i]];
  const b = tree.querySelector(
    '[title="' +
      (t ? "trial-" + t.num + "/source/solution.py" : "final/solution.py") +
      '"]',
  );
  for (let el = b.parentElement; el !== tree; el = el.parentElement)
    if (el.tagName === "DETAILS") el.open = true;
  b.click();
}
