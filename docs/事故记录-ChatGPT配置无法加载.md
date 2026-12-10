# 修复记录：「无法加载 ChatGPT 配置」（config.toml web_search 非法枚举）

- 日期：2026-12-02
- 现象：Codex 桌面版启动弹「无法加载 ChatGPT 配置」，文件定位到 `C:\Users\YOURNAME\.codex\config.toml:6:14`
- 报错原文：`unknown variant \`enabled\`, expected one of \`disabled\`, \`cached\`, \`indexed\`, \`live\``
- 结论：`web_search` 是**枚举字段**，只接受 4 个字面量；被写成了不存在的 `"enabled"`。与网络、桥接层无关。

## 根因

`config.toml` 第 6 行：

```toml
web_search = "enabled"     # 非法：schema 里没有 enabled 这个 variant
```

桌面版启动时 `app-server` 反序列化配置失败，随之：

```
warning [bundled-plugins] bundled_plugins_reconcile_failed
  errorMessage="failed to reload config: C:\Users\YOURNAME\.codex\config.toml:6:14: unknown variant `enabled`, ..."
warning Desktop startup policy read failed attempt=1 phase=policy-read reason=config retrying=false
```

注意这里的 `reason=config`（对照上一次事故是 `reason=protocol`）——
它直接指出失败发生在配置解析阶段，不是网络。

## 合法取值

| 值 | 含义 |
|---|---|
| `disabled` | 关闭 web search（本次事故前的原值） |
| `cached` | 走缓存/已索引结果（**本次改为该值**，较稳） |
| `indexed` | 走索引检索 |
| `live` | 实时抓取 |

（四值来自报错信息里的枚举列表本身；各档具体行为按字段名推断。）

## 改动

```diff
- web_search = "enabled"
+ web_search = "cached"
```

- 文件：`C:\Users\YOURNAME\.codex\config.toml`
- 备份：`C:\Users\YOURNAME\.codex\config.toml.bak-websearch-20261201`（3651 字节）

## 验证

1. `python -m tomllib` 解析：`TOML OK  web_search = cached | model = deepseek-v4.1-flash-1017 | provider = dashscope`
2. `codexbridge.exe ... --print-startup-config`：0.1s，RC=0，stdout 942 字节启动配置，stderr 空
3. 重启桌面后日志**不再出现** `unknown variant` / `reason=config`；`bridge.log` 走 `passthrough -> native` 后正常 `starting hub` + `relay connected`
4. 界面正常进入「我们应该在 CodexWorkspace 中做些什么？」，模型 `DeepSeek-V4.1-Flash · 1017 高`

## 备注：桥接层已重构

本次事故排查时 `proto/ws_shim.py`（python）已被替换为 `proto/CodexBridgeRelay.cs` + `codexbridge.exe`（纯 C#），
上一份事故里的 oneshot 判定已内建：

```csharp
static readonly string[] ONESHOT = { "--print-startup-config", "--version", "-V", "--help", "-h" };
...
if (!runServer || oneshot) { Log("passthrough -> native: " + ...); }
```

旧的 python 实现与备份已归档到 `legacy/`，上一份记录在 `docs/事故记录-无法加载组织设置.md`。

## 回滚

```
copy /Y "C:\Users\YOURNAME\.codex\config.toml.bak-websearch-20261201" "C:\Users\YOURNAME\.codex\config.toml"
```

（回滚会把 `web_search` 恢复到事故前的 `"disabled"`；想要开启搜索就填 `cached` / `indexed` / `live` 之一，别写 `enabled` / `true`。）