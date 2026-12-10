# ESP32-S3 语音终端（固件）

状态：**v0.1 已编译通过，尚未烧录**

## 硬件

| 部件 | 型号 | 接口 |
|---|---|---|
| 主控 | ESP32-S3 (QFN56, rev v0.2) | 双核 240 MHz |
| 内存 | 8 MB PSRAM（八线） | — |
| Flash | 16 MB (GigaDevice) | 四线 QIO |
| 麦克风 | INMP441 | I2S |
| 显示屏 | SSD1306 OLED 128x64 | I2C |
| 串口 | 芯片原生 USB-Serial/JTAG | COM4 |

## 构建与烧录

本机使用 ESP-IDF 5.5.6，位于 `D:\Espressif\frameworks\esp-idf-v5.5.6`。

```bat
scripts\idf.bat build                 :: 编译
scripts\idf.bat -p COM4 flash         :: 烧录
scripts\idf.bat -p COM4 monitor       :: 看串口输出
```

> 注意：系统 Python 已升级到 3.12，但 IDF 安装时用的是 3.11。
> `scripts/idf.bat` 里已显式指定 `IDF_PYTHON_ENV_PATH`，直接用它即可，不要手动 call export.bat。

## 当前固件功能（v0.1）

1. 连接 Wi-Fi（2.4 GHz）
2. 串口打印 IP、信号强度、剩余内存
3. 每 5 秒一次心跳

**不含**：屏幕显示、麦克风录音、与电脑通信。这些在后续版本加入。

## 待办

- [ ] 填写 `main/secrets.h` 的 Wi-Fi 名称与密码（该文件不入库）
- [ ] 确认 OLED 与麦克风的实际接线，更新 `main/pins.h`
- [ ] v0.2：SSD1306 显示
- [ ] v0.3：WebSocket 连接电脑桥接程序
- [ ] v0.4：INMP441 录音并上传
