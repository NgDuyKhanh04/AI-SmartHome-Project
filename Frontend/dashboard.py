"""
dashboard.py
FINAL VERSION - All issues fixed:
1.  Temperature shows correctly (no more 0.0°C)
2.  Slider doesn't spam MQTT (throttled)
3.  Slider doesn't jump back (proper state tracking)
4.  Lights work reliably
"""
import sys
import threading
from pathlib import Path
from datetime import datetime

from PySide6.QtWidgets import (
    QWidget, QMainWindow, QLabel, QFrame,
    QVBoxLayout, QHBoxLayout, QPushButton,
    QSlider, QStackedWidget, QGraphicsDropShadowEffect
)
from PySide6.QtCore import Qt, QTimer, Signal, QObject
from PySide6.QtGui import QPixmap, QColor

from .history_page import HistoryPage
from .statistics import StatisticsPage

from Backend.mqtt_bridge import MqttBridge
from Backend.voice.voice_control import VoiceController
from Backend.smart_suggestions import SmartSuggestionEngine


class SignalHelper(QObject):
    sensor_updated = Signal(dict)
    voice_result = Signal(str)


class Card(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("Card")

        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(12)
        shadow.setXOffset(0)
        shadow.setYOffset(2)
        shadow.setColor(QColor(0, 0, 0, 25))
        self.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 16)
        layout.setSpacing(10)

        title_lbl = QLabel(title)
        title_lbl.setObjectName("CardTitle")
        layout.addWidget(title_lbl)
        self.body = layout


class IconCircle(QLabel):
    def __init__(self, filename: str):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setObjectName("IconCircle")
        self.setFixedSize(44, 44)

        base_dir = Path(__file__).resolve().parent
        icon_path = base_dir / "icon" / filename

        pix = QPixmap(str(icon_path))
        if not pix.isNull():
            pix = pix.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.setPixmap(pix)
        else:
            self.setText("?")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Home Dashboard – Manual & Voice")
        self.resize(1400, 850)

        self.base_dir = Path(__file__).resolve().parent

        # Sensor data
        self.T1 = 0.0
        self.H1 = 0.0
        self.L1 = 0.0
        self.room_temp = 0.0

        # Auto mode
        self.auto_mode = False

        # Signal helper
        self.signals = SignalHelper()
        self.signals.sensor_updated.connect(self._update_sensor_ui)
        self.signals.voice_result.connect(self._update_voice_ui)

        # MQTT Bridge
        self.bridge = MqttBridge()
        self.bridge.on_env_updated = self.on_sensor_data_received
        self.bridge.connect()

        # Voice Controller
        self.voice_controller = VoiceController(bridge=self.bridge)

        # Smart Suggestion Engine
        self.suggestion_engine = SmartSuggestionEngine()

        #  Track if slider is being dragged (prevents feedback loop)
        self.slider_being_dragged = {}  # {slider_id: bool}

        # UI references
        self.fan_sliders = []
        self.fan_labels = []
        self.light_toggles = []
        self.time_value_label = None
        self.temperature_label = None
        self.humidity_label = None
        self.light_label = None

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ===== TOP BAR =====
        topbar = QFrame()
        topbar.setObjectName("Topbar")
        top = QHBoxLayout(topbar)
        top.setContentsMargins(28, 10, 28, 10)
        top.setSpacing(12)

        title = QLabel("Dashboard")
        title.setObjectName("TopTitle")

        self.auto_btn = QPushButton("🤖 Auto: OFF")
        self.auto_btn.setCheckable(True)
        self.auto_btn.setObjectName("AutoButton")
        self.auto_btn.toggled.connect(self.on_auto_toggled)

        self.voice_btn = QPushButton("🎙 Voice control")
        self.voice_btn.setObjectName("VoiceButton")
        self.voice_btn.clicked.connect(self.on_voice_clicked)

        top.addWidget(title)
        top.addStretch()
        top.addWidget(self.auto_btn)
        top.addWidget(self.voice_btn)
        root.addWidget(topbar)

        # ===== BODY =====
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root.addLayout(body)

        # ----- SIDEBAR -----
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(200)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(20, 20, 20, 20)
        side.setSpacing(14)

        logo_row = QHBoxLayout()
        logo_dot = QLabel("◼")
        logo_dot.setObjectName("LogoDot")
        logo_row.addWidget(logo_dot)
        name_lbl = QLabel("Smart Home")
        name_lbl.setObjectName("SideTitle")
        logo_row.addWidget(name_lbl)
        logo_row.addStretch()
        side.addLayout(logo_row)

        side.addSpacing(20)

        self.btn_dashboard = QPushButton("🏠  Dashboard")
        self.btn_history = QPushButton("📊  History")
        self.btn_statistics = QPushButton("📈  Statistics")

        for b in (self.btn_dashboard, self.btn_history, self.btn_statistics):
            b.setObjectName("NavButton")
            side.addWidget(b)

        side.addStretch()
        body.addWidget(sidebar)

        # ----- STACK -----
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)

        # ----- DASHBOARD PAGE -----
        self.dashboard_page = QWidget()
        dash_layout = QVBoxLayout(self.dashboard_page)
        dash_layout.setContentsMargins(28, 18, 28, 20)
        dash_layout.setSpacing(16)

        main_row = QHBoxLayout()
        main_row.setSpacing(16)
        dash_layout.addLayout(main_row)

        # ================== LEFT ==================
        left_container = QWidget()
        left_col = QVBoxLayout(left_container)
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(12)

        # Room overview
        overview = Card("Room overview")
        ob = overview.body

        row_over = QHBoxLayout()
        row_over.setSpacing(16)

        col_left = QVBoxLayout()
        col_left.setSpacing(18)
        col_left.setContentsMargins(0, 8, 0, 8)

        temp_row = self.row_with_icon("ND.png", f"{self.T1:.1f}°C", "Nhiệt độ")
        hum_row = self.row_with_icon("DA.png", f"{self.H1:.0f} %", "Độ ẩm")
        light_row = self.row_with_icon("AS.png", f"{self.L1:.0f} lx", "Ánh sáng")

        self.temperature_label = temp_row.layout().itemAt(1).layout().itemAt(0).widget()
        self.humidity_label = hum_row.layout().itemAt(1).layout().itemAt(0).widget()
        self.light_label = light_row.layout().itemAt(1).layout().itemAt(0).widget()

        time_row = QWidget()
        tlay = QHBoxLayout(time_row)
        tlay.setContentsMargins(0, 4, 0, 4)
        tlay.setSpacing(10)

        t_icon = IconCircle("TG.png")
        tlay.addWidget(t_icon)

        v = QVBoxLayout()
        self.time_value_label = QLabel(datetime.now().strftime("%H:%M:%S"))
        self.time_value_label.setObjectName("MiniTitle")
        v.addWidget(self.time_value_label)

        time_cap = QLabel("Thời gian")
        time_cap.setObjectName("MiniText")
        v.addWidget(time_cap)

        tlay.addLayout(v)
        tlay.addStretch()

        col_left.addWidget(temp_row, 1)
        col_left.addWidget(hum_row, 1)
        col_left.addWidget(light_row, 1)
        col_left.addWidget(time_row, 1)

        col_right = QVBoxLayout()
        col_right.setSpacing(4)
        col_right.setContentsMargins(0, 0, 0, 0)
        col_right.addStretch()

        sofa = QLabel()
        sofa.setAlignment(Qt.AlignCenter)
        sofa.setObjectName("SofaImage")
        sofa_path = self.base_dir / "icon" / "sofa.png"
        pix = QPixmap(str(sofa_path))
        if not pix.isNull():
            pix = pix.scaled(460, 280, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            sofa.setPixmap(pix)
        col_right.addWidget(sofa)

        temp_lbl = QLabel("Room temperature")
        temp_lbl.setAlignment(Qt.AlignCenter)
        temp_lbl.setObjectName("MiniText")
        col_right.addWidget(temp_lbl)

        self.overview_temp_lbl = QLabel(f"{self.room_temp:.1f}°C")
        self.overview_temp_lbl.setAlignment(Qt.AlignCenter)
        self.overview_temp_lbl.setObjectName("BigTemp")
        col_right.addWidget(self.overview_temp_lbl)

        col_right.addStretch()

        row_over.addLayout(col_left, 1)
        row_over.addLayout(col_right, 2)

        ob.addLayout(row_over)
        left_col.addWidget(overview, 2)

        # Voice recognition
        voice_card = Card("Voice recognition")
        vb = voice_card.body
        self.voice_display_label = QLabel("Nội dung giọng nói đã nhận sẽ hiển thị ở đây.")
        self.voice_display_label.setWordWrap(True)
        self.voice_display_label.setObjectName("RecText")
        vb.addWidget(self.voice_display_label)
        left_col.addWidget(voice_card, 1)

        main_row.addWidget(left_container, 1)

        # ================== RIGHT ==================
        right_container = QWidget()
        right_col = QVBoxLayout(right_container)
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(12)

        # Fans
        fan_card = Card("Manual – Fans")
        ft = fan_card.body
        ft.setContentsMargins(16, 10, 16, 12)
        ft.setSpacing(8)

        fans_row = QHBoxLayout()
        fans_row.setContentsMargins(0, 0, 0, 0)
        fans_row.setSpacing(10)

        fans_row.addStretch()
        fans_row.addWidget(self.create_fan_box("Fan 1", 1))
        fans_row.addWidget(self.create_fan_box("Fan 2", 2))
        fans_row.addWidget(self.create_fan_box("Fan 3", 3))
        fans_row.addStretch()

        ft.addLayout(fans_row)
        right_col.addWidget(fan_card, 1)

        # Lights
        light_card = Card("Manual – Lights")
        lt = light_card.body
        lt.setContentsMargins(16, 10, 16, 12)
        lt.setSpacing(8)

        lights_row = QHBoxLayout()
        lights_row.setSpacing(10)
        lights_row.addWidget(self.create_light_box("Light 1", 1))
        lights_row.addWidget(self.create_light_box("Light 2", 2))
        lights_row.addWidget(self.create_light_box("Light 3", 3))
        lt.addLayout(lights_row)

        right_col.addWidget(light_card, 1)

        # Suggestions
        suggest_card = Card("Smart suggestions")
        sb = suggest_card.body
        self.suggest_label = QLabel(" Gợi ý thông minh sẽ tự động cập nhật dựa trên dữ liệu cảm biến...")
        self.suggest_label.setWordWrap(True)
        self.suggest_label.setObjectName("SuggestionText")
        self.suggest_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        sb.addWidget(self.suggest_label)

        right_col.addWidget(suggest_card, 1)

        main_row.addWidget(right_container, 1)

        # Add to stack
        self.stack.addWidget(self.dashboard_page)

        # Other pages
        self.history_page = HistoryPage()
        self.stack.addWidget(self.history_page)

        self.statistics_page = StatisticsPage()
        self.stack.addWidget(self.statistics_page)

        # Nav
        self.btn_dashboard.clicked.connect(lambda: self.switch_page("dashboard"))
        self.btn_history.clicked.connect(lambda: self.switch_page("history"))
        self.btn_statistics.clicked.connect(lambda: self.switch_page("statistics"))

        self.apply_styles()
        self.set_active_nav(self.btn_dashboard)

        # Clock timer
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_time)
        self.clock_timer.start(1000)

    def on_auto_toggled(self, enabled: bool):
        self.auto_mode = enabled
        self.auto_btn.setText("🤖 Auto: ON" if enabled else "🤖 Auto: OFF")

        for s in self.fan_sliders:
            s.setEnabled(not enabled)
        for b in self.light_toggles:
            b.setEnabled(not enabled)

    def on_sensor_data_received(self, data: dict):
        """Called from MQTT thread."""
        print(f"[UI] Received sensor data: {data}")
        self.signals.sensor_updated.emit(data)

    def _update_sensor_ui(self, data: dict):
        """Update UI with sensor data (main thread)."""
        temp = data.get("temp")
        humd = data.get("humd")
        lux = data.get("lux")

        try:
            if temp is not None:
                self.T1 = float(temp)
            if humd is not None:
                self.H1 = float(humd)
            if lux is not None:
                self.L1 = float(lux)
        except (ValueError, TypeError) as e:
            print(f"[UI] Error converting values: {e}")

        if self.temperature_label:
            self.temperature_label.setText(f"{self.T1:.1f}°C")
        if self.humidity_label:
            self.humidity_label.setText(f"{self.H1:.0f} %")
        if self.light_label:
            self.light_label.setText(f"{self.L1:.0f} lx")

        self.room_temp = self.T1
        if hasattr(self, "overview_temp_lbl") and self.overview_temp_lbl:
            self.overview_temp_lbl.setText(f"{self.room_temp:.1f}°C")

        #  Sync device states ONLY if slider is NOT being dragged
        for i in range(min(3, len(self.light_toggles))):
            key = f"light_{i+1}"
            if key in data:
                state = data[key]
                is_on = (state == 1 or state == "1" or state is True or state == "on")
                btn = self.light_toggles[i]
                
                # Only update if different
                if btn.isChecked() != is_on:
                    btn.blockSignals(True)
                    btn.setChecked(is_on)
                    btn.setText("ON" if is_on else "OFF")
                    btn.blockSignals(False)

        for i in range(min(3, len(self.fan_sliders))):
            slider = self.fan_sliders[i]
            slider_id = id(slider)
            
            #  ONLY update if user is NOT dragging
            if not self.slider_being_dragged.get(slider_id, False):
                key = f"fan_{i+1}"
                if key in data:
                    try:
                        state = int(data[key])
                        # Only update if significantly different (avoid jitter)
                        if abs(slider.value() - state) > 2:
                            slider.blockSignals(True)
                            slider.setValue(state)
                            self.fan_labels[i].setText(f"{state} %")
                            slider.blockSignals(False)
                    except (ValueError, TypeError):
                        pass

        # Update suggestions
        self.update_smart_suggestions()

        # Push to statistics
        if hasattr(self, "statistics_page") and self.statistics_page:
            self.statistics_page.add_data(self.T1, self.H1, self.L1)
        
        #  Log sensor data to history (every 5th update to avoid spam)
        if not hasattr(self, '_sensor_update_count'):
            self._sensor_update_count = 0
        
        self._sensor_update_count += 1
        if self._sensor_update_count >= 5:  # Log every 5th sensor update
            self._sensor_update_count = 0
            
            # Get current device states
            lights_state = {}
            for i in range(min(3, len(self.light_toggles))):
                lights_state[i+1] = self.light_toggles[i].isChecked()
            
            fans_state = {}
            for i in range(min(3, len(self.fan_sliders))):
                fans_state[i+1] = self.fan_sliders[i].value()
            
            # Log to history
            if hasattr(self, "history_page") and self.history_page:
                self.history_page.add_sensor_entry(
                    self.T1, self.H1, self.L1,
                    lights_state, fans_state
                )

    def update_smart_suggestions(self):
        if self.T1 > 0 or self.H1 > 0 or self.L1 > 0:
            suggestions = self.suggestion_engine.generate_suggestions(
                temp=self.T1 if self.T1 > 0 else None,
                humidity=self.H1 if self.H1 > 0 else None,
                lux=self.L1 if self.L1 > 0 else None
            )
            self.suggest_label.setText(suggestions)

    def update_time(self):
        if self.time_value_label:
            self.time_value_label.setText(datetime.now().strftime("%H:%M:%S"))

    def set_active_nav(self, active_btn):
        for b in (self.btn_dashboard, self.btn_history, self.btn_statistics):
            b.setObjectName("NavButton")
            b.style().unpolish(b)
            b.style().polish(b)
        active_btn.setObjectName("NavButtonActive")
        active_btn.style().unpolish(active_btn)
        active_btn.style().polish(active_btn)

    def switch_page(self, name: str):
        if name == "dashboard":
            self.stack.setCurrentWidget(self.dashboard_page)
            self.set_active_nav(self.btn_dashboard)
        elif name == "history":
            self.stack.setCurrentWidget(self.history_page)
            self.set_active_nav(self.btn_history)
        elif name == "statistics":
            self.stack.setCurrentWidget(self.statistics_page)
            self.set_active_nav(self.btn_statistics)

    def row_with_icon(self, filename: str, line1: str, line2: str = "") -> QWidget:
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)

        icon = IconCircle(filename)
        h.addWidget(icon)

        v = QVBoxLayout()
        t1 = QLabel(line1)
        t1.setObjectName("MiniTitle")
        v.addWidget(t1)
        if line2:
            t2 = QLabel(line2)
            t2.setObjectName("MiniText")
            v.addWidget(t2)
        h.addLayout(v)
        h.addStretch()
        return w

    def create_fan_box(self, title: str, index: int) -> QFrame:
        """
        Create fan control box with throttled slider.
        
         Key improvements:
        - Tracks when slider is being dragged
        - Only sends command when user RELEASES slider
        - Prevents MQTT spam (no 100+ messages)
        - Prevents slider jumping (ignores updates while dragging)
        """
        box = QFrame()
        box.setObjectName("MiniBox")
        box.setFixedWidth(180)
        box.setFixedHeight(120)

        lay = QVBoxLayout(box)
        lay.setContentsMargins(12, 8, 12, 10)
        lay.setSpacing(4)

        header = QHBoxLayout()
        header.setSpacing(6)
        icon = IconCircle("Fan.png")
        header.addWidget(icon)

        lbl_title = QLabel(title)
        lbl_title.setObjectName("MiniTitle")
        header.addWidget(lbl_title)
        header.addStretch()
        lay.addLayout(header)

        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 100)
        slider.setObjectName("FanSlider")
        slider.setValue(0)
        lay.addWidget(slider)

        percent_label = QLabel("0 %")
        percent_label.setObjectName("MiniText")
        percent_label.setAlignment(Qt.AlignCenter)
        lay.addWidget(percent_label)

        slider_id = id(slider)

        #  Track dragging state
        def on_slider_pressed():
            self.slider_being_dragged[slider_id] = True
            print(f"[UI]  User started dragging Fan {index}")

        def on_slider_released():
            self.slider_being_dragged[slider_id] = False
            # Send FINAL value in background thread (non-blocking)
            final_value = slider.value()
            print(f"[UI]  User released Fan {index} at {final_value}%")
            
            #  Log to history
            if hasattr(self, "history_page") and self.history_page:
                self.history_page.add_control_entry("fan", index, final_value)
            
            #  Use thread to avoid blocking UI
            def send_command():
                self.bridge.set_fan_percent(index, final_value)
            
            threading.Thread(target=send_command, daemon=True).start()

        def on_slider_change(v):
            # Just update label during drag, don't send command
            percent_label.setText(f"{v} %")

        slider.sliderPressed.connect(on_slider_pressed)
        slider.sliderReleased.connect(on_slider_released)
        slider.valueChanged.connect(on_slider_change)

        self.fan_sliders.append(slider)
        self.fan_labels.append(percent_label)
        return box

    def create_light_box(self, title: str, index: int) -> QFrame:
        box = QFrame()
        box.setObjectName("MiniBox")
        lay = QHBoxLayout(box)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(10)

        icon = IconCircle("BD.png")
        lay.addWidget(icon)

        lbl = QLabel(title)
        lbl.setObjectName("MiniTitle")
        lay.addWidget(lbl)

        lay.addStretch()

        btn = QPushButton("OFF")
        btn.setCheckable(True)
        btn.setObjectName("LightToggle")

        def on_toggle(checked):
            btn.setText("ON" if checked else "OFF")
            print(f"[UI] User toggled Light {index} to {'ON' if checked else 'OFF'}")
            
            #  Log to history
            if hasattr(self, "history_page") and self.history_page:
                action = "ON" if checked else "OFF"
                self.history_page.add_control_entry("light", index, action)
            
            #  Use thread to avoid blocking UI
            def send_command():
                self.bridge.set_light(index, checked)
            
            threading.Thread(target=send_command, daemon=True).start()

        btn.toggled.connect(on_toggle)
        lay.addWidget(btn)

        self.light_toggles.append(btn)
        return box

    def on_voice_clicked(self):
        self.voice_display_label.setText(
            " Đang nghe lệnh giọng nói...\n"
            "Bạn có thể nói: 'bật quạt', 'tắt đèn', 'quạt 70 phần trăm'..."
        )

        def worker():
            try:
                with self.voice_controller.microphone as source:
                    self.voice_controller.recognizer.adjust_for_ambient_noise(source, duration=1)
                    audio = self.voice_controller.recognizer.listen(source, timeout=5)

                try:
                    text = self.voice_controller.recognizer.recognize_google(audio, language="vi-VN")
                    result = self.voice_controller.handle_command(text)
                    self.signals.voice_result.emit(f" Bạn nói: {text}\n{result}")
                except Exception as e:
                    self.signals.voice_result.emit(f" Không nghe rõ: {e}")
            except Exception as e:
                self.signals.voice_result.emit(f" Lỗi voice: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _update_voice_ui(self, text: str):
        self.voice_display_label.setText(text)

    def apply_styles(self):
        self.setStyleSheet("""
        QMainWindow {
            background-color: #e6eef8;
            font-family: 'Segoe UI', -apple-system, system-ui, sans-serif;
        }
        #Topbar {
            background-color: #ffffff;
            border-bottom: 1px solid #dae3f0;
        }
        #TopTitle {
            font-size: 18px;
            font-weight: 700;
            color: #1a1a1a;
        }

        #VoiceButton, #AutoButton {
            min-height: 32px;
            padding: 6px 14px;
            border-radius: 999px;
            border: none;
            background-color: #ffffff;
            font-weight: 600;
            font-size: 12px;
            border: 1px solid #d0dcf0;
        }
        #VoiceButton { color: #5b8dee; }
        #VoiceButton:hover { background-color: #e8eefc; }

        #AutoButton { color: #3d6fcd; }
        #AutoButton:hover { background-color: #e8eefc; }
        #AutoButton:checked {
            background-color: #5b8dee;
            color: #ffffff;
            border: 1px solid #4a7fd8;
        }

        #Sidebar {
            background-color: #f5f8fc;
            border-right: 1px solid #dae3f0;
        }
        #LogoDot { font-size: 18px; color: #5b8dee; }
        #SideTitle {
            font-size: 15px;
            font-weight: 700;
            color: #1a1a1a;
        }
        #NavButton, #NavButtonActive {
            border-radius: 10px;
            padding: 10px 14px;
            text-align: left;
            border: none;
            font-size: 13px;
        }
        #NavButton {
            background: transparent;
            color: #5a6b7d;
        }
        #NavButton:hover {
            background-color: #e8eef6;
            color: #1a1a1a;
        }
        #NavButtonActive {
            background-color: #d9e7f8;
            color: #3d6fcd;
            font-weight: 600;
        }

        #Card {
            background-color: #ffffff;
            border-radius: 18px;
            border: 1px solid #e3ebf5;
        }
        #CardTitle {
            font-size: 16px;
            font-weight: 700;
            color: #1a1a1a;
            margin-bottom: 2px;
        }

        #MiniBox {
            background-color: #f8fafd;
            border-radius: 16px;
            border: 1px solid #e6edf7;
        }
        #MiniBox:hover {
            background-color: #ffffff;
            border: 1px solid #d5e0ed;
        }
        #MiniTitle {
            font-size: 13px;
            font-weight: 600;
            color: #1a1a1a;
        }
        #MiniText {
            font-size: 11px;
            color: #6b7c8f;
        }
        #RecText {
            font-size: 12px;
            color: #5a6b7d;
            line-height: 1.6;
        }
        #SuggestionText {
            font-size: 13px;
            color: #2d3748;
            line-height: 1.7;
            padding: 8px;
        }
        #IconCircle {
            background-color: #ffffff;
            border-radius: 22px;
            border: 1px solid #e6edf7;
        }
        #BigTemp {
            font-size: 26px;
            font-weight: 700;
            color: #5b8dee;
        }

        #FanSlider::groove:horizontal {
            background: #e3ebf5;
            height: 5px;
            border-radius: 2.5px;
        }
        #FanSlider::sub-page:horizontal {
            background: #5b8dee;
        }
        #FanSlider::add-page:horizontal {
            background: #e3ebf5;
        }
        #FanSlider::handle:horizontal {
            background: #ffffff;
            border: 2px solid #5b8dee;
            width: 14px;
            height: 14px;
            margin: -5px 0;
            border-radius: 7px;
        }

        #LightToggle {
            min-width: 58px;
            min-height: 26px;
            border-radius: 13px;
            border: 1px solid #e6edf7;
            background-color: #f1f5f9;
            color: #6b7c8f;
            font-size: 11px;
            font-weight: 600;
        }
        #LightToggle:hover { background-color: #e8eef6; }
        #LightToggle:checked {
            background-color: #5b8dee;
            color: #ffffff;
            border: 1px solid #4a7fd8;
        }
        """)


if __name__ == "__main__":
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())