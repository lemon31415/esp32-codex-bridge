# 变更记录

## v0.1.0 — 2026-12-01

### 已验证能力（有实测证据）

- 桌面版后端重定向到共享后端，外部程序可作为第二个客户端接入。
- 原会话恢复、历史读取、消息写入并收到回复（19:38 实测）。
- 双端实时互通：外部发送的消息在桌面端即时出现，桌面端手打内容被外部实时捕获（20:36 实测）。

### 本次工程化改动

- 新增 `.gitignore`，排除令牌、日志、数据库与构建产物。
- 新增 `requirements.txt` 冻结依赖。
- 令牌与日志路径外置到 `config/bridge.local.json`，`ws_shim.py` 改为配置驱动，保留旧路径兼容。
- 初始化 Git 仓库并完成首次提交。
- 建立目录骨架（固件、数据中心、测试、实验、研发记录）。

### 已知问题

- 绝对路径仍存在默认值中，换机器需修改配置。
- 后端断开后不会自动重连。
- 与桌面版版本强耦合，升级后需重新验证。

## v0.1.1 — 2026-12-01

### 修复

- 桌面版每次重启弹出 `Connection for host ID local not found`：转接层启动过慢导致的连接空窗，改为纯 C# 直连（58～82 ms，原 700～1000 ms）。
- 新增 `proto/CodexBridgeRelay.cs`，`CODEX_CLI_PATH` 指向 `proto/codexbridge-hub.exe`。

### 保留

- 一次性参数直通原生、连不上自动拉起后端、失败回退原生。

## v0.1.2 — 2026-12-01

### 结论

- 启动弹窗 `Connection for host ID local not found` 确认为"替换后端"的固有现象：原生后端无弹窗，替换后有（对照实验）。
- 决定保留共享后端，接受每次启动一次提示，记入已知限制 R13。
- 启动链路已由 Python 改为纯 C#（58～82 ms），保留该优化。

## v0.2.0 — 2026-12-01

### 批次 2：代码收敛

- 淘汰重复实现：`codexshim.cs/.exe`（从未投入使用）、旧 Python 启动器与 `ws_shim.py`，统一迁入 `legacy/`，仅作追溯。
- 一次性验证脚本移入 `tests/manual/`，根目录不再散落临时代码。
- 事故记录移入 `docs/`。
- 新增 `scripts/build-bridge.bat`，转接层可一条命令重新编译。
- 转接层日志改进：单条参数截断至 160 字符，超过 2 MB 自动轮转为 `.1`。

### 影响

- 运行路径不变：`CODEX_CLI_PATH` 仍指向 `proto/codexbridge.exe`，桌面版行为无变化。
- 需重启桌面版一次使新编译的转接层生效。

### 验证

| 项 | 结果 |
|---|---|
| 新转接层 initialize 往返 | 62 ms，成功 |
| 一次性参数透传 | 退出码 0，输出 942 字节合法 JSON |
| 双端互通回归 | 重启后待验证 |

## v0.4.0 — 2026-12-07

### 修复：桌面版 26.1201 启动报「无法加载组织设置」

- 根因一：桌面版升级到 26.1201.5006.0 后，自带核心从 0.171.0-alpha.13.2 升到 0.174.0-alpha.17；转接层仍把 `codex_exe` 写死在旧核心路径，新版桌面启动时调用的 `configRequirements/read`
  在旧核心上不存在 → 桌面判定 `phase=policy-read reason=rpc` 并弹恢复对话框。
- 根因二：新版桌面先起一个 `app-server --startup-oauth` 的**启动期专用**子进程，该进程走纯 stdio
  直接应答 `configRequirements/read`，且**不发 `initialize`**。经 WS hub 转发必被回 `-32600 Not initialized`。
- 修复：核心改为**自动对齐**——优先取"拉起转接层的那个桌面进程"同目录下的 `resources/codex.exe`，
  其次 `config/bridge.local.json` 的 `codex_exe`，最后才是旧默认路径；`--startup-oauth` 等启动期参数一律直通原生，不进 hub。
- 新增：`config/hub.core.txt` 记录 hub 使用的核心路径，端口上若发现是旧核心起的 hub，自动回收重启，避免桌面每次升级都复发。
- 新增：`proto/bridge.tap.log`（4 MB 轮转）记录 stdio↔WS 双向报文，便于下次定位。
- 新增：`tests/probe_config_requirements.py`，一条命令验证 `configRequirements/read` 是否可用。

### 验证

| 项 | 结果 |
|---|---|
| 直连原生核心 `configRequirements/read` | 正常返回 requirements JSON |
| 经转接层 → hub `configRequirements/read` | 正常返回，与直连一致 |
| 桌面版启动 | 无 `policy read failed`，主窗口出现，`plugin/list`、`plugin/read` 经 hub 正常往返 |

### 追加：关闭桌面版自动更新（同日）

- 桌面版唯一的更新开关只有 `[desktop] autoInstallUpdatesWhenIdle`（空闲时重启安装），关它挡不住"检查/下载/提示"。
- 真正生效的是 **托管要求层** `C:\ProgramData\OpenAI\Codex\requirements.toml`（核心 `managed_requirements.rs` 会读，文件对我们可写）：
  写 `check_for_update_on_startup = false` 与 `[feature_requirements] in_app_updates = false` 后，
  桌面版日志从 `in_app_updates_policy_latch enabled=true policy=allowed` 变为 **`enabled=false policy=denied`**。
- `~/.codex/managed_config.toml`、`%ProgramData%\OpenAI\Codex\managed_config.toml` 实测不被采信，只有 `requirements.toml` 生效。
- 同时把 `[desktop] autoInstallUpdatesWhenIdle = false` 显式写进 `~/.codex/config.toml`（配置备份 `config.toml.bak-autoupdate-*`）。

### 环境备注

- 桌面版主进程启动时还会尝试删除 `OpenAI.CodexPrimaryRuntime.v26-1205-35-0` 框架包，
  若该删除处于"延迟删除"（`0x80073D3C`），需注销/重启完成，否则 AppX 相关操作会被阻塞。

## v0.3.0 — 2026-12-01

### 批次 3：数据体系 S1

- 新增 `desktop_bridge/`：采集服务（连接共享后端、订阅会话、写入 SQLite）。
- 数据库 13 张表 + 索引，支持版本迁移与自动备份（VACUUM INTO，保留 14 份）。
- 已采集：任务、消息、工具事件、总耗时、首字延迟。
- 修正三个开发期问题：新会话未订阅、中途加入缺任务、时间戳单位不一致。
- 脚本：`scripts/start-recorder.bat`、`scripts/stop-recorder.bat`。

### 说明

`data/` 与备份不入库；正式数据从空库开始积累。
