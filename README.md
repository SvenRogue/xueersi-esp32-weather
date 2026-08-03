# 学而思小喵掌机 · 联网天气应用

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

在学而思 ESP32 编程掌机（小喵 XiaoMiao）上显示**当前天气 + 未来三天预报**的 MicroPython 应用。

```
┌──────────────────────────────┐
│ 上海市            12:34      │  ← 城市名 + 时间（NTP）
├──────────────────────────────┤
│   ☁(图标)        30          │  ← 天气图标 + 大号温度
│              阵雨            │  ← 中文天气描述
├──────────────────────────────┤
│ 湿度 63%                     │
│ 南风 11km/h                  │
│ 体感 35度  B翻页             │
└──────────────────────────────┘
```

## 功能

- **天气显示**：当前温度、湿度、风向风速、体感温度、中文天气描述
- **B 键翻页**：查看未来三天预报（星期、最高/最低温、天气描述）
- **A 键刷新**：手动刷新；每 30 分钟自动刷新（可配置）
- **数据源**：[wttr.in](https://wttr.in)（免费、免注册）

## 效果预览

![今日天气](docs/screen_000001.png)　![三天预报](docs/screen_000002.png)

## 硬件

| 组件 | 说明 |
|------|------|
| 主控 | ESP32（WROVER，带 PSRAM） |
| 屏幕 | ST7735 160×128 TFT，SPI 接口 |
| 按键 | 6 键（方向键 + A/B） |
| 其他 | MicroSD、蜂鸣器、光感、热敏、I2C、UART |

## 依赖

本项目运行依赖社区项目 [rocaltair/xueersi-xiaomiao-mp](https://github.com/rocaltair/xueersi-xiaomiao-mp) 提供的：

- MicroPython 固件（`bins/` 目录，ESP32 GENERIC SPIRAM 版本）
- `lib/` 屏幕驱动与中文字体（本项目已包含在 `lib/`）

## 快速开始

### 1. 刷入 MicroPython 固件

从 [rocaltair/xueersi-xiaomiao-mp](https://github.com/rocaltair/xueersi-xiaomiao-mp) 下载固件：

```bash
esptool.py --chip esp32 --port COM3 erase_flash
esptool.py --chip esp32 --port COM3 --baud 921600 write_flash -z 0x1000 ESP32_GENERIC-SPIRAM-*.bin
```

> `COM3` 换成实际串口号。刷机前建议先备份原固件：`esptool.py --chip esp32 --port COM3 read_flash 0 0x400000 backup.bin`

### 2. 上传文件

掌机根目录结构：

```
/（掌机 flash 根目录）
├── main.py            ← 开机自启入口
├── weather.py         ← 天气应用
├── wifi_config.txt    ← 你的 WiFi 配置（见下）
└── lib/               ← 驱动与字体（本项目已包含）
```

推荐用 Thonny（图形化）或 `mpremote` 上传：

```bash
mpremote cp weather.py :weather.py
mpremote cp main.py :main.py
mpremote cp -r lib :lib
```

### 3. 配置 WiFi

将 `wifi_config.example.txt` 复制为 `wifi_config.txt`，填入你的 WiFi（2.4GHz，ESP32 不支持 5GHz）：

```
MyWiFiName
MyWiFiPassword
```

## 自定义

| 想改什么 | 在哪改 |
|---------|--------|
| 城市 | `weather.py` 顶部 `CITY_NAME`（显示名）与 `WTTR_PATH`（如 `/shanghai?format=j1`） |
| 刷新间隔 | `weather.py` 顶部 `REFRESH_MIN`（分钟） |
| 背景/文字颜色 | `weather.py` 顶部 `C_BG` / `C_FG` 等常量 |
| 天气描述映射 | `weather.py` 顶部 `WEATHER_TEXT` |

## 测试

本地（CPython）测试天气解析逻辑：

```bash
python test_weather.py
```

## 致谢

- 固件与 `lib/` 库：[rocaltair/xueersi-xiaomiao-mp](https://github.com/rocaltair/xueersi-xiaomiao-mp)（基于 [funnygeeker/micropython-easydisplay](https://github.com/funnygeeker/micropython-easydisplay)）
- 天气数据：[wttr.in](https://wttr.in)
