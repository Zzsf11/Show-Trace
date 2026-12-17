"""Create three synthetic traces and a portable review bundle, using only stdlib."""

import base64
import json
from pathlib import Path
import struct
import sys
import zlib


def frame(x):
    """A synthetic sensor strip. The white line marks the target."""

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    def pixel(i, j):
        if (i - x) ** 2 + (j - 48) ** 2 < 49:
            return b"\x68\xe3\xaf"
        if 124 <= i <= 125:
            return b"\xff\xff\xff"
        if i % 20 == 0 or j % 20 == 0:
            return b"\x25\x32\x41"
        return b"\x11\x18\x22"

    rows = b"".join(
        b"\0" + b"".join(pixel(i, j) for i in range(180)) for j in range(96)
    )
    header = struct.pack(">IIBBBBB", 180, 96, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )
    return base64.b64encode(png).decode()


def sample(index, name, start, finish):
    def source(amount):
        return f"def move(x, target):\n    distance = target - x\n    return min({amount}, max(0, distance))\n"

    def version(amount, change):
        return dict(
            src=source(amount),
            explain=dict(
                change=change,
                flow=["读取位置", "计算距离", f"最多前进 {amount}"],
                blocks=[
                    [1, "测量距离", "目标位置减去当前位置。"],
                    [3, "限制步长", "到达或越过目标时停止。"],
                ],
            ),
        )

    events = []

    def emit(kind, **fields):
        events.append(
            dict(
                type="item.completed",
                item=dict(type=kind, id=f"item_{len(events)}", **fields),
            )
        )

    trials = []
    emit("agent_message", text="先测量光点到目标线的距离，再调整单步移动上限。")
    emit(
        "command_execution",
        command="read measurements.csv",
        aggregated_output="\n".join(f"sensor {n}: x=40" for n in range(24)),
        exit_code=0,
        status="completed",
    )
    for n, amount in enumerate((start, finish), 1):
        if n == 2:
            emit(
                "agent_message",
                text=f"第一步走了 {start} 格。把上限改到 {finish}，再看一次位置。",
            )
        change = f"单步最多前进 {amount} 格。"
        emit(
            "command_execution",
            command=f"python trial.py {n}",
            aggregated_output=f"x={40 + amount}, target=125",
            exit_code=0,
            status="completed",
        )
        trial = dict(
            **version(amount, change),
            step=len(events),
            start=10 * n,
            duration=4,
            best=amount,
            rows=[
                [0, 1, 5, "move", {"x": 40}, True, 0, "", 12],
                [2, 41, 45, "move", {"x": 40 + amount}, True, amount, "", 10],
            ],
            photos={"1": "initial", "2": str(40 + amount)},
        )
        trials.append(trial)
    if index == 0:
        emit(
            "command_execution",
            command="check optional.log",
            aggregated_output="File not found",
            exit_code=1,
            status="failed",
        )
    emit("agent_message", phase="final_answer", text="保留第二次试玩的步长。")
    arm = dict(
        **version(finish, "沿用第二次试玩的代码。"),
        name=name,
        note=f"两次试玩分别前进 {start} 格和 {finish} 格。",
        trials=trials,
        hit=1,
        when=2,
        secs=33,
        formal=[
            dict(
                seed=seed,
                duration=4,
                focus=2,
                raw=finish,
                rows=trial["rows"],
                photos=trial["photos"],
            )
            for seed in (101, 102)
        ],
    )
    return events, arm


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    bundle = dict(
        title="位置控制 · 合成示例",
        lead="绿色光点向白线移动。比较三组的步长和最终位置。所有数据均为演示。",
        arms=[],
        actionLabels=[],
        reviewFrames=[],
        images={"initial": frame(40)},
    )
    for i, (name, start, finish) in enumerate(
        [("基线", 12, 30), ("方案 A", 24, 60), ("方案 B", 32, 85)]
    ):
        events, arm = sample(i, name, start, finish)
        (folder / f"run-{i}.jsonl").write_text(
            "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events),
            encoding="utf-8",
        )
        bundle["arms"].append(arm)
        bundle["reviewFrames"].append({
            "3": [dict(image=str(40 + start), layers=[
                dict(label="合成光点", source="replay",
                     marks=[[33 + start, 41, 14, 14]]),
                dict(label="目标", source="interpretation", marks=[[125, 48]]),
            ])]
        })
        labels = {"2": "读取位置数据", "3": "测试初始步长", "5": "验证调整后的步长"}
        if i == 0:
            labels["6"] = "检查可选日志"
        bundle["actionLabels"].append(labels)
        for amount in (start, finish):
            bundle["images"][str(40 + amount)] = frame(40 + amount)
    (folder / "bundle.json").write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
