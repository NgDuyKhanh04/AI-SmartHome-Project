"""
config.py
Cấu hình chung cho hệ thống: MQTT broker, topic, MAC thiết bị, số quạt/đèn.
FIXED: Proper topic structure to avoid echo loops
"""

# ------------ MQTT broker ------------
BROKER_HOST = "broker.emqx.io"
BROKER_PORT = 1883

# ------------ Thông tin thiết bị ------------
DEVICE_ID = "ec:64:c9:82:6a:20"

# ===== TOPICS CHUẨN =====
# Device GỬI dữ liệu môi trường lên đây (chỉ SUBSCRIBE)
TOPIC_ENV = "/env_data/"

# App GỬI lệnh điều khiển xuống đây (chỉ PUBLISH)
# Theo terminal: device đang lắng nghe trên /ec:64:c9:82:6a:20/fan/ và /ec:64:c9:82:6a:20/light/
TOPIC_LIGHT_CONTROL = f"/{DEVICE_ID}/light/"
TOPIC_FAN_CONTROL = f"/{DEVICE_ID}/fan/"

# Device phản hồi lại trên cùng topic đó với "type": "response"
# ĐỂ TRÁNH LOOP: chúng ta CHỈ subscribe TOPIC_ENV, KHÔNG subscribe control topics!

# ------------ Số lượng kênh ------------
NUM_LIGHTS = 3
NUM_FANS = 3