"""
device_protocol.py
Đóng gói JSON điều khiển theo format mà firmware yêu cầu.

Đèn: chỉ BẬT / TẮT.
Quạt: chạy 0–100% (fan_speed là %).
"""

from Backend.config import DEVICE_ID


def build_led_cmd(index: int, on: bool) -> dict:
    """
    Tạo JSON điều khiển LED index (1..3).

    Ví dụ:
    {
      "device_id": "ec:64:c9:82:6a:20",
      "device_type": "led_1",
      "status": [
        {"property": "on_off", "value": "on"}
      ]
    }
    """
    return {
        "index": index,
        "status": [
            {
                "property": "on_off",
                "value": 1 if on else 0
            }
        ],
        "type": "request"
    }


def build_fan_cmd(
    index: int,
    on: bool,
    power: int | None = None,   # phần trăm 0–100, None = giữ nguyên
    mode: str = "auto"
) -> dict:
    """
    Tạo JSON điều khiển FAN index (1..3).

    Ví dụ:
    {
      "device_id": "ec:64:c9:82:6a:20",
      "device_type": "fan_1",
      "status": [
        {"property": "on_off", "value": "on"},
        {"property": "mode", "value": "auto"},
        {"property": "fan_speed", "value": 70}
      ]
    }
    """
    status = [
        {
            "property": "on_off",
            "value": "0" if on else "1"
        },
        {
            "property": "mode",
            "value": mode
        },
    ]

    if power is not None:
        # ép về 0–100
        power = max(0, min(100, int(power)))
        status.append(
            {
                "property": "fan_speed",
                "value": power
            }
        )

    return {
        "index": index,
        "status": [
            {
                "property": "on_off",
                "value": power
            }
        ],
        "type": "request",            
    }
