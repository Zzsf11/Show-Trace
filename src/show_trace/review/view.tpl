<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>@GAME@ · Show Trace</title><style>@CSS@</style></head>
<body><header><div class="wrap top"><b><i>›_</i> Show Trace</b><span class="crumb">/　Review</span></div></header>
<div class="wrap layout"><main>
<div class="title"><h1>@GAME@</h1><button id="summaryBtn" class="bt" aria-expanded="false" aria-controls="scores">成绩总览</button><button class="notebtn" id="noteBtn" aria-controls="notes">审阅重点</button></div>

<div id="scores" hidden></div>
<div class="sticky"><div id="tabs"></div><div id="controls"></div></div>
<div id="main"></div>
</main><aside id="notes"><div class="row"><b>审阅重点</b><button id="closeNote" aria-label="关闭注释">×</button></div><p id="lead"></p><div id="observations"></div>
<details class="method"><summary>记录说明</summary><p>按公开的模型说明分段，每个动作只连接本次调用的结果。只有提供试玩数据时才显示成绩。长测低分取两次长测中较低的分数。</p></details></aside></div><dialog id="zoom" aria-label="查看原图"><img alt="游戏原始观测"><button onclick="this.parentNode.close()">关闭　Esc</button></dialog>
<script id="trace-data" type="application/json">@DATA@</script><script id="extra" type="application/json">@EXTRA@</script><script id="images" type="application/json">@IMAGES@</script><script>
@SCRIPT@</script></body></html>
