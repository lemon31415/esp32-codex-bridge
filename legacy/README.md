# 历史版本与已淘汰实现

此目录只保留**不再参与运行**的文件，用于追溯实现过程，不要在这里开发。

| 文件 | 说明 | 淘汰原因 |
|---|---|---|
| `ws_shim.py` | 早期 Python 转发层（stdio ↔ WebSocket） | 由纯 C# 转接层 `proto/CodexBridgeRelay.cs` 取代，启动耗时从 700+ ms 降到 60 ms |
| `snapshots/ws_shim.py.bak-20261201` | 上述文件的历史备份 | 同上 |
| `CodexBridgeLauncher-python.cs` | C# 启动器，负责拉起 Python | 同上 |
| `codexshim.cs` / `codexshim.exe` | 更早的启动器原型 | 功能重复，从未投入使用 |
| `snapshots/codexbridge.exe.bak-python-20261201` | 旧版转接层可执行文件 | 由新版本取代 |

当前运行的是 `proto/codexbridge.exe`（由 `proto/CodexBridgeRelay.cs` 编译）。

## snapshots/

`snapshots/` 存放“当时确实跑过、后来被替换”的二进制文件原件，
用于追溯和复现当时的行为，不参与运行，也不要在这里开发。
`*.bak-*` 默认被 .gitignore 排除，该目录单独开了白名单。
