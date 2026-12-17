// Evidence is read-only. Each layer carries its own provenance.
function reviewOverlay(frames) {
  const box = e("section", "auditOverlay");
  const title = e("div", "auditBar");
  const stamp = e("strong", "", "审阅补充");
  const frame = e("span");
  const stage = e("div", "auditStage");
  const img = e("img");
  const key = e("div", "auditKey");
  const note = e("div");
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const source = {log:"日志坐标", replay:"脚本复算", interpretation:"审阅推断"};
  const colors = ["#7fffd5","#ff8799","#ffdf84","#acbcff"];
  let index = 0, visible = true;
  const prev = button("上一张", () => draw(index - 1));
  const next = button("下一张", () => draw(index + 1));
  const toggle = button("隐藏标记", () => {
    visible = !visible;
    svg.style.display = visible ? "" : "none";
    toggle.textContent = visible ? "隐藏标记" : "显示标记";
  });
  const enlarge = button("放大", () => {
    const dialog = e("dialog", "auditDialog"), slot = document.createComment("");
    box.replaceWith(slot);
    dialog.append(box);
    document.body.append(dialog);
    const open = enlarge.onclick;
    enlarge.textContent = "关闭";
    enlarge.onclick = () => dialog.close();
    dialog.onclose = () => {
      slot.replaceWith(box);
      dialog.remove();
      enlarge.textContent = "放大";
      enlarge.onclick = open;
      enlarge.focus({preventScroll:true});
    };
    dialog.showModal();
  });
  title.append(stamp, frame);
  if (frames.length > 1) title.append(prev, next);
  title.append(toggle, enlarge);
  stage.append(img, svg);
  box.append(title, stage, key, note);
  function draw(i) {
    index = i;
    const f = frames[i];
    prev.disabled = !i;
    next.disabled = i === frames.length - 1;
    frame.textContent = f.image;
    img.alt = f.image;
    note.textContent = f.note || "";
    svg.replaceChildren();
    key.replaceChildren();
    img.onload = () => {
      const w = img.naturalWidth, h = img.naturalHeight;
      svg.setAttribute("viewBox", "0 0 " + w + " " + h);
      f.layers.forEach((layer, j) => {
        const color = colors[j % colors.length];
        const caption = e("span", "", layer.label + " · " + source[layer.source]);
        caption.style.color = color;
        key.append(caption);
        for (const [x,y,width,height] of layer.marks) {
          const mark = document.createElementNS(ns, width ? "rect" : "circle");
          const attrs = width ? {x,y,width,height} : {cx:x,cy:y,r:w/90};
          for (const [k,v] of Object.entries(attrs)) mark.setAttribute(k,v);
          mark.setAttribute("stroke",color);
          mark.setAttribute("stroke-width","2");
          mark.setAttribute("vector-effect","non-scaling-stroke");
          mark.setAttribute("fill","transparent");
          const tip = document.createElementNS(ns,"title");
          tip.textContent = caption.textContent + " (" + x + ", " + y + ")";
          mark.append(tip);
          svg.append(mark);
        }
      });
    };
    img.onerror = () => { note.textContent = "图片无法读取，未绘制标记。"; };
    img.src = "data:image/" + (pictures[f.image].startsWith("iVBOR") ? "png" : "jpeg") + ";base64," + pictures[f.image];
  }
  draw(0);
  return box;
}
