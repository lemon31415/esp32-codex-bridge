# ESP32-Codex 双端智能交互系统

用一块 ESP32 语音终端，接入 Windows 上 Codex 桌面版**正在使用的那条会话**——不是两个会话互相同步，而是真正共用同一个 Thread。

## 它解决什么问题

绝大多数「语音助手 + 桌面智能体」的方案，本质是两个独立会话在互抄文本：上下文断裂、任务状态割裂、用户以为在跟同一个助手说话，其实在跟两个实例说话。

本项目通过一个自制的转接层（纯 C#），让桌面版与外部桥接程序连接到同一个本地后端，从而在协议层共享同一条会话，并用五条判据完成了验证（详见 `docs/通信链路说明.md`）。

## 功能特性

| 功能 | 说明 |
|---|---|
| 会话共享 | 语音端与桌面版操作同一条 Thread，消息实时互见 |
| 语音输入 | 按住 BOOT 录音，I2S 数字麦克风，松开上传 |
| 本地识别 | faster-whisper + GPU，中文约 0.3~0.8 秒 |
| 屏幕显示 | 128×64 OLED，中文由电脑渲染成点阵下发；支持流式、长文滚屏、断网提示 |
| 语音播报 | 电脑端合成，按句推送，按键可打断；长回答自动播关键点 |
| 高风险审批 | 长按 BOOT 允许、短按拒绝，超时自动拒绝，屏幕有反馈 |
| 自动恢复 | 服务中断/网络中断/断电重启后自动重连（实测断网 214 秒仍可恢复） |
| 研究数据 | 自动记录消息、任务、性能指标到 SQLite，含只读数据中心界面 |

## 架构

```
ESP32-S3  ──WiFi/WS──>  Python 桥接服务(8765)  ──>  共享后端(49880)  ──>  Codex + 模型
   │ 录音/显示/播报            │ 识别/提交/审批/TTS
   └── UDP 发现(8766) ────────┘
                              ▲
        Codex 桌面版 ──> proto/codexbridge.exe ──┘
```

## 快速开始

**硬件**：ESP32-S3（16 MB Flash / 8 MB PSRAM）、INMP441 麦克风、MAX98357A 功放、SSD1306 OLED（接线见 `docs/通信链路说明.md` 与 `esp32_firmware/main/pins.h`）。

**软件**：Windows + Codex 桌面版、Python 3.12、.NET Framework 4（编译转接层）、ESP-IDF 5.5。

1. `pip install -r requirements.txt`（GPU 用户另装 `requirements-gpu.txt`）
2. 复制 `config/bridge.example.json` 为 `config/bridge.local.json`，填入你的 `codex_exe` 路径与会话 ID
3. 编译转接层：`scripts\build-bridge.bat`，得到 `proto/codexbridge.exe`
4. 运行 `enable-bridge.bat`（写入 `CODEX_CLI_PATH`），重启 Codex 桌面版
5. 启动桥接服务：`scripts\启动桥接服务.bat`
6. 编译烧录固件：`scripts\idf.bat -p COMx build flash`

回滚：运行 `disable-bridge.bat` 后重启桌面版。

> 首次编译固件时，ESP-IDF 会自动下载 `esp_websocket_client` 组件（本仓库不提交依赖源码）。

## 目录

| 目录 | 作用 |
|---|---|
| `proto/` | 后端转接层源码与编译脚本 |
| `desktop_bridge/` | 桥接服务（识别、提交、审批、TTS、数据采集） |
| `data_center/` | PySide6 只读数据中心 |
| `esp32_firmware/` | ESP32-S3 固件 |
| `docs/` | 技术文档（通信链路、依赖清单、数据体系设计） |
| `research_records/` | 研发过程记录（按日期编号） |
| `legacy/` | 已淘汰实现，仅供追溯 |
| `tests/` `experiments/` `scripts/` | 测试、实验与辅助脚本 |

## 隐私与安全

- `config/bridge.local.json`、`config/hub.token`、`esp32_firmware/main/secrets.h` **均不入库**，请自行创建。
- `data/`（数据库、模型、日志、录音）不入库。
- 仓库内不含任何 API Key、令牌或个人信息。

## 已知限制

- 桌面版每次启动会弹一次 `Connection for host ID local not found`，点确定即可（替换后端的固有现象，已用原生后端对照验证）。
- 依赖桌面版「可替换后端」这一机制，桌面版升级后需重新验证。
- 语音识别准确率未做量化评测；复杂口音下偶有错字。

## 许可证

MIT，见 `LICENSE`。第三方组件 `esp_websocket_client` 遵循 Apache-2.0（构建时自动下载，不随仓库分发）。
