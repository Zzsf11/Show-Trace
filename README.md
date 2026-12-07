# Show Trace

把已经保存的 agent trajectory 转成可以直接用浏览器打开的交互式 HTML。项目来自 WeVisCut 评测中的轨迹复核方法，保留分层阅读、证据跳转和跨运行对比。运行需要 Python 3.10+，生成的报告可离线打开。

## 安装与试用

下载仓库 [packages/](https://github.com/Zzsf11/Show-Trace/tree/main/packages) 中的 wheel，或 clone 后从源码安装。

```sh
python -m pip install ./packages/show_trace-0.1.0-py3-none-any.whl
# 或在仓库根目录安装源码
python -m pip install .
```

```sh
show-trace render examples/demo.jsonl --tool-guide examples/tool-guide.json -o demo.html
show-trace scan examples/demo.jsonl -o findings.json
```

打开 `demo.html`，在右侧选择第二条运行即可并排查看。进入「规则发现」并点击某个发现，可跳到对应运行的执行步骤。报告内含所选输入的原始记录，分享报告也会分享这些记录。

## 输入格式

| 输入 | 支持的记录 |
| --- | --- |
| WeVisCut 完整 JSON | `run`、`steps`、`events`，以及保存的质检、修复、导出和最终状态字段 |
| WeVisCut `events.jsonl` | 按调用 ID 或原步骤与工具名匹配调用和返回，可用 `--agent-trace` 补充完整工具输出 |
| WeVisCut `agent_trace.jsonl` | 按日志顺序展示有步骤编号的工具执行记录 |
| ATIF JSON | 读取 `steps`、工具调用和观测，内嵌子轨迹可单独选择，相对文件引用作为数据展示 |
| 批量 JSON / JSONL | 文件包含多个上述轨迹对象，或通过多个路径传入。目录模式递归读取 JSON/JSONL/NDJSON，建议指向仅存放轨迹的目录 |

```sh
show-trace render run-a.json run-b.atif.json -o compare.html
show-trace render events.jsonl --agent-trace agent_trace.jsonl -o run.html
show-trace scan ./trajectories
```

`--tool-guide` 接受包含 `tools` 对象的 JSON。以调用中的工具名作为键，可以附上用途、参数和源码摘录。附带的样例及工具说明均为合成数据。

## 如何分析

1. 先在「全部运行」筛选同任务的样本，再选择两条运行一起查看。查看器按原始步骤顺序展示，由读者判断两个运行中对应的任务阶段。
2. 在「执行步骤」按需展开工具参数、原始返回、已记录的模型输出和离线标注。「原始事件」显示保存的事件及完整输入，「导出与修复」和「质检与状态」保留后处理记录。
3. 用 `scan` 批量检测显式工具错误、`completed_with_warnings` 以及顶层 `success` 下的配音回退。每条结果带原始步骤号、报告内的步骤及调用序号和证据字段。
4. 回到证据判断错误是否恢复、是否影响最终产物。同一问题可能触发多条规则发现，运行的 `status` 仍取自输入记录。

HTML 会把所有选中的输入嵌入同一个文件。对大型数据集可以先用 `scan` 缩小范围，再生成所选运行的报告。时间、指标和模型输出以日志实际保存的内容为准。

## 构建 wheel

```sh
python -m pip wheel --no-deps . -w dist
```
