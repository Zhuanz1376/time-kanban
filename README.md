# 见时 (Jian Shi)

macOS 记下前台 App 的时长，本机网页看板把它摊开。时长和趋势免费。¥0.99 的解读要等支付宝确认付款，并且后端有智谱密钥，才会生成。

用量默认只存在这台电脑的 SQLite 里，看板不会把它上传。

## 这一版做了什么

- macOS 采集器：每隔几秒询问当前最前面的 App，把持续时长写入本机 SQLite。
- 本机看板：今日 / 本周 / 本月、分类、App 时长榜、和上一同期的对比、设置、付费说明。
- 匿名模式默认开启。浏览器在最前面时会记下当前标签的域名；匿名开启时看板不显示具体网站名，浏览器总时长仍在。
- 今日可以给工作、学习设目标，给娱乐设上限。目标存在本机当天。分类环只表示实际占比，目标进度在目标卡上。AI 解读和教练仍是锁定的，没有接上模型时不会编一段今天的报告。
- 工作、学习、娱乐、其他和未知不能删除，可以改名字和颜色。其他分类可以自己加、改、删。删掉之后，原来归在里面的记录回到「其他」。

## 这一版没做什么

- 网站只来自浏览器当前标签，不读浏览历史，也不装浏览器扩展。
- 智谱和支付宝都只在后端读取密钥。没配齐时按钮保持停用，不会编一段解读，也不会把未付款标成已付款。
- 不提供公网部署，服务只监听本机回环地址。

采集做不到「自动覆盖一切」。它只看见 macOS 最前面的那个 App，看不见网页地址，看不见后台 App，也看不见睡眠或采集中断的空隙。

## 在这台电脑上看看板

需要 Python 3.11 或更新版本。不需要安装第三方包。

```bash
python3 -m timekanban.seed_demo
python3 -m timekanban.server
```

浏览器打开 <http://127.0.0.1:8765>。这台机器如果已经把看板开在 8766，就用那个地址。

桌面宠物只在 macOS 上跑。它会浮在其他窗口前面，点那只抱笔记本的机器人才能跟教练说话。看板上没有这个输入框。先让看板在本机开着，再另开一个终端：

```bash
python3 -m timekanban.pet
```

默认连 `http://127.0.0.1:8766`。看板如果在别的端口：

```bash
TIMEKANBAN_PET_URL=http://127.0.0.1:8765 python3 -m timekanban.pet
```

第一次会用系统自带的 `swiftc` 编译，不另装图形库。角色说明在 `timekanban/knowledge/coach.md`，改完保存即可，不用训练模型。宠物会不会真的压在所有窗口上面、透明处能不能点穿，需要你在 Mac 上看一眼。这里没有 macOS 窗口可以验。

`seed_demo` 写入的是演示数据，页面上会标明。它不是采集结果。删掉演示数据、保留以后真实采集的记录：

```bash
python3 -m timekanban.seed_demo --clear
```

没有演示数据、也没有采集时，看板仍能打开，时长为 0。

检查：

```bash
python3 -m unittest discover -s tests -v
```

## 在 macOS 上跑采集器

采集器只能在 Mac 上运行。Linux 上执行同一条命令会直接退出，并说明当前系统没有前台应用接口。

### 要授予的权限

1. 打开「系统设置 → 隐私与安全性 → 辅助功能」。
2. 打开正在运行采集器的那个终端的开关。用「终端」、iTerm，还是 Cursor 自带终端，就打开对应的那一个。
   这一项让「系统事件」(System Events) 回答：现在最前面的是哪个 App。
3. 如果系统弹出自动化授权，允许终端控制 System Events。
4. 不需要屏幕录制。采集器不申请它。浏览器在最前面时，会再问一次当前标签的地址，只留下域名。

### 运行

在仓库目录：

```bash
python3 -m timekanban.collector
```

默认每 5 秒采样一次，写入 `data/timekanban.sqlite`。只采样一次（用来确认权限是否生效）：

```bash
python3 -m timekanban.collector --once
```

换数据库或间隔：

```bash
python3 -m timekanban.collector --interval 5 --db data/timekanban.sqlite
```

采样失败时，终端会打印上面的权限步骤。授权后重新运行即可。Ctrl+C 停止；已经写下的时长还在。

### 怎样确认一次前台 App 被记下来

1. 让看板服务保持运行：`python3 -m timekanban.server`。
2. 另开一个终端，运行 `python3 -m timekanban.collector`。
3. 把某个 App（例如「终端」或「备忘录」）留在最前面，超过一个采样间隔（默认 5 秒）。终端应打印 `记录 <App 名>`。
4. 看 SQLite。macOS 自带 `sqlite3`：

```bash
sqlite3 data/timekanban.sqlite "SELECT app_name, duration_seconds, started_at, ended_at FROM sessions WHERE origin = 'collector' ORDER BY id DESC LIMIT 5;"
```

没有 `sqlite3` 命令时：

```bash
python3 -c "import sqlite3; c=sqlite3.connect('data/timekanban.sqlite'); print(c.execute(\"SELECT app_name, duration_seconds FROM sessions WHERE origin='collector' ORDER BY id DESC LIMIT 5\").fetchall())"
```

5. 刷新 <http://127.0.0.1:8765>。该 App 应出现在时长榜里，分类颜色按内置规则或你在设置里改过的结果。

数据库在 `.gitignore` 里，不会被提交。`.env` 同样被忽略。

## 看板里有什么

- 今日：标题、日期、「数据来自本机」、总时长、工作 / 学习 / 娱乐 / 其他、App 时长榜、今日相对昨日同期的增减（增加为红，减少为绿）、默认锁定的 AI 今日解读。
- 本周、本月：同一套时长和分类，加上每日堆叠，以及相对上一同期的变化。没有记录时是空的，不是编出来的趋势。
- 设置：匿名模式（默认开）、跨设备同意（默认关，勾选也不会上传）、按 App 修改分类。
- 付费：免费层和 ¥0.99 的 AI 层并排说明。密钥和公网通知地址没配齐时，支付按钮保持停用。付款结果只认验签通知或服务端查单。
- 「预览打字机（不是付款）」只在当前这一次打开的页面里播放示例句子，刷新后恢复锁定。那句话会标明不是模型生成。

对比用的是「到当前时刻为止」对上一周期的同一长度，避免刚到周一就和整整上一周比。

## 动效

全部是 CSS 过渡加少量脚本，没有第三方动画库，也没有图表库。环形图、条形和数字在第一次打开时用大约 1.5 秒长出来；今日 / 本周 / 本月切换时内容淡入淡出，选中胶囊会挪过去；条形悬停会稍亮，并浮出名称和时长；预览解锁后的 AI 句子逐字出现。

系统打开「减弱动态效果」时，生长和位移关掉，只保留大约 150 毫秒的淡入淡出。macOS 在「系统设置 → 辅助功能 → 显示 → 减弱动态效果」。Chrome 可以用渲染面板里的 `prefers-reduced-motion: reduce` 模拟。

动画不挡住首屏：页面结构先出来，数字再长。本机接口没有外链字体或脚本。

## 环境变量

密钥只放后端。复制 `.env.example` 为 `.env` 再填，不要提交 `.env`。

| 变量 | 作用 |
| --- | --- |
| `ZHIPU_API_KEY` 或 `TIMEKANBAN_ZHIPU_API_KEY` | 智谱 GLM-4.7-Flash。只在今天的解读已由支付宝确认解锁后才会请求。 |
| `ALIPAY_APP_ID` / `ALIPAY_PRIVATE_KEY` / `ALIPAY_PUBLIC_KEY` | 网页支付。私钥是 PKCS#1。留空则不能发起付款。 |
| `ALIPAY_SELLER_ID` / `ALIPAY_SELLER_EMAIL` | 可选。填了就会在通知里核对卖家。 |
| `TIMEKANBAN_ALIPAY_ENV` | `sandbox`（默认）或 `live`。 |
| `ALIPAY_GATEWAY` | 可选，覆盖网关地址。 |
| `TIMEKANBAN_PUBLIC_BASE_URL` | 公网 `https://` 地址。通知走 `/api/pay/notify`，回跳走 `/pay/return`。不填则按钮保持停用。请只把这两条路径转到本机，不要把整站时长库公开到公网。 |
| `TIMEKANBAN_DB` | SQLite 路径。默认 `data/timekanban.sqlite`。 |
| `TIMEKANBAN_HOST` | 只接受 `127.0.0.1`、`localhost`、`::1`。 |
| `TIMEKANBAN_PORT` | 默认 `8765`。 |

前端页面里没有这些密钥，接口响应里也不会带上它们。

## 目录

```
timekanban/collector.py    macOS 前台 App 轮询
timekanban/recorder.py     会话怎么累加、空隙怎么丢掉
timekanban/aggregate.py    今日 / 周 / 月与匿名显示
timekanban/server.py       本机静态页和 JSON
timekanban/seed_demo.py    演示数据
web/                       看板页面
tests/                     不依赖 macOS 的检查
```

分类规则盖住常见的工作、学习和娱乐 App，对不上的归到「其他」，可以在设置里改。Safari、微信这类本身说不清用途的，默认是「其他」。
