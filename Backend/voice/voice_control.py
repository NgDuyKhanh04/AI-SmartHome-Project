
import re

import speech_recognition as sr

from Backend.mqtt_bridge import MqttBridge

COMMAND_PATTERNS: dict[str, list[str]] = {
    "turn_on_lights": [
        "bật đèn lên", "mở đèn lên", "đèn sáng lên", "bật đèn", "mở đèn",
        "tối quá", "không thấy gì cả", "khó nhìn quá",
        "thêm chút ánh sáng", "cần sáng hơn", "sáng lên chút",
        "bật nó", "tắt đèn", 
    ],
    "turn_off_lights": [
        "tắt đèn đi", "tắt đèn", "đóng đèn lại", "đèn tắt đi",
        "chói mắt quá", "sáng quá", "tiết kiệm điện đi",
        "tắt hết đèn", "tắt tất cả đèn",
    ],
    "turn_on_fan": [
        "bật quạt lên", "mở quạt lên", "quạt chạy đi", "bật quạt", "mở quạt",
        "nóng quá", "oi quá", "quạt lên đi", "bật quạt chạy",
        "bật tất cả quạt", "mở tất cả quạt",
    ],
    "turn_off_fan": [
        "tắt quạt đi", "tắt quạt", "đóng quạt lại", "quạt dừng lại",
        "lạnh quá", "đừng quạt nữa", "tắt tất cả quạt",
    ],
    "set_fan_power": [
        "chỉnh quạt", "tốc độ quạt", "quạt số", "quạt mức",
        "quạt 30", "quạt 50", "quạt 70", "quạt 100",
        "cho quạt", "để quạt", "chạy quạt", "phần trăm",
    ],
}

EXIT_PATTERNS = ["thoát", "thoat", "dừng", "dung", "stop", "exit"]


# --------- Hỗ trợ xử lý text ---------

def normalize_text(text: str) -> str:
    return text.lower().strip()


def detect_intent(text: str) -> str | None:
    """
    Trả về tên intent nếu text chứa bất kỳ mẫu nào trong COMMAND_PATTERNS.
    """
    t = normalize_text(text)
    
    # Check for specific patterns first (most specific to least specific)
    # Check turn_off_lights before turn_on_lights to avoid confusion
    if any(p in t for p in COMMAND_PATTERNS["turn_off_lights"]):
        return "turn_off_lights"
    
    if any(p in t for p in COMMAND_PATTERNS["turn_on_lights"]):
        return "turn_on_lights"
    
    if any(p in t for p in COMMAND_PATTERNS["turn_off_fan"]):
        return "turn_off_fan"
    
    if any(p in t for p in COMMAND_PATTERNS["turn_on_fan"]):
        return "turn_on_fan"
    
    # Check set_fan_power last as it's more general
    if any(p in t for p in COMMAND_PATTERNS["set_fan_power"]):
        return "set_fan_power"
    
    return None


def extract_percent(text: str) -> int | None:
    """
    Lấy ra phần trăm từ câu lệnh: 'quạt 70', 'cho quạt 50 phần trăm', v.v.
    Trả về số nguyên 0–100 hoặc None nếu không có.
    """
    t = normalize_text(text)

    # tìm số 0–100
    m = re.search(r"\b([0-9]{1,3})\b", t)
    if not m:
        return None

    value = int(m.group(1))
    if 0 <= value <= 100:
        return value
    return None


# --------- Lớp điều khiển bằng giọng nói ---------

class VoiceController:
    def __init__(self, bridge: MqttBridge = None):
        """
        Initialize VoiceController with an optional existing bridge.
        If no bridge is provided, create a new one.
        """
        if bridge is None:
            self.bridge = MqttBridge()
            self.bridge.connect()
            self._owns_bridge = True
        else:
            self.bridge = bridge
            self._owns_bridge = False

        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone()

    def handle_command(self, text: str) -> str:
        """
        Handle voice command and return result message.
        Returns a string describing what action was taken.
        """
        t = normalize_text(text)
        print(f"[VOICE] Bạn nói: {t}")

        # Lệnh thoát
        if any(p in t for p in EXIT_PATTERNS):
            return "Đã dừng điều khiển giọng nói"

        intent = detect_intent(t)
        if not intent:
            return " Không hiểu lệnh. Thử: 'bật đèn', 'tắt quạt', 'quạt 70%'"

        # ---------- ÁNH XẠ INTENT → HÀNH ĐỘNG ----------

        if intent == "turn_on_lights":
            self.bridge.set_all_lights(True)
            print("[VOICE] → BẬT tất cả đèn.")
            return " Đã BẬT tất cả đèn"

        elif intent == "turn_off_lights":
            self.bridge.set_all_lights(False)
            print("[VOICE] → TẮT tất cả đèn.")
            return " Đã TẮT tất cả đèn"

        elif intent == "turn_on_fan":
            # bật tất cả quạt ở mức 60%
            self.bridge.turn_all_fans_on(percent=60)
            print("[VOICE] → BẬT tất cả quạt 60%.")
            return " Đã BẬT tất cả quạt ở mức 60%"

        elif intent == "turn_off_fan":
            self.bridge.turn_all_fans_off()
            print("[VOICE] → TẮT tất cả quạt.")
            return " Đã TẮT tất cả quạt"

        elif intent == "set_fan_power":
            percent = extract_percent(t)
            if percent is None:
                return " Không nghe rõ phần trăm. Thử: 'quạt 70 phần trăm'"

            self.bridge.set_all_fans_percent(percent)
            print(f"[VOICE] → Đặt tốc độ quạt = {percent}%.")
            return f" Đã đặt tốc độ quạt = {percent}%"

        else:
            return f" Có intent '{intent}' nhưng chưa xử lý"

    def run(self):
        """
        Vòng lặp nghe giọng nói.
        Nói 'thoát' / 'dừng' / 'stop' để dừng.
        """
        with self.microphone as source:
            print("Đang cân chỉnh tiếng ồn môi trường...")
            self.recognizer.adjust_for_ambient_noise(source, duration=1)

        print("Bắt đầu nghe lệnh giọng nói...")

        while True:
            try:
                with self.microphone as source:
                    print("\nNói đi...")
                    audio = self.recognizer.listen(source)

                try:
                    text = self.recognizer.recognize_google(audio, language="vi-VN")
                except sr.UnknownValueError:
                    print("[VOICE] Không nghe rõ, bạn nói lại nhé.")
                    continue
                except sr.RequestError as e:
                    print("[VOICE] Lỗi dịch vụ nhận dạng:", e)
                    continue

                result = self.handle_command(text)
                print(result)

            except KeyboardInterrupt:
                print("\n[VOICE] Dừng điều khiển bằng giọng nói.")
                break


def run_voice_command(bridge: MqttBridge = None):
    """
    Hàm cho GUI gọi: tạo VoiceController và bắt đầu nghe giọng nói.
    Accepts an optional bridge instance to share with GUI.
    """
    vc = VoiceController(bridge=bridge)
    vc.run()


# Chạy trực tiếp: python -m Backend.voice.voice_control
if __name__ == "__main__":
    vc = VoiceController()
    vc.run()