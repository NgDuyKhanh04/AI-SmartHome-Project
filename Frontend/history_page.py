"""
history_page.py
Enhanced History Page with:
- Sensor data tracking (temp, humidity, lux)
- Device control logs (fans, lights)
- Date/time filtering
- Export to CSV
"""

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QDateEdit,
    QFrame, QGraphicsDropShadowEffect, QComboBox, QLineEdit,
    QMessageBox
)
from PySide6.QtCore import Qt, QDate, QDateTime
from PySide6.QtGui import QColor
from datetime import datetime
import json
from pathlib import Path


class HistoryPage(QWidget):
    """
    History screen tracking sensor readings and device control actions.
    """
    def __init__(self, parent=None):
        super().__init__(parent)

        # History data storage
        self.history_data = []
        self.load_history_from_file()

        main = QVBoxLayout(self)
        main.setContentsMargins(28, 18, 28, 20)
        main.setSpacing(16)

        # ---- Title ----
        title_row = QHBoxLayout()
        icon_title = QLabel("📊")
        icon_title.setStyleSheet("font-size: 26px; color: #5b8dee;")
        title_row.addWidget(icon_title)

        title = QLabel("History & Logs")
        title.setObjectName("HistoryTitle")
        title_row.addWidget(title)
        title_row.addStretch()
        
        # Export button
        btn_export = QPushButton("📥 Export CSV")
        btn_export.setObjectName("ExportButton")
        btn_export.clicked.connect(self.export_to_csv)
        title_row.addWidget(btn_export)
        
        main.addLayout(title_row)

        subtitle = QLabel("View sensor readings and device control history.")
        subtitle.setObjectName("HistorySubtitle")
        main.addWidget(subtitle)

        # ---- Stats Cards ----
        stats_row = QHBoxLayout()
        stats_row.setSpacing(12)
        
        self.total_entries_label = self.create_stat_card("📝", "Total Entries", "0")
        self.avg_temp_label = self.create_stat_card("🌡️", "Avg Temp", "--°C")
        self.avg_humidity_label = self.create_stat_card("💧", "Avg Humidity", "--%")
        
        stats_row.addWidget(self.total_entries_label)
        stats_row.addWidget(self.avg_temp_label)
        stats_row.addWidget(self.avg_humidity_label)
        stats_row.addStretch()
        
        main.addLayout(stats_row)

        # ---- Card (filter + table) ----
        card = QFrame()
        card.setObjectName("HistoryCard")

        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(12)
        shadow.setXOffset(0)
        shadow.setYOffset(2)
        shadow.setColor(QColor(0, 0, 0, 20))
        card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 18)
        card_layout.setSpacing(12)

        # ---- Filter bar ----
        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)

        # Date filter
        lbl_date = QLabel("📅")
        lbl_date.setStyleSheet("font-size: 16px;")
        filter_row.addWidget(lbl_date)

        self.date_from = QDateEdit()
        self.date_from.setObjectName("HistoryDateEdit")
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_from.setDisplayFormat("dd/MM/yyyy")
        self.date_from.setFixedWidth(130)
        filter_row.addWidget(QLabel("From:"))
        filter_row.addWidget(self.date_from)

        self.date_to = QDateEdit()
        self.date_to.setObjectName("HistoryDateEdit")
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.date_to.setDisplayFormat("dd/MM/yyyy")
        self.date_to.setFixedWidth(130)
        filter_row.addWidget(QLabel("To:"))
        filter_row.addWidget(self.date_to)

        # Type filter
        filter_row.addSpacing(20)
        filter_row.addWidget(QLabel("Type:"))
        self.filter_type = QComboBox()
        self.filter_type.setObjectName("FilterCombo")
        self.filter_type.addItems(["All", "Sensor Data", "Device Control"])
        self.filter_type.setFixedWidth(140)
        filter_row.addWidget(self.filter_type)

        # Search button
        btn_search = QPushButton("🔍 Filter")
        btn_search.setObjectName("HistorySearchButton")
        btn_search.setFixedWidth(100)
        btn_search.clicked.connect(self.apply_filters)
        filter_row.addWidget(btn_search)

        # Clear button
        btn_clear = QPushButton("🗑️ Clear Today")
        btn_clear.setObjectName("ClearButton")
        btn_clear.setFixedWidth(110)
        btn_clear.clicked.connect(self.clear_today_data)
        filter_row.addWidget(btn_clear)
        
        # Reset filters button
        btn_reset = QPushButton("🔄 Reset Filters")
        btn_reset.setObjectName("ResetButton")
        btn_reset.setFixedWidth(110)
        btn_reset.clicked.connect(self.clear_filters)
        filter_row.addWidget(btn_reset)

        filter_row.addStretch()
        card_layout.addLayout(filter_row)

        # ---- Table ----
        self.table = QTableWidget()
        self.table.setObjectName("HistoryTable")
        self.table.setColumnCount(8)

        # Headers with icons
        self.table.setHorizontalHeaderLabels([
            "🔢 No.",
            "⏰ Date & Time",
            "📋 Type",
            "🌡️ Temp (°C)",
            "💧 Humidity (%)",
            "☀️ Light (lx)",
            "💡 Lights",
            "🌀 Fans"
        ])

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)

        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setAlternatingRowColors(True)

        card_layout.addWidget(self.table)
        main.addWidget(card)

        # Initial load
        self.load_table(self.history_data)
        self.update_statistics()
        self.apply_styles()

    # ===== Stat Card Helper =====
    def create_stat_card(self, icon, label, value):
        card = QFrame()
        card.setObjectName("StatCard")
        
        layout = QHBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        
        icon_label = QLabel(icon)
        icon_label.setStyleSheet("font-size: 24px;")
        layout.addWidget(icon_label)
        
        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)
        
        title = QLabel(label)
        title.setObjectName("StatLabel")
        text_layout.addWidget(title)
        
        value_label = QLabel(value)
        value_label.setObjectName("StatValue")
        text_layout.addWidget(value_label)
        
        layout.addLayout(text_layout)
        layout.addStretch()
        
        return card

    # ===== Public: Add new entry =====
    def add_sensor_entry(self, temp, humidity, lux, lights_state, fans_state):
        """
        Add sensor reading entry.
        
        Args:
            temp: Temperature in °C
            humidity: Humidity in %
            lux: Light intensity in lux
            lights_state: dict like {1: True, 2: False, 3: True}
            fans_state: dict like {1: 50, 2: 70, 3: 0}
        """
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": "Sensor Data",
            "temp": round(temp, 1) if temp else None,
            "humidity": round(humidity, 1) if humidity else None,
            "lux": round(lux, 1) if lux else None,
            "lights": self._format_lights(lights_state),
            "fans": self._format_fans(fans_state)
        }
        
        self.history_data.insert(0, entry)
        
        # Keep only last 1000 entries to prevent memory issues
        if len(self.history_data) > 1000:
            self.history_data = self.history_data[:1000]
        
        self.save_history_to_file()
        self.apply_filters()  # Reload with current filters
        self.update_statistics()

    def add_control_entry(self, device_type, device_index, action, value=None):
        """
        Add device control entry.
        
        Args:
            device_type: "light" or "fan"
            device_index: 1, 2, or 3
            action: "ON", "OFF", or percentage for fan
            value: Optional additional value
        """
        entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": "Device Control",
            "temp": None,
            "humidity": None,
            "lux": None,
            "lights": f"Light {device_index}: {action}" if device_type == "light" else "-",
            "fans": f"Fan {device_index}: {action}%" if device_type == "fan" else "-"
        }
        
        self.history_data.insert(0, entry)
        
        if len(self.history_data) > 1000:
            self.history_data = self.history_data[:1000]
        
        self.save_history_to_file()
        self.apply_filters()
        self.update_statistics()

    # ===== Formatting Helpers =====
    def _format_lights(self, lights_state):
        """Format lights state dict to string."""
        if not lights_state:
            return "-"
        
        states = []
        for i in sorted(lights_state.keys()):
            status = "ON" if lights_state[i] else "OFF"
            states.append(f"L{i}:{status}")
        
        return " | ".join(states)

    def _format_fans(self, fans_state):
        """Format fans state dict to string."""
        if not fans_state:
            return "-"
        
        states = []
        for i in sorted(fans_state.keys()):
            speed = fans_state[i]
            if speed > 0:
                states.append(f"F{i}:{speed}%")
            else:
                states.append(f"F{i}:OFF")
        
        return " | ".join(states)

    # ===== Table Management =====
    def load_table(self, data):
        """Load data into table."""
        self.table.setRowCount(len(data))
        
        for i, entry in enumerate(data):
            self.table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            self.table.setItem(i, 1, QTableWidgetItem(entry.get("timestamp", "-")))
            
            # Type with color coding
            type_item = QTableWidgetItem(entry.get("type", "-"))
            if entry.get("type") == "Sensor Data":
                type_item.setForeground(QColor("#5b8dee"))
            else:
                type_item.setForeground(QColor("#ff9800"))
            self.table.setItem(i, 2, type_item)
            
            # Sensor values
            temp = entry.get("temp")
            self.table.setItem(i, 3, QTableWidgetItem(f"{temp:.1f}" if temp is not None else "-"))
            
            humidity = entry.get("humidity")
            self.table.setItem(i, 4, QTableWidgetItem(f"{humidity:.1f}" if humidity is not None else "-"))
            
            lux = entry.get("lux")
            self.table.setItem(i, 5, QTableWidgetItem(f"{lux:.1f}" if lux is not None else "-"))
            
            # Device states
            self.table.setItem(i, 6, QTableWidgetItem(entry.get("lights", "-")))
            self.table.setItem(i, 7, QTableWidgetItem(entry.get("fans", "-")))

    # ===== Filtering =====
    def apply_filters(self):
        """Apply date and type filters."""
        date_from = self.date_from.date().toPython()
        date_to = self.date_to.date().toPython()
        filter_type = self.filter_type.currentText()
        
        filtered = []
        for entry in self.history_data:
            # Parse timestamp
            try:
                entry_date = datetime.strptime(entry["timestamp"], "%Y-%m-%d %H:%M:%S").date()
            except:
                continue
            
            # Check date range
            if not (date_from <= entry_date <= date_to):
                continue
            
            # Check type filter
            if filter_type != "All" and entry.get("type") != filter_type:
                continue
            
            filtered.append(entry)
        
        self.load_table(filtered)

    def clear_filters(self):
        """Reset filters to default."""
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_to.setDate(QDate.currentDate())
        self.filter_type.setCurrentIndex(0)
        self.load_table(self.history_data)
    
    def clear_today_data(self):
        """Clear all data from today with confirmation dialog."""
        # Create confirmation dialog
        msg_box = QMessageBox(self)
        msg_box.setIcon(QMessageBox.Warning)
        msg_box.setWindowTitle("Clear Today's Data")
        msg_box.setText("Do you want to delete all data for today?")
        msg_box.setInformativeText("This action cannot be undone.")
        msg_box.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        msg_box.setDefaultButton(QMessageBox.Cancel)
        
        # Customize button text
        ok_button = msg_box.button(QMessageBox.Ok)
        ok_button.setText("Delete")
        
        # Show dialog and get response
        result = msg_box.exec()
        
        if result == QMessageBox.Ok:
            # Get today's date
            today = datetime.now().date()
            
            # Count entries before deletion
            initial_count = len(self.history_data)
            
            # Filter out today's entries
            self.history_data = [
                entry for entry in self.history_data
                if datetime.strptime(entry["timestamp"], "%Y-%m-%d %H:%M:%S").date() != today
            ]
            
            # Count deleted entries
            deleted_count = initial_count - len(self.history_data)
            
            # Save to file
            self.save_history_to_file()
            
            # Reload table and update statistics
            self.apply_filters()
            self.update_statistics()
            
            # Show success message
            success_msg = QMessageBox(self)
            success_msg.setIcon(QMessageBox.Information)
            success_msg.setWindowTitle("Success")
            success_msg.setText(f"Successfully deleted {deleted_count} entries from today.")
            success_msg.exec()
            
            print(f"[History]  Deleted {deleted_count} entries from today")

    # ===== Statistics =====
    def update_statistics(self):
        """Update statistics cards."""
        # Total entries - count ALL entries in history_data
        total = len(self.history_data)
        
        # Update the stat value label (it's the second QLabel in the stat card)
        labels = self.total_entries_label.findChildren(QLabel)
        for label in labels:
            if label.objectName() == "StatValue":
                label.setText(str(total))
                break
        
        if not self.history_data:
            return
        
        # Calculate averages for sensor data entries
        sensor_entries = [e for e in self.history_data if e.get("type") == "Sensor Data"]
        
        if sensor_entries:
            # Average temperature
            temps = [e["temp"] for e in sensor_entries if e.get("temp") is not None]
            if temps:
                avg_temp = sum(temps) / len(temps)
                for label in self.avg_temp_label.findChildren(QLabel):
                    if label.objectName() == "StatValue":
                        label.setText(f"{avg_temp:.1f}°C")
            
            # Average humidity
            humidities = [e["humidity"] for e in sensor_entries if e.get("humidity") is not None]
            if humidities:
                avg_humidity = sum(humidities) / len(humidities)
                for label in self.avg_humidity_label.findChildren(QLabel):
                    if label.objectName() == "StatValue":
                        label.setText(f"{avg_humidity:.1f}%")

    # ===== Export =====
    def export_to_csv(self):
        """Export history to CSV file."""
        try:
            from datetime import datetime
            filename = f"history_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            
            with open(filename, 'w', encoding='utf-8') as f:
                # Header
                f.write("No.,Timestamp,Type,Temperature(°C),Humidity(%),Light(lx),Lights,Fans\n")
                
                # Data
                for i, entry in enumerate(self.history_data, 1):
                    temp = entry.get("temp", "")
                    humidity = entry.get("humidity", "")
                    lux = entry.get("lux", "")
                    
                    f.write(f'{i},{entry.get("timestamp", "")},{entry.get("type", "")},')
                    f.write(f'{temp},{humidity},{lux},')
                    f.write(f'"{entry.get("lights", "-")}","{entry.get("fans", "-")}"\n')
            
            print(f"[History]  Exported to {filename}")
            
        except Exception as e:
            print(f"[History]  Export failed: {e}")

    # ===== Persistence =====
    def save_history_to_file(self):
        """Save history data to JSON file."""
        try:
            history_file = Path("history_data.json")
            with open(history_file, 'w', encoding='utf-8') as f:
                json.dump(self.history_data, f, indent=2)
        except Exception as e:
            print(f"[History]   Save failed: {e}")

    def load_history_from_file(self):
        """Load history data from JSON file."""
        try:
            history_file = Path("history_data.json")
            if history_file.exists():
                with open(history_file, 'r', encoding='utf-8') as f:
                    self.history_data = json.load(f)
                print(f"[History]  Loaded {len(self.history_data)} entries")
            else:
                # Create demo data
                self.history_data = self._create_demo_data()
        except Exception as e:
            print(f"[History]   Load failed: {e}")
            self.history_data = self._create_demo_data()

    def _create_demo_data(self):
        """Create demo history entries."""
        return [
            {
                "timestamp": "2025-12-14 14:30:22",
                "type": "Sensor Data",
                "temp": 24.5,
                "humidity": 58.2,
                "lux": 190.0,
                "lights": "L1:ON | L2:OFF | L3:ON",
                "fans": "F1:60% | F2:40% | F3:OFF"
            },
            {
                "timestamp": "2025-12-14 14:25:10",
                "type": "Device Control",
                "temp": None,
                "humidity": None,
                "lux": None,
                "lights": "Light 1: ON",
                "fans": "-"
            },
            {
                "timestamp": "2025-12-14 14:20:05",
                "type": "Sensor Data",
                "temp": 25.1,
                "humidity": 57.8,
                "lux": 185.5,
                "lights": "L1:OFF | L2:OFF | L3:OFF",
                "fans": "F1:OFF | F2:OFF | F3:OFF"
            }
        ]

    # ===== Styles =====
    def apply_styles(self):
        self.setStyleSheet("""
        #HistoryTitle {
            font-size: 24px;
            font-weight: 700;
            color: #1a1a1a;
        }
        #HistorySubtitle {
            font-size: 12px;
            color: #6b7c8f;
            margin-bottom: 4px;
        }

        #StatCard {
            background-color: #ffffff;
            border-radius: 12px;
            border: 1px solid #e3ebf5;
            min-width: 180px;
        }
        #StatLabel {
            font-size: 11px;
            color: #6b7c8f;
            font-weight: 600;
        }
        #StatValue {
            font-size: 18px;
            color: #1a1a1a;
            font-weight: 700;
        }

        #HistoryCard {
            background-color: #ffffff;
            border-radius: 18px;
            border: 1px solid #e3ebf5;
        }

        QDateEdit#HistoryDateEdit, QComboBox#FilterCombo {
            padding: 6px 10px;
            border: 1px solid #d0d5dd;
            border-radius: 8px;
            background: #ffffff;
            font-size: 13px;
        }

        QPushButton#HistorySearchButton {
            background-color: #5b8dee;
            color: white;
            border-radius: 8px;
            padding: 7px 12px;
            font-weight: 600;
            font-size: 13px;
            border: none;
        }
        QPushButton#HistorySearchButton:hover {
            background-color: #4a7fd8;
        }

        QPushButton#ClearButton, QPushButton#ExportButton, QPushButton#ResetButton {
            background-color: #f1f5f9;
            color: #5a6b7d;
            border-radius: 8px;
            padding: 7px 12px;
            font-weight: 600;
            font-size: 13px;
            border: 1px solid #e3ebf5;
        }
        QPushButton#ClearButton:hover, QPushButton#ExportButton:hover, QPushButton#ResetButton:hover {
            background-color: #e8eef6;
        }
        QPushButton#ClearButton {
            background-color: #ffebee;
            color: #c62828;
            border: 1px solid #ffcdd2;
        }
        QPushButton#ClearButton:hover {
            background-color: #ffcdd2;
        }

        QTableWidget#HistoryTable {
            background: #ffffff;
            border-radius: 12px;
            gridline-color: #e3e3e3;
            font-size: 12px;
            alternate-background-color: #f8fafd;
            selection-background-color: #d9e7f8;
            selection-color: #1a1a1a;
        }
        QHeaderView::section {
            background: #edf2ff;
            padding: 8px;
            font-weight: 700;
            font-size: 12px;
            color: #4a5d87;
            border: none;
        }
        """)