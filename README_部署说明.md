# V4精选 云端推送（GitHub Actions + Server酱）

> 当前状态（2026-12-21 已部署）：仓库 https://github.com/qq1446565165-stack/v4-push ，Secret `SERVERCHAN_SENDKEY` 已配置，手动测试推送成功。该 GitHub 账号是 2026-12-21 刚注册的新账号，实测 GitHub 的 schedule 定时约 50 分钟仍未触发（新账号/新仓库 schedule 注册延迟通常数小时~数天），所以**不再依赖 schedule**，改为自维持链式工作流 `v4-chain.yml`：任务挂在 environment `v4-daily`（Wait timer 1420 分钟 = 23 小时 40 分）上，每次跑完用 GITHUB_TOKEN 自动 `workflow_dispatch` 下一次。第一次链已于 12-21 11:18 预约（run 50720216329，预计 12-22 10:58 解冻等环境 timer、14:25 扫描推送），之后每天自动接力。今天 12-21 的推送由已启动的后台长等待任务（run 50719519423，force_wait）在 14:25 完成。`v4-push.yml` 只保留手动测试/兜底（无定时）。

电脑完全关机、断网也能用：由 GitHub 服务器上的链式工作流自动接力（约 14:05~14:25 开始/解冻，周末自动跳过推送但链继续），脚本等到 **14:25** 开始扫描，几秒~1 分钟出结果，然后通过 **Server酱** 推送到微信。规则与电脑端【V4精选】/ `推送V4精选.ps1` 一致：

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

### 第 6 步：确认链式定时（已改为链式，不依赖 schedule）

已部署时不用再配置：`.github/workflows/v4-chain.yml` 每次运行结束（无论成功失败）都会自动预约下一次；你只需在 Actions 页面看到 `v4-chain.yml` 的运行记录不断出现即可。不要手动改 environment `v4-daily` 的 Wait timer，否则节奏会变。
(手动兜底：在 Actions → `V4精选推送(云端,电脑关机也能跑)`（v4-push.yml）点 Run workflow，dry_run=false、ignore_window=false、test_tag=false，若是上午想让它等到 14:25 再跑可把 force_wait 选 true（最长等 5.5 小时）。同一北京日期内已成功推送过会通过 Actions 缓存自动去重，不会重复发。手机浏览器登录 GitHub 也能这样点。)

---

## 二、时间说明（重要）

- 主运行方式 `.github/workflows/v4-chain.yml`：任务挂在 environment `v4-daily`（Wait timer = 1420 分钟）上，每次运行结束用 GITHUB_TOKEN 自动 `workflow_dispatch` 下一次。第一次链解冻约在次日 10:58（12-21 11:18 预约），由 `FORCE_WAIT` 等到 14:25 再扫描；之后每次约 14:05~14:10 解冻，等约 15~20 分钟到 14:25 扫描；周末运行跳过推送，但链继续；如果 GitHub 排队导致某次晚于 14:55，脚本跳过当天，链自动在后续几天把时间修正回 14:25 附近。
- 脚本内部会 **等到北京时间 14:25 才开始扫描**（改时间要同时改 `v4-chain.yml` 的 `WAIT_UNTIL` 和 `v4_push.py` 默认值；等环境 timer 只有 23h40m，所以通常会在 14:05 左右解冻）。
- 若到 **14:55** 之后这次任务才启动，脚本会直接跳过（避免收盘后才推盘中数据）。
- 每次运行包含等待时间（长等待任务在 GitHub 上跑着不计费本地、24 小时上限 6 小时；当前单 job 超时设 330 分钟够用）。当前仓库为 Public，公开仓库 Actions 标准运行器免费；若改私有，每月免费 2000 分钟，约 22 交易日 × (15~20 分钟) ≈ 330~440 分钟也够。
- 为什么不用 `schedule`：新账号（今天刚注册）的 schedule 注册延迟实测不可靠（部署后 50 分钟无一次触发），已删除定时触发，避免和链式任务撞车导致重复推送（缓存去重只是第二道保险）。
- 链断了怎么办（手动 Run workflow `v4-chain.yml` 一次即可重新起链；确认 environment `v4-daily` 还存在且 Wait timer=1420）。链式任务使用 GITHUB_TOKEN 触发下一次，若 GitHub 更改限制会失败，届时改回 schedule 或手动触发均可。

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
| `.github/workflows/v4-chain.yml` | **主链**：environment v4-daily Wait timer 23h40m + FORCE_WAIT 到 14:25 + 结束自动预约下一次；按日缓存去重 |
| `.github/workflows/v4-push.yml` | 手动触发/测试/兜底（无定时；force_wait 最长等 5.5h；按日缓存去重） |
| `v4_push.py` | 云端脚本：等待到 14:25 → 批量行情 → 筛 V4精选 → 算量能Δ → Server酱推送 |
| `universe.csv` | 主板股票代码池（3053 只） |

本地测试（可选，电脑上有 Python 时）：

```powershell
python v4_push.py --dry-run --ignore-window
```

**6. 仓库 60 天无活动会自动停用定时任务**
- GitHub 对 60 天没有任何提交的仓库会自动禁用 schedule。每隔一两个月随便改一下 README（加个空格）提交一次即可保持启用；恢复方法：Actions 页面会提示，点一下 Enable 即可。
