

from typing import Optional


class SmartSuggestionEngine:
   
    def __init__(self):
        # Ngưỡng thoải mái
        self.TEMP_COMFORTABLE_MIN = 22.0  # °C
        self.TEMP_COMFORTABLE_MAX = 26.0  # °C
        self.TEMP_HOT = 28.0              # °C
        self.TEMP_VERY_HOT = 30.0         # °C
        self.TEMP_COLD = 20.0             # °C
        
        self.HUMIDITY_COMFORTABLE_MIN = 40.0  # %
        self.HUMIDITY_COMFORTABLE_MAX = 60.0  # %
        self.HUMIDITY_HIGH = 70.0             # %
        self.HUMIDITY_VERY_HIGH = 80.0        # %
        self.HUMIDITY_LOW = 30.0              # %
        
        self.LIGHT_DARK = 50.0        # lux - tối
        self.LIGHT_DIM = 200.0        # lux - mờ
        self.LIGHT_BRIGHT = 500.0     # lux - sáng
        self.LIGHT_VERY_BRIGHT = 1000.0  # lux - rất sáng
        
        # Trạng thái thiết bị hiện tại
        self.current_fan_speeds = [0, 0, 0]  # fan 1, 2, 3
        self.current_lights = [False, False, False]  # light 1, 2, 3
    
    def update_device_states(self, fan_speeds: list, lights: list):
        """Cập nhật trạng thái thiết bị hiện tại."""
        self.current_fan_speeds = fan_speeds[:3]
        self.current_lights = lights[:3]
    
    def analyze_temperature(self, temp: float) -> dict:
        """Phân tích nhiệt độ và đưa ra gợi ý."""
        if temp >= self.TEMP_VERY_HOT:
            return {
                "status": "very_hot",
                "icon": "🔥",
                "message": f"Nhiệt độ rất nóng ({temp:.1f}°C)",
                "suggestion": "Bật quạt ở mức tối đa (80-100%) và đóng cửa sổ",
                "fan_recommendation": 90,
                "priority": "high"
            }
        elif temp >= self.TEMP_HOT:
            return {
                "status": "hot",
                "icon": "🌡️",
                "message": f"Nhiệt độ hơi nóng ({temp:.1f}°C)",
                "suggestion": "Bật quạt ở mức 60-80% để làm mát",
                "fan_recommendation": 70,
                "priority": "medium"
            }
        elif temp >= self.TEMP_COMFORTABLE_MAX:
            return {
                "status": "warm",
                "icon": "☀️",
                "message": f"Nhiệt độ ấm ({temp:.1f}°C)",
                "suggestion": "Có thể bật quạt nhẹ 40-60% nếu cảm thấy nóng",
                "fan_recommendation": 50,
                "priority": "low"
            }
        elif temp >= self.TEMP_COMFORTABLE_MIN:
            return {
                "status": "comfortable",
                "icon": "✅",
                "message": f"Nhiệt độ thoải mái ({temp:.1f}°C)",
                "suggestion": "Nhiệt độ lý tưởng, không cần điều chỉnh",
                "fan_recommendation": 0,
                "priority": "none"
            }
        elif temp >= self.TEMP_COLD:
            return {
                "status": "cool",
                "icon": "🌤️",
                "message": f"Nhiệt độ mát ({temp:.1f}°C)",
                "suggestion": "Tắt quạt và có thể đóng cửa sổ",
                "fan_recommendation": 0,
                "priority": "low"
            }
        else:
            return {
                "status": "cold",
                "icon": "❄️",
                "message": f"Nhiệt độ lạnh ({temp:.1f}°C)",
                "suggestion": "Tắt hết quạt và đóng kín cửa sổ",
                "fan_recommendation": 0,
                "priority": "medium"
            }
    
    def analyze_humidity(self, humidity: float) -> dict:
        """Phân tích độ ẩm và đưa ra gợi ý."""
        if humidity >= self.HUMIDITY_VERY_HIGH:
            return {
                "status": "very_humid",
                "icon": "💧",
                "message": f"Độ ẩm rất cao ({humidity:.0f}%)",
                "suggestion": "Bật quạt để thông gió, mở cửa sổ nếu ngoài trời khô hơn",
                "priority": "high"
            }
        elif humidity >= self.HUMIDITY_HIGH:
            return {
                "status": "humid",
                "icon": "💦",
                "message": f"Độ ẩm cao ({humidity:.0f}%)",
                "suggestion": "Nên bật quạt để không khí lưu thông",
                "priority": "medium"
            }
        elif humidity >= self.HUMIDITY_COMFORTABLE_MIN:
            return {
                "status": "comfortable",
                "icon": "✅",
                "message": f"Độ ẩm thoải mái ({humidity:.0f}%)",
                "suggestion": "Độ ẩm lý tưởng cho sức khỏe",
                "priority": "none"
            }
        elif humidity >= self.HUMIDITY_LOW:
            return {
                "status": "dry",
                "icon": "🌵",
                "message": f"Độ ẩm thấp ({humidity:.0f}%)",
                "suggestion": "Không khí hơi khô, có thể đặt chậu nước hoặc dùng máy phun sương",
                "priority": "low"
            }
        else:
            return {
                "status": "very_dry",
                "icon": "🏜️",
                "message": f"Độ ẩm rất thấp ({humidity:.0f}%)",
                "suggestion": "Không khí rất khô, nên dùng máy tạo ẩm",
                "priority": "medium"
            }
    
    def analyze_light(self, lux: float) -> dict:
        """Phân tích ánh sáng và đưa ra gợi ý."""
        if lux >= self.LIGHT_VERY_BRIGHT:
            return {
                "status": "very_bright",
                "icon": "☀️",
                "message": f"Rất sáng ({lux:.0f} lux)",
                "suggestion": "Có thể tắt đèn để tiết kiệm điện",
                "light_recommendation": False,
                "priority": "medium"
            }
        elif lux >= self.LIGHT_BRIGHT:
            return {
                "status": "bright",
                "icon": "🔆",
                "message": f"Sáng ({lux:.0f} lux)",
                "suggestion": "Đủ sáng, không cần bật đèn",
                "light_recommendation": False,
                "priority": "low"
            }
        elif lux >= self.LIGHT_DIM:
            return {
                "status": "dim",
                "icon": "🌤️",
                "message": f"Hơi tối ({lux:.0f} lux)",
                "suggestion": "Nên bật đèn để đọc sách hoặc làm việc",
                "light_recommendation": True,
                "priority": "low"
            }
        elif lux >= self.LIGHT_DARK:
            return {
                "status": "dark",
                "icon": "🌙",
                "message": f"Tối ({lux:.0f} lux)",
                "suggestion": "Nên bật đèn để tránh mỏi mắt",
                "light_recommendation": True,
                "priority": "medium"
            }
        else:
            return {
                "status": "very_dark",
                "icon": "🌑",
                "message": f"Rất tối ({lux:.0f} lux)",
                "suggestion": "Bật đèn ngay để đảm bảo an toàn",
                "light_recommendation": True,
                "priority": "high"
            }
    
    def generate_suggestions(
        self,
        temp: Optional[float] = None,
        humidity: Optional[float] = None,
        lux: Optional[float] = None
    ) -> str:
        """
        Tạo gợi ý tổng hợp dựa trên tất cả dữ liệu cảm biến.
        
        Returns:
            str: Gợi ý dạng text để hiển thị trong UI
        """
        suggestions = []
        
        # Phân tích nhiệt độ
        if temp is not None:
            temp_analysis = self.analyze_temperature(temp)
            if temp_analysis["priority"] != "none":
                suggestions.append({
                    "text": f"{temp_analysis['icon']} {temp_analysis['message']}: {temp_analysis['suggestion']}",
                    "priority": temp_analysis["priority"]
                })
        
        # Phân tích độ ẩm
        if humidity is not None:
            humidity_analysis = self.analyze_humidity(humidity)
            if humidity_analysis["priority"] != "none":
                suggestions.append({
                    "text": f"{humidity_analysis['icon']} {humidity_analysis['message']}: {humidity_analysis['suggestion']}",
                    "priority": humidity_analysis["priority"]
                })
        
        # Phân tích ánh sáng
        if lux is not None:
            light_analysis = self.analyze_light(lux)
            if light_analysis["priority"] != "none":
                suggestions.append({
                    "text": f"{light_analysis['icon']} {light_analysis['message']}: {light_analysis['suggestion']}",
                    "priority": light_analysis["priority"]
                })
        
        # Sắp xếp theo độ ưu tiên
        priority_order = {"high": 0, "medium": 1, "low": 2}
        suggestions.sort(key=lambda x: priority_order.get(x["priority"], 3))
        
        # Tạo output text
        if not suggestions:
            return " Môi trường hiện tại rất tốt!\n\nNhiệt độ, độ ẩm và ánh sáng đều ở mức lý tưởng. Không cần điều chỉnh gì thêm."
        
        output = " Gợi ý thông minh:\n\n"
        for i, sugg in enumerate(suggestions, 1):
            output += f"{i}. {sugg['text']}\n\n"
        
        return output.strip()
    
    def get_quick_actions(
        self,
        temp: Optional[float] = None,
        humidity: Optional[float] = None,
        lux: Optional[float] = None
    ) -> dict:
        """
        Tạo các hành động nhanh dựa trên phân tích.
        
        Returns:
            dict: {
                "fan_speed": int (0-100),
                "lights_on": bool,
                "reason": str
            }
        """
        actions = {
            "fan_speed": None,
            "lights_on": None,
            "reasons": []
        }
        
        # Quyết định tốc độ quạt dựa trên nhiệt độ
        if temp is not None:
            temp_analysis = self.analyze_temperature(temp)
            if temp_analysis["fan_recommendation"] > 0:
                actions["fan_speed"] = temp_analysis["fan_recommendation"]
                actions["reasons"].append(f"Quạt {temp_analysis['fan_recommendation']}% do nhiệt độ {temp:.1f}°C")
            elif temp < self.TEMP_COMFORTABLE_MIN:
                actions["fan_speed"] = 0
                actions["reasons"].append(f"Tắt quạt do nhiệt độ thấp ({temp:.1f}°C)")
        
        # Quyết định đèn dựa trên ánh sáng
        if lux is not None:
            light_analysis = self.analyze_light(lux)
            if light_analysis.get("light_recommendation") is not None:
                actions["lights_on"] = light_analysis["light_recommendation"]
                if light_analysis["light_recommendation"]:
                    actions["reasons"].append(f"Bật đèn do ánh sáng yếu ({lux:.0f} lux)")
                else:
                    actions["reasons"].append(f"Tắt đèn do đủ sáng ({lux:.0f} lux)")
        
        return actions


# Test module
if __name__ == "__main__":
    engine = SmartSuggestionEngine()
    
    # Test case 1: Nóng và tối
    print("=== Test 1: Nóng và tối ===")
    suggestions = engine.generate_suggestions(temp=29.5, humidity=65, lux=45)
    print(suggestions)
    print()
    
    actions = engine.get_quick_actions(temp=29.5, humidity=65, lux=45)
    print("Quick actions:", actions)
    print()
    
    # Test case 2: Thoải mái
    print("=== Test 2: Thoải mái ===")
    suggestions = engine.generate_suggestions(temp=24.0, humidity=50, lux=350)
    print(suggestions)
    print()
    
    # Test case 3: Lạnh và ẩm
    print("=== Test 3: Lạnh và ẩm ===")
    suggestions = engine.generate_suggestions(temp=19.0, humidity=75, lux=250)
    print(suggestions)
    print()