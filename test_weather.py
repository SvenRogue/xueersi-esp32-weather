# -*- coding: utf-8 -*-
"""weather.py 的 CPython 单测：用 stub 模拟 MicroPython 硬件模块。"""
import sys
import types

# ---- stub MicroPython 模块 ----
machine = types.ModuleType("machine")
machine.Pin = lambda *a, **k: types.SimpleNamespace(value=lambda: 1)
sys.modules["machine"] = machine

const = types.ModuleType("const")
const.PIN_BTN_A = 34
const.PIN_BTN_B = 12
const.COLOR_WHITE = 0xFFFF
sys.modules["const"] = const

lib = types.ModuleType("lib")
sys.modules["lib"] = lib


def _noop(*a, **k):
    return None


class FakeED:
    def __getattr__(self, name):
        return _noop


hardware = types.ModuleType("lib.hardware")
hardware.new_easydisplay = lambda **kw: FakeED()
sys.modules["lib.hardware"] = hardware

wifi_manager = types.ModuleType("lib.wifi_manager")


class WifiManager:
    def turn_on(self):
        return True

    def sync_time(self):
        return True


wifi_manager.WifiManager = WifiManager
sys.modules["lib.wifi_manager"] = wifi_manager

import weather  # noqa: E402

# ---- 测试 1：映射完整性 ----
missing = [c for c in weather.WEATHER_TEXT if c not in weather.ICON_KIND]
assert not missing, f"缺图标类型: {missing}"
print(f"映射完整性 OK（{len(weather.WEATHER_TEXT)} 个 code）")

# ---- 测试 2：星期计算 ----
assert weather.weekday_cn("2026-08-02") == "周日"
assert weather.weekday_cn("2026-08-03") == "周一"
assert weather.weekday_cn("2026-08-04") == "周二"
print("星期计算 OK")

# ---- 测试 3：真实 wttr.in 上海市 + 3 天预报 ----
body = weather.http_get_json("wttr.in", "/shanghai?format=j1")
w = weather.parse_weather(body)
print("上海:", w["city"], w["temp"], w["text"], "预报天数:", len(w["forecast"]))
assert w["city"] == "上海市"
assert len(w["forecast"]) == 3, f"预报应为 3 天: {len(w['forecast'])}"
for f in w["forecast"]:
    assert f["date"] and f["week"] and f["maxtemp"] and f["mintemp"]
    assert f["kind"] in ("sun", "cloud", "overcast", "fog", "rain", "snow", "thunder")
    print(" ", f["date"], f["week"], "最高", f["maxtemp"], "最低", f["mintemp"], f["text"])
for k in ("city", "code", "text", "kind", "temp", "feels", "hum", "wind", "wind_dir", "forecast"):
    assert k in w, f"缺字段 {k}"
print("解析 OK")

# ---- 测试 4：WIND_DIR16 ----
for d in ("N", "E", "S", "W", "NE", "NW", "SE", "SW"):
    assert d in weather.WIND_DIR16
print("风向映射 OK")

print("ALL OK")
