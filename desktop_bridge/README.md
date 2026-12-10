# 桌面桥接程序

## 目录

| 路径 | 作用 |
|---|---|
| `service/main.py` | 采集服务入口 |
| `service/db.py` | SQLite 访问、迁移、备份 |
| `service/hub.py` | 共享后端客户端 |
| `service/recorder.py` | 事件 → 数据库记录 |
| `service/config.py` | 读取 `config/bridge.local.json` |
| `migrations/*.sql` | 数据库结构版本 |

## 运行

```
scripts\start-recorder.bat    启动（后台）
scripts\stop-recorder.bat     停止
```

或前台调试：

```
python desktop_bridge/service/main.py
```

## 采集内容

| 事件 | 写入 |
|---|---|
| `turn/started` | `tasks`（状态 thinking）、`task_events` |
| `item/started` / `item/completed`（工具类） | `task_events`，任务状态转 running |
| `item/completed`（用户/助手消息） | `messages` |
| `turn/completed` | 任务收尾、`performance_metrics`（总耗时、首字延迟） |
| `thread/started` | 自动订阅新会话 |
| `thread/status/changed` | `system_events`（调试级别） |

## 口径

- 所有耗时以**本机时钟**为准，记录的是"桥接程序收到事件"的时刻；
- 不使用服务端时间戳做减法（服务端只有秒级精度）；
- 跨设备指标（ESP32 相关）尚未实现，等固件接入后按 ping-pong 偏差换算。

## 当前阶段

S1（建库 + 运行事件采集）。消息、任务、性能已可记录；实验管理、功能验收、研发档案的读写接口尚未实现。
