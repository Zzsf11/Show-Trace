const blockHeights = new Map();
function grip(cls, label, start, reset) {
  const h = e("div", "grip " + cls),
    vertical = cls === "heightGrip";
  h.tabIndex = 0;
  h.setAttribute("role", "separator");
  h.setAttribute("aria-orientation", vertical ? "horizontal" : "vertical");
  h.setAttribute("aria-label", label);
  h.title = label + " · 双击复位";
  h.onpointerdown = (ev) => {
    if (ev.button !== 0 || !ev.isPrimary) return;
    ev.preventDefault();
    const axis = vertical ? "clientY" : "clientX",
      origin = ev[axis],
      move = start();
    h.setPointerCapture(ev.pointerId);
    document.body.classList.add("dragging");
    h.onpointermove = (p) => {
      if (p.pointerId === ev.pointerId) move(p[axis] - origin);
    };
    h.onlostpointercapture = () => {
      h.onpointermove = null;
      document.body.classList.remove("dragging");
    };
  };
  h.ondblclick = reset;
  h.onkeydown = (ev) => {
    const dir = (
      vertical ? ["ArrowUp", "ArrowDown"] : ["ArrowLeft", "ArrowRight"]
    ).indexOf(ev.key);
    if (dir !== -1) {
      ev.preventDefault();
      start()((dir ? 1 : -1) * (ev.shiftKey ? 80 : 24));
    }
    if (ev.key === "Home" || ev.key === "Enter") {
      ev.preventDefault();
      reset();
    }
  };
  return h;
}
const measureBlocks = new ResizeObserver((entries) => {
  for (const { target: p } of entries) {
    if (!p.clientHeight) continue;
    const box = p.parentElement;
    const bar = box.lastElementChild;
    bar.querySelector(".sizeAction").disabled = p.scrollHeight <= p.clientHeight + 1;
    bar.hidden =
      !p.style.height && p.scrollHeight <= p.clientHeight + 1;
  }
});
function sizeBlock(p) {
  const box = e("div", "sizedBlock");
  const row = p.closest(".step"),
    key = row && [row.id, p.className].join("/");
  box.hidden = p.hidden;
  p.hidden = false;
  p.replaceWith(box);
  box.append(p);
  function reset() {
    p.style.height = "";
    p.style.maxHeight = "";
    if (key) blockHeights.delete(key);
    if (bar.getBoundingClientRect().top < 130) {
      p.scrollIntoView({ block: "center", behavior: "instant" });
    }
  }
  function apply(height) {
    p.style.maxHeight = "none";
    p.style.height = Math.max(56, height) + "px";
    if (key) blockHeights.set(key, p.style.height);
  }
  const handle = grip(
    "heightGrip",
    "拖动调整显示高度",
    () => {
      const initial = p.offsetHeight,
        max = p.scrollHeight;
      return (dy) => apply(Math.min(max, initial + dy));
    },
    reset,
  );
  const bar = e("div", "heightBar");
  bar.hidden = true;
  const enlarge = e("button", "sizeAction");
  const restore = e("button", "sizeAction");
  enlarge.type = restore.type = "button";
  enlarge.textContent = "放大";
  restore.textContent = "复位";
  enlarge.title = "调高到窗口的 75%，再次点击继续调高";
  restore.title = "恢复默认高度";
  enlarge.onclick = () => {
    apply(Math.min(p.scrollHeight, Math.max(p.offsetHeight + 160, innerHeight * 0.75)));
    p.scrollIntoView({ block: "nearest" });
  };
  restore.onclick = reset;
  bar.append(handle, enlarge, restore);
  box.append(bar);
  if (key && blockHeights.has(key)) apply(parseFloat(blockHeights.get(key)));
  measureBlocks.observe(p);
}
function resizeColumns(grid) {
  const cols = [...grid.children];
  if (cols.length < 2) return;
  for (let i = 0; i < cols.length - 1; i++) {
    const h = grip(
      "widthGrip",
      "拖动调整两栏宽度",
      () => {
        const widths = cols.map((c) => c.getBoundingClientRect().width);
        const min = Math.min(246, Math.min(...widths));
        return (dx) => {
          const next = widths.slice(),
            d = Math.max(min - widths[i], Math.min(widths[i + 1] - min, dx));
          next[i] += d;
          next[i + 1] -= d;
          $("main").style.setProperty(
            "--tracks",
            next.map((w) => "minmax(0," + w + "fr)").join(" "),
          );
        };
      },
      () => $("main").style.removeProperty("--tracks"),
    );
    h.style.gridColumn = i + 1 + " / " + (i + 2);
    grid.append(h);
  }
}
function installResize(root) {
  root.querySelectorAll(".step pre,pre.log").forEach(sizeBlock);
  root.querySelectorAll(".grid").forEach(resizeColumns);
}
function resizeSidebar() {
  const layout = document.querySelector(".layout");
  layout.append(
    grip(
      "sideGrip",
      "拖动调整审阅栏宽度",
      () => {
        const initial = $("notes").offsetWidth;
        return (dx) =>
          layout.style.setProperty(
            "--notesWidth",
            Math.min(415, Math.max(185, initial - dx)) + "px",
          );
      },
      () => layout.style.removeProperty("--notesWidth"),
    ),
  );
}
