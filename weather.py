# -*- coding: utf-8 -*-
"""
学而思小喵掌机 · 联网天气应用（MicroPython）

- 硬件：学而思 ESP32 编程掌机（ESP32 + ST7735 160x128 TFT）
- 依赖（来自 github.com/rocaltair/xueersi-xiaomiao-mp，放在 /lib 下）：
    lib/const.py  lib/hardware.py  lib/wifi_manager.py
    lib/st7735_buf.py  lib/easydisplay.py
    lib/text_lite_16px_2312.v3.bmf   （中文字体）
- 数据源：wttr.in（免费、免注册），默认城市上海市（可配置）
- 操作：A 键手动刷新；B 键翻页看未来三天；每 REFRESH_MIN 分钟自动刷新

用法：
    import weather
    weather.main()
或者把本文件复制为 main.py 开机自启。
"""
import gc
import json
import socket
import time
from machine import Pin

import const
from lib.hardware import new_easydisplay
from lib.wifi_manager import WifiManager

# ---------------- 配置 ----------------
CITY_NAME = "上海市"                # 顶栏显示的城市名（中文）
REFRESH_MIN = 30                    # 自动刷新间隔（分钟）
HTTP_TIMEOUT_S = 10                 # 网络超时（秒）
WTTR_HOST = "wttr.in"               # 天气数据源
WTTR_PATH = "/shanghai?format=j1"   # 默认城市：上海市（wttr.in 拼音）

# ---------------- 颜色（RGB565，本项目驱动已处理字节序） ----------------
C_BG      = 0x0010   # 深蓝背景（0x0010 = R0 G0 B16，真正的深蓝）
C_FG      = 0xFFFF   # 白
C_DIM     = 0xBDF7   # 浅灰（云的亮部）
C_GRAY    = 0x8410   # 中灰（次要文字）
C_ACCENT  = 0xFD20   # 橙（天气描述）
C_SOFT    = 0xB5B6   # 浅灰蓝（时间/星期/次要信息）
C_YELLOW  = 0xFFE0   # 黄（太阳 / 闪电）
C_BLUE    = 0x6D5F   # 浅蓝（雨滴）
C_LINE    = 0x4A69   # 分隔线

# ---------------- weatherCode -> 中文描述 ----------------
WEATHER_TEXT = {
    113: "晴",
    116: "多云", 119: "阴", 122: "阴",
    143: "雾", 248: "雾", 260: "冻雾",
    176: "阵雨", 263: "毛毛雨", 266: "毛毛雨",
    281: "冻雨", 284: "冻雨",
    293: "小雨", 296: "小雨", 299: "中雨", 302: "中雨",
    305: "大雨", 308: "大雨", 311: "冻雨", 314: "冻雨",
    317: "雨夹雪", 320: "雨夹雪",
    323: "小雪", 326: "小雪", 329: "中雪", 332: "中雪",
    335: "大雪", 338: "大雪", 350: "冰雹",
    353: "阵雨", 356: "阵雨", 359: "暴雨",
    362: "雨夹雪", 365: "雨夹雪",
    368: "小雪", 371: "小雪", 374: "冰雹", 377: "冰雹",
    386: "雷阵雨", 389: "雷阵雨", 392: "雷阵雪", 395: "雷阵雪",
    179: "阵雪", 182: "雨夹雪", 185: "冻雨",
    200: "雷阵雨", 227: "吹雪", 230: "暴雪",
}

# ---------------- weatherCode -> 图标类型 ----------------
ICON_KIND = {
    113: "sun",
    116: "cloud",
    119: "overcast", 122: "overcast",
    143: "fog", 248: "fog", 260: "fog",
    176: "rain", 263: "rain", 266: "rain",
    281: "rain", 284: "rain",
    293: "rain", 296: "rain", 299: "rain", 302: "rain",
    305: "rain", 308: "rain", 311: "rain", 314: "rain",
    317: "snow", 320: "snow",
    323: "snow", 326: "snow", 329: "snow", 332: "snow",
    335: "snow", 338: "snow", 350: "snow",
    353: "rain", 356: "rain", 359: "rain",
    362: "snow", 365: "snow",
    368: "snow", 371: "snow", 374: "snow", 377: "snow",
    386: "thunder", 389: "thunder", 392: "thunder", 395: "thunder",
    179: "snow", 182: "snow", 185: "snow",
    200: "thunder", 227: "snow", 230: "snow",
}

# ---------------- 16 方位风 -> 中文 ----------------
WIND_DIR16 = {
    "N": "北风", "NNE": "东北风", "NE": "东北风", "ENE": "东北风",
    "E": "东风", "ESE": "东南风", "SE": "东南风", "SSE": "东南风",
    "S": "南风", "SSW": "西南风", "SW": "西南风", "WSW": "西南风",
    "W": "西风", "WNW": "西北风", "NW": "西北风", "NNW": "西北风",
}

# ---------------- 星期 ----------------
WEEK_CN = ("周日", "周一", "周二", "周三", "周四", "周五", "周六")


def weekday_cn(date_str):
    """蔡勒公式：'YYYY-MM-DD' -> 中文星期。"""
    y, m, d = [int(x) for x in date_str.split("-")]
    if m < 3:
        m += 12
        y -= 1
    w = (d + 2 * m + 3 * (m + 1) // 5 + y + y // 4 - y // 100 + y // 400 + 1) % 7
    return WEEK_CN[w]


def http_get_json(host, path):
    """MicroPython socket 实现 HTTP GET，返回解析后的 dict（UTF-8 JSON）。"""
    addr = socket.getaddrinfo(host, 80, socket.AF_INET, socket.SOCK_STREAM)[0][4]
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(HTTP_TIMEOUT_S)
    try:
        s.connect(addr)
        req = (b"GET " + path.encode("utf-8") +
               b" HTTP/1.0\r\nHost: " + host.encode("utf-8") +
               b"\r\nUser-Agent: curl/8.0\r\nAccept: application/json\r\n" +
               b"Connection: close\r\n\r\n")
        s.sendall(req)
        buf = bytearray()
        while True:
            chunk = s.recv(1024)
            if not chunk:
                break
            buf.extend(chunk)
    finally:
        s.close()
    body = bytes(buf)
    for sep in (b"\r\n\r\n", b"\n\n"):
        i = body.find(sep)
        if i >= 0:
            body = body[i + len(sep):]
            break
    return json.loads(body.decode("utf-8"))


def parse_weather(data):
    """从 wttr.in format=j1 响应提取当前天气摘要 + 未来三天预报。"""
    cur = data["current_condition"][0]
    code = int(cur["weatherCode"])
    forecast = []
    for w in data.get("weather", [])[:3]:
        h0 = w["hourly"][0]
        fc = int(h0["weatherCode"])
        forecast.append({
            "date": w["date"],
            "week": weekday_cn(w["date"]),
            "maxtemp": w["maxtempC"],
            "mintemp": w["mintempC"],
            "code": fc,
            "text": WEATHER_TEXT.get(fc, "未知"),
            "kind": ICON_KIND.get(fc, "overcast"),
        })
    return {
        "city": CITY_NAME,
        "code": code,
        "text": WEATHER_TEXT.get(code, "未知"),
        "kind": ICON_KIND.get(code, "overcast"),
        "temp": cur["temp_C"],
        "feels": cur["FeelsLikeC"],
        "hum": cur["humidity"],
        "wind": cur["windspeedKmph"],
        "wind_dir": WIND_DIR16.get(cur["winddir16Point"], cur["winddir16Point"] + "风"),
        "forecast": forecast,
    }


def _draw_cloud(ed, cx, cy, color):
    """三椭圆叠加画一朵云，中心 (cx, cy)。"""
    ed.ellipse(cx - 7, cy, 9, 7, color, True)
    ed.ellipse(cx + 6, cy - 2, 8, 6, color, True)
    ed.ellipse(cx + 1, cy - 5, 9, 7, color, True)
    ed.fill_rect(cx - 16, cy, 32, 9, color)


def draw_icon(ed, kind, x, y):
    """在 (x, y) 左上角绘制 40x40 天气图标（framebuf 原语）。"""
    cx, cy = x + 20, y + 20
    if kind == "sun":
        ed.ellipse(cx, cy, 10, 10, C_YELLOW, True)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1),
                       (1, 1), (1, -1), (-1, 1), (-1, -1)):
            ed.line(cx + dx * 13, cy + dy * 13, cx + dx * 17, cy + dy * 17, C_YELLOW)
    elif kind == "cloud":
        _draw_cloud(ed, cx, cy + 3, C_DIM)
        ed.ellipse(cx + 11, cy - 11, 6, 6, C_YELLOW, True)   # 右上小太阳
    elif kind == "overcast":
        _draw_cloud(ed, cx, cy, C_DIM)
    elif kind == "fog":
        for i in range(3):
            ed.hline(x + 2, y + 10 + i * 10, 36, C_DIM)
    elif kind == "rain":
        _draw_cloud(ed, cx, cy - 4, C_DIM)
        for i in range(4):
            ed.line(x + 8 + i * 8, y + 26, x + 4 + i * 8, y + 36, C_BLUE)
    elif kind == "snow":
        _draw_cloud(ed, cx, cy - 5, C_DIM)
        for i in range(3):
            sx, sy = x + 10 + i * 9, y + 29
            ed.line(sx - 3, sy, sx + 3, sy, C_FG)
            ed.line(sx, sy - 3, sx, sy + 3, C_FG)
    elif kind == "thunder":
        _draw_cloud(ed, cx, cy - 4, C_DIM)
        ed.line(cx - 3, y + 24, cx - 7, y + 32, C_YELLOW)
        ed.line(cx - 7, y + 32, cx, y + 32, C_YELLOW)
        ed.line(cx, y + 32, cx - 3, y + 40, C_YELLOW)
    else:
        _draw_cloud(ed, cx, cy, C_DIM)


def draw_ui(ed, w, page=0):
    """绘制天气界面（160x128 横屏）。page: 0=今天 1=明天 2=后天。
    注意：所有 text 必须传 bg_color=C_BG——easydisplay 默认 bg_color=0(黑)，
    会为每个字符画黑色背景块（表现为"黑条"）。"""
    ed.fill(C_BG)
    # 顶栏：城市名（左）+ 页信息（右）
    ed.text(w["city"], 4, 2, color=C_FG, bg_color=C_BG)
    if page == 0:
        if w.get("clock"):
            ed.text(w["clock"], 160 - 8 * len(w["clock"]) - 4, 2, color=C_SOFT, bg_color=C_BG)
    else:
        # 注意：forecast[0] 是今天，page=1 应显示明天(forecast[1])，page=2 后天
        f = w["forecast"][page] if len(w["forecast"]) > page else None
        if f:
            ed.text(f["week"], 160 - 16 * len(f["week"]) - 4, 2, color=C_SOFT, bg_color=C_BG)
    ed.hline(0, 18, 160, C_LINE)

    if page == 0:
        # 今天：当前天气
        draw_icon(ed, w["kind"], 6, 24)
        ed.text(w["temp"], 58, 20, color=C_FG, size=32, bg_color=C_BG)
        ed.text(w["text"], 58, 58, color=C_ACCENT, bg_color=C_BG)
        ed.hline(0, 74, 160, C_LINE)
        ed.text("湿度 " + w["hum"] + "%", 6, 78, color=C_FG, bg_color=C_BG)
        ed.text(w["wind_dir"] + " " + w["wind"] + "km/h", 6, 94, color=C_FG, bg_color=C_BG)
        ed.text("体感 " + w["feels"] + "度  B翻页", 6, 110, color=C_FG, bg_color=C_BG)
    else:
        # 未来：最高温 + 描述 + 最低温（forecast[0]=今天，page 从 1 起对应明天/后天）
        f = w["forecast"][page] if len(w["forecast"]) > page else None
        if f is None:
            ed.text("无预报数据", 40, 54, color=C_SOFT, bg_color=C_BG)
        else:
            draw_icon(ed, f["kind"], 6, 24)
            ed.text(f["maxtemp"], 58, 20, color=C_FG, size=32, bg_color=C_BG)
            ed.text(f["text"], 58, 58, color=C_ACCENT, bg_color=C_BG)
            ed.hline(0, 74, 160, C_LINE)
            ed.text("最高 " + f["maxtemp"] + "度", 6, 78, color=C_FG, bg_color=C_BG)
            ed.text("最低 " + f["mintemp"] + "度", 6, 94, color=C_FG, bg_color=C_BG)
            ed.text(f["date"] + "  B翻页", 6, 110, color=C_SOFT, bg_color=C_BG)
    ed.show()


class WeatherApp:
    def __init__(self):
        # 注意：clear 必须为 False——easydisplay 的 text() 会在 clear=True 时
        # 每次调用都清屏，导致多元素 UI 只剩最后一个元素（表现为黑屏）。
        self.ed = new_easydisplay(color=const.COLOR_WHITE, show=False, clear=False)
        self.ed.fill(C_BG)
        self.ed.show()
        self.wifi = WifiManager()
        self.btn_a = Pin(const.PIN_BTN_A, Pin.IN)
        self.btn_b = Pin(const.PIN_BTN_B, Pin.IN, Pin.PULL_UP)
        self.clock = ""

    # ---------- 基础 ----------
    def msg(self, lines):
        """居中显示多行提示，中文 16px。"""
        self.ed.fill(C_BG)
        y = 34
        for ln in lines:
            width = 0
            for ch in ln:
                width += 8 if ord(ch) < 128 else 16
            x = (160 - width) // 2
            self.ed.text(ln, max(0, x), y, color=C_FG, bg_color=C_BG)
            y += 22
        self.ed.show()

    def wait_key(self, timeout_ms):
        """等待按键；返回 'A'/'B'，超时返回 None。"""
        deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
        while time.ticks_diff(deadline, time.ticks_ms()) > 0:
            if self.btn_a.value() == 0:
                while self.btn_a.value() == 0:
                    time.sleep_ms(20)
                return "A"
            if self.btn_b.value() == 0:
                while self.btn_b.value() == 0:
                    time.sleep_ms(20)
                return "B"
            time.sleep_ms(50)
        return None

    # ---------- 网络 ----------
    def connect_wifi(self):
        self.msg(["正在连接 WiFi...", "请稍候"])
        if self.wifi.turn_on():
            try:
                self.wifi.sync_time()
            except Exception:
                pass
            return True
        return False

    def ensure_wifi(self):
        """连不上则循环提示，A 重试。"""
        while not self.connect_wifi():
            self.msg(["未连接网络", "请检查 wifi_config.txt", "按 A 键重试"])
            if self.wait_key(60000) == "A":
                continue
        # 更新时间
        try:
            rtc_time = time.localtime()
            self.clock = "%02d:%02d" % (rtc_time[3], rtc_time[4])
        except Exception:
            self.clock = ""

    # ---------- 主循环 ----------
    def run(self):
        self.ensure_wifi()
        page = 0
        w = None
        while True:
            if w is None:
                try:
                    w = parse_weather(http_get_json(WTTR_HOST, WTTR_PATH))
                    w["clock"] = self.clock
                except Exception as e:
                    self.msg(["获取天气失败", repr(e), "按 A 键重试"])
                    while True:
                        if self.wait_key(120000) == "A":
                            break
                    gc.collect()
                    continue
            draw_ui(self.ed, w, page)
            gc.collect()
            # 等待：A=刷新 B=翻页 超时=自动刷新
            action = self.wait_key(REFRESH_MIN * 60000)
            if action == "A":
                w = None
            elif action == "B":
                page = (page + 1) % 3
            else:  # 超时自动刷新
                w = None


def main():
    app = WeatherApp()
    app.run()


if __name__ == "__main__":
    main()
