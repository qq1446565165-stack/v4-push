# V4精选 云端推送（GitHub Actions + Server酱）

> 当前状态（2026-12-21 已部署）：仓库 https://github.com/qq1446565165-stack/v4-push ，Secret `SERVERCHAN_SENDKEY` 已配置，手动测试推送成功。注意：这个 GitHub 账号是 2026-12-21 刚注册的新账号，GitHub 对新账号/新仓库的 schedule 定时触发有注册延迟（通常数小时~48 小时不等），延迟期内到点可能不触发。今天（12-21）已用一次后台长等待任务兜底，14:25 会推送；等定时激活后即可完全无人值守。临时探针工作流 `.github/workflows/sched-test.yml`（每5分钟）用来确认定时是否已激活，确认后可删除。

电脑完全关机、断网也能用：由 GitHub 的服务器在北京时间 **周一至周五 14:17 触发**，脚本等到 **14:25** 开始扫描，几秒~1 分钟出结果，然后通过 **Server酱** 推送到微信。规则与电脑端【V4精选】/ `推送V4精选.ps1` 一致：

- 剔除 ST / 退市股
- 量能Δ > 0（当日成交量为 3/5/7 日最低＝缩量）
- 涨幅 2.0% ~ 2.5%
- 流通市值 ≤ 30 亿
- 60 日涨幅 ≤ 0
- 已排除涨停

数据源：腾讯批量行情（涨幅 / 流通市值 / 60日涨幅）+ 腾讯 K 线（量能Δ）；股票池用仓库里的 `universe.csv`（2026-12-18 快照的 3053 只主板股票）。

---

## 一、一次性配置（大约 5 分钟）

### 第 1 步：准备 GitHub 账号和仓库

1. 打开 https://github.com 注册/登录。
2. 右上角 **+ → New repository**：
   - Repository name：随便，例如 `my-v4-push`
   - 选 **Private**（推荐；Private 每月免费 2000 分钟 Actions，这个任务每月约 300 分钟，够用）或 Public 都行
   - 点 **Create repository**
   - 建议勾选 **Add a README**（可选）

### 第 2 步：上传文件（3 个文件，保持目录结构）

仓库里需要这些文件（本文件夹内的全部内容）：

```
.github/workflows/v4-push.yml     ← 定时任务定义（必须放在 .github/workflows/ 下）
v4_push.py                        ← 筛选 + 推送脚本
universe.csv                      ← 股票池（3053 只主板）
```

**方法 A：GitHub Desktop（最省事）**
1. 打开 https://desktop.github.com 下载安装 GitHub Desktop，登录。
2. File → Add local repository → 选择包含本文件夹的目录（或者 Clone 你刚建的仓库到本地，把本文件夹的 `.github`、`v4_push.py`、`universe.csv` 复制进去）。
3. 填写提交信息 → Commit → Push origin。

**方法 B：网页上传**
1. 在仓库页打开 **Add file → Create new file**：
   - 文件名输入 `.github/workflows/v4-push.yml`（输入 `/` 会自动建文件夹）→ 把 `v4-push.yml` 的内容粘贴进去 → Commit changes。
2. **Add file → Upload files** → 把 `v4_push.py` 和 `universe.csv` 拖进去 → Commit changes。
3. 确认文件列表中能看到 `.github/workflows/v4-push.yml`、`v4_push.py`、`universe.csv`。

### 第 3 步：把 Server酱 SendKey 放进 Secret

1. 进入仓库 **Settings → Secrets and variables → Actions → New repository secret**
2. Name 填：`SERVERCHAN_SENDKEY`
3. Secret 填：你的 Server酱 SendKey（在 https://sct.ftqq.com → Key 与在线测试 里复制）
4. 点 **Add secret**

⚠️ SendKey 相当于密码：不要写进代码文件、不要发在聊天/截图里。之前那张控制台截图里 SendKey 是露出来的，建议先在 Server酱后台点「重置密钥」，再用新的。只存在 GitHub Secret 里最安全。

### 第 4 步：开启 Actions（如果被禁用）

仓库页 **Actions** → 如出现提示，点 **I understand my workflows, go ahead and enable them**。

### 第 5 步：手动测试一次

1. 仓库页 **Actions** → 左侧点 **V4精选推送(云端,电脑关机也能跑)**
2. 右侧 **Run workflow**：
   - Branch: `main`
   - `dry_run`：`false`（先看微信推送）或 `true`（只在日志里看结果，不推送，推荐第一次先用 true 看日志有没有跑通）
   - `ignore_window`：**`true`**（手动测试时忽略时间/交易日限制，立即运行；测试日期在周末也能跑）
   - `test_tag`：`true`（标题带 [测试]）
3. 点绿色 **Run workflow**，等约 1 分钟，点进这次运行看日志。最后几行应类似：

```
[10:22:38] 股票池: 3053 只 (来源: universe.csv)
[10:22:40] 行情返回: 3053 只
[10:22:40] 初步候选(...): 59 只
[10:22:41] 最终 V4精选: 57 只
... 
[10:22:41] DRYRUN 未发送
```

`dry_run=false` 时最后一行会是 `推送成功: V4精选 12-21 N只 候选=N pushid=...`，手机微信应收到消息。

### 第 6 步：确认定时

不用再做任何事，工作日北京时间 14:17 GitHub 会自动触发。可以在 Actions 页面看到历史运行记录。
（如果当天是手动/兜底触发的：在 Actions → 该工作流 → Run workflow 里把 dry_run=false、ignore_window=false、test_tag=false，如果是上午想让它等到 14:25 再跑，可把 force_wait 选 true，最长等 5.5 小时。同一北京日期内已成功推送过会通过 Actions 缓存自动去重，不会重复发。手机浏览器登录 GitHub 也能这样点 Run workflow。）

---

## 二、时间说明（重要）

- 定时写的是 **UTC 06:17 = 北京时间 14:17**（故意用奇数分钟，减轻整点拥堵延迟）。
- GitHub Actions 的定时并不保证秒级准时，**通常会延迟几分钟**（偶尔十几分钟）。
- 脚本内部会 **等到北京时间 14:25 才开始扫描**；如果你想让推送更早/更晚，改 `.github/workflows/v4-push.yml` 里两个地方：
  - `cron: '17 6 * * 1-5'`（14:17 触发）
  - `WAIT_UNTIL: '14:25'`（扫描开始时间）
- 如果到 **14:55** 之后这次任务才启动，脚本会直接跳过（避免收盘后才推盘中数据）。
- 每次运行包含等待时间，约 12~25 分钟。当前仓库已设为 Public，公开仓库 Actions 标准运行器免费；Private 每月 2000 分钟，约 22 个交易日 × 15 分钟 ≈ 330 分钟也够用。
- 新账号/新仓库的 schedule 可能要等一段时间才被 GitHub 调度器注册（社区反馈 1 小时~2 天不等）。若超时没触发，可先用 `force_wait` 手动兜底，或告知我排查。

---

## 三、推送内容说明

微信消息标题：`V4精选 MM-DD N只`（手动测试带 `[测试]` 前缀）

正文表格列：代码 / 名称 / 现价 / 涨幅 / 量能Δ / 流通市值(亿) / 60日涨幅 / 评分。
- **评分列显示 `--`**：云端只做筛选，不算电脑端程序那套完整评分（★增强组 请在电脑程序里看）。排序按涨幅降序。
- 无符合条件的票时 **不推送**（与电脑端一致），Actions 日志会显示 `最终 V4精选: 0 只`。
- 正文会注明：这是约 14:25 的盘中扫描，量能Δ/涨幅是盘中值，收盘前请复核；历史参考数据（127条 +1.60% 胜率70.9%）是「次日开盘买、尾盘卖」口径，**尾盘当天买入口径未单独验证**。不构成投资建议。

---

## 四、常见问题

**1. 微信没收到消息**
- 看 Actions 日志：若显示 `最终 V4精选: 0 只` → 当天没有符合条件的票，属正常跳过。
- 若显示 `未配置 SERVERCHAN_SENDKEY` → Secret 名字没写对，重新按第 3 步添加。
- 若显示 `Server酱推送失败` → 检查 Server酱余额（免费版每天 5 条）、SendKey 是否有效（可重置后更新 Secret）。
- SendKey 以 `sctp` 开头和 `SCT` 开头脚本都支持。

**2. 日志出现 `行情获取异常(不足1000只)` 或大量批次失败**
- GitHub 的服务器在海外，个别时候访问腾讯/新浪接口会失败。把失败的运行截图/日志发我，可换备用数据源或改运行方式。
- 偶发网络抖动：重跑一次即可。

**3. 股票池要不要更新**
- `universe.csv` 来自 2026-12-18 快照（3053 只主板）。新股/改名不会自动加入，但对 V4精选 影响极小。
- 想更新：在电脑程序里跑一次快照（或让我从最新快照重新生成 `universe.csv`）替换即可。

**4. 与电脑端结果是否完全一致**
- 规则（阈值、公式）完全照搬；量能Δ用同一套腾讯 K 线规则。抽样对照 2026-12-17 收盘快照 120 只，118 只完全一致（2 只差异是电脑端快照当天 K 线缺失/边界记 0）。
- 盘中扫描时间点不同（电脑 14:25、云端 14:25~14:30 之间），数据会略有差别，属正常。

**5. 电脑端还需要开着吗**
- 不需要。GitHub 云端会跑。电脑端程序可用于复核、看评分，以及 14:25 本地任务作为备用（可选）。
- 如果以后想换推送通道（Bark/企业微信等），或换时间，告诉我改脚本即可。

---

## 五、文件说明

| 文件 | 作用 |
|---|---|
| `.github/workflows/v4-push.yml` | 定时任务：工作日 14:17 触发，330 分钟超时（支持 force_wait 长等待 + 按日缓存去重） |
| `v4_push.py` | 云端脚本：等待到 14:25 → 批量行情 → 筛 V4精选 → 算量能Δ → Server酱推送 |
| `universe.csv` | 主板股票代码池（3053 只） |

本地测试（可选，电脑上有 Python 时）：

```powershell
python v4_push.py --dry-run --ignore-window
```

**6. 仓库 60 天无活动会自动停用定时任务**
- GitHub 对 60 天没有任何提交的仓库会自动禁用 schedule。每隔一两个月随便改一下 README（加个空格）提交一次即可保持启用；恢复方法：Actions 页面会提示，点一下 Enable 即可。
