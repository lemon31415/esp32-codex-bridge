# ESP32-Codex 双端智能交互系统

ESP32 语音终端与 Windows Codex 桌面版共用同一条 Codex 会话的桥接项目。

## 当前进度

| 阶段 | 内容 | 状态 |
|---|---|---|
| M1 | 环境检查、接口梳理 | 已完成 |
| M2 | 原会话写入验证 | 已完成 |
| M3 | 共享后端接入、双端实时互通 | 已完成 |
| M4 | ESP32 固件与桥接服务 | 未开始 |
| M5 | 研究数据中心 | 未开始 |

已完成的能力只有一项：外部程序与桌面版可以同时操作同一条 Codex 会话，消息实时互见。
ESP32 端、语音、显示、TTS、数据库与数据中心尚未开始。

## 目录

| 目录 | 作用 | 状态 |
|---|---|---|
| `proto/` | 后端转接层：`codexbridge.exe`（纯 C#）与源码 `CodexBridgeRelay.cs` | 运行中 |
| `config/` | 非敏感配置模板；实际配置 `bridge.local.json` 不入库 | 使用中 |
| `docs/` | 评估报告、实施方案、数据体系设计、事故记录 | 使用中 |
| `legacy/` | 已淘汰的历史实现，仅供追溯，不参与运行 | 归档 |
| `esp32_firmware/` | ESP32-S3 固件 | 未开始 |
| `data_center/` | PySide6 研究数据中心 | 未开始 |
| `tests/` | 自动化与手工测试（`manual/` 存放一次性验证脚本） | 部分 |
| `experiments/` | 实验配置与原始数据 | 未开始 |
| `research_records/` | 研发过程记录 | 使用中 |
| `scripts/` | 辅助脚本 | 未开始 |
| `data/` | SQLite 数据库（不入库） | 未开始 |

## 运行方式

1. 运行 `enable-bridge.bat` 写入 `CODEX_CLI_PATH`（指向 `proto/codexbridge.exe`）。
2. 完全退出并重新打开 Codex 桌面版。
3. 中间层会连接共享后端 `127.0.0.1:49880`；连接不上则自动退回原生后端。

回滚：运行 `disable-bridge.bat` 后重启桌面版。

## 依赖

- Python 3.12（见 `requirements.txt`）
- .NET Framework 4（编译 `proto/codexbridge.cs`）
- Codex 桌面版 26.1120.6357.0（后端 `codex-cli 0.171.0-alpha.13.2`）

## 注意

- 桌面版升级可能改变后端启动参数，升级后需重新验证双端互通。
- `proto/*.exe` 是编译产物，不入库；换机器需重新编译。

## 已知限制

### 启动时弹出一次 JavaScript 错误

启用共享后端后，桌面版每次启动会弹出一次 `Connection for host ID local not found`，点击「确定」后一切正常。

- **原因**：桌面版启动瞬间按固定主机标识查找后端连接，此时连接尚未登记。由"替换后端"这一动作引起，与实现方式无关（已用原生后端做对照验证）。
- **影响**：仅启动时提示一次，不影响会话、数据与功能。
- **规避**：演示前先启动一次并关闭提示。
- **详见**：`research_records/2026-12-01-已知限制-启动弹窗.md`
