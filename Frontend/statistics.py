# statistics.py
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QScrollArea, QComboBox, QPushButton
from PySide6.QtCore import Qt, QPointF, QMargins, QDateTime
from PySide6.QtGui import QPainter, QLinearGradient, QGradient, QColor, QFont
from PySide6.QtCharts import QChart, QChartView, QLineSeries, QValueAxis, QDateTimeAxis, QAreaSeries
from datetime import datetime, timedelta


class StatisticsPage(QWidget):
    def __init__(self):
        super().__init__()

        # Main layout with scroll area
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Scroll area for content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        
        # Content widget
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(28, 18, 28, 20)
        root.setSpacing(16)

        # Title row with time range selector
        title_row = QHBoxLayout()
        title = QLabel("📊 Statistics")
        title.setStyleSheet("font-size:24px; font-weight:700; color:#1a1a1a;")
        title_row.addWidget(title)
        title_row.addStretch()
        
        # Time range selector
        range_label = QLabel("Time range:")
        range_label.setStyleSheet("font-size:13px; color:#6b7c8f; font-weight:600;")
        title_row.addWidget(range_label)
        
        self.time_range_combo = QComboBox()
        self.time_range_combo.addItems(["Last 1 min", "Last 5 min", "Last 15 min", "Last 30 min", "Last 1 hour", "All data"])
        self.time_range_combo.setCurrentIndex(1)  # Default: Last 5 min
        self.time_range_combo.setStyleSheet("""
            QComboBox {
                padding: 6px 10px;
                border: 1px solid #d0d5dd;
                border-radius: 8px;
                background: #ffffff;
                font-size: 13px;
                min-width: 120px;
            }
        """)
        self.time_range_combo.currentIndexChanged.connect(self._on_range_changed)
        title_row.addWidget(self.time_range_combo)
        
        root.addLayout(title_row)

        subtitle = QLabel("Real-time sensor data visualization with auto-scaling charts")
        subtitle.setStyleSheet("font-size:12px; color:#6b7c8f;")
        root.addWidget(subtitle)

        # 3 charts arranged vertically with flexible scaling
        self.chart_temp = self._create_chart(
            "🌡️ Temperature (°C)", 
            QColor("#FF6B6B"), 
            QColor("#FFE66D"),
            "Auto-scaling based on actual temperature readings"
        )
        
        self.chart_hum = self._create_chart(
            "💧 Humidity (%)", 
            QColor("#4ECDC4"),
            QColor("#95E1D3"),
            "Auto-scaling based on actual humidity levels"
        )
        
        self.chart_light = self._create_chart(
            "☀️ Light Intensity (lx)", 
            QColor("#FFD93D"),
            QColor("#FFB6C1"),
            "Auto-scaling based on actual light measurements"
        )

        root.addWidget(self._create_chart_card(self.chart_temp))
        root.addWidget(self._create_chart_card(self.chart_hum))
        root.addWidget(self._create_chart_card(self.chart_light))
        root.addStretch()

        scroll.setWidget(content)
        main_layout.addWidget(scroll)
        
        # Time range settings
        self.time_ranges = {
            "Last 1 min": 60,
            "Last 5 min": 300,
            "Last 15 min": 900,
            "Last 30 min": 1800,
            "Last 1 hour": 3600,
            "All data": None
        }

    def _create_chart_card(self, chart_obj):
        """Create card containing chart"""
        card = QFrame()
        card.setStyleSheet("""
            QFrame{
                background:white;
                border-radius:16px;
                border:1px solid #e3ebf5;
            }
        """)
        card.setMaximumHeight(350)
        
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 15, 20, 15)
        layout.setSpacing(8)
        
        # Add chart view
        layout.addWidget(chart_obj["view"])
        
        # Add note label
        if chart_obj.get("note"):
            note = QLabel(chart_obj["note"])
            note.setStyleSheet("""
                QLabel {
                    font-size: 11px;
                    color: #666;
                    padding: 5px;
                    background-color: #f8f9fa;
                    border-radius: 4px;
                }
            """)
            note.setWordWrap(True)
            layout.addWidget(note)
        
        return card

    def _create_chart(self, title, color1, color2, note=""):
        chart = QChart()
        chart.setTitle(title)
        
        # Set font for title
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        chart.setTitleFont(title_font)
        chart.setTitleBrush(QColor("#2d3436"))
        
        chart.legend().hide()
        chart.setBackgroundVisible(False)
        chart.setMargins(QMargins(10, 5, 10, 5))

        # Create main series (line)
        series = QLineSeries()
        
        # Create baseline series for area fill
        series_base = QLineSeries()
        
        # Create area series with gradient
        area = QAreaSeries(series, series_base)
        
        # Set color for line
        pen = series.pen()
        pen.setWidth(3)
        pen.setColor(color1)
        series.setPen(pen)
        
        # Set gradient for area
        gradient = QLinearGradient(QPointF(0, 0), QPointF(0, 1))
        gradient.setColorAt(0.0, QColor(color1.red(), color1.green(), color1.blue(), 180))
        gradient.setColorAt(1.0, QColor(color2.red(), color2.green(), color2.blue(), 30))
        gradient.setCoordinateMode(QGradient.ObjectMode)
        area.setBrush(gradient)
        area.setPen(Qt.NoPen)
        
        chart.addSeries(area)

        # ✅ X axis - Flexible time-based with auto-scaling
        axis_x = QDateTimeAxis()
        axis_x.setFormat("HH:mm:ss")
        axis_x.setTitleText("Time")
        axis_x.setGridLineVisible(True)
        axis_x.setGridLineColor(QColor("#ecf0f1"))
        axis_x.setLabelsColor(QColor("#666"))
        
        # Set font for axis
        axis_font = QFont()
        axis_font.setPointSize(9)
        axis_x.setLabelsFont(axis_font)
        
        # ✅ Y axis - Auto-scaling based on data
        axis_y = QValueAxis()
        axis_y.setGridLineVisible(True)
        axis_y.setGridLineColor(QColor("#ecf0f1"))
        axis_y.setLabelsColor(QColor("#666"))
        axis_y.setLabelsFont(axis_font)
        axis_y.setLabelFormat("%.1f")

        chart.addAxis(axis_x, Qt.AlignBottom)
        chart.addAxis(axis_y, Qt.AlignLeft)
        area.attachAxis(axis_x)
        area.attachAxis(axis_y)

        view = QChartView(chart)
        view.setRenderHint(QPainter.Antialiasing)
        view.setMinimumHeight(200)
        view.setMaximumHeight(250)

        return {
            "chart": chart, 
            "series": series,
            "series_base": series_base,
            "area": area,
            "view": view,
            "axis_x": axis_x,
            "axis_y": axis_y,
            "data": [],
            "timestamps": [],
            "note": note
        }

    def add_data(self, temp, hum, light):
        """Call this when new data arrives from MQTT"""
        current_time = datetime.now()
        
        self._add_point(self.chart_temp, temp, current_time)
        self._add_point(self.chart_hum, hum, current_time)
        self._add_point(self.chart_light, light, current_time)

    def _add_point(self, obj, value, timestamp):
        if value is None or value == 0:
            return

        data = obj["data"]
        timestamps = obj["timestamps"]
        series = obj["series"]
        series_base = obj["series_base"]
        axis_x = obj["axis_x"]
        axis_y = obj["axis_y"]

        # Add new value
        data.append(float(value))
        timestamps.append(timestamp)
        
        # Keep only last 1000 data points (for performance)
        if len(data) > 1000:
            data.pop(0)
            timestamps.pop(0)

        # Apply time range filter
        self._update_chart_display(obj)

    def _update_chart_display(self, obj):
        """Update chart with filtered data based on selected time range"""
        data = obj["data"]
        timestamps = obj["timestamps"]
        series = obj["series"]
        series_base = obj["series_base"]
        axis_x = obj["axis_x"]
        axis_y = obj["axis_y"]

        if not data or not timestamps:
            return

        # Get selected time range
        selected_range = self.time_range_combo.currentText()
        range_seconds = self.time_ranges[selected_range]

        # Filter data based on time range
        now = datetime.now()
        filtered_data = []
        filtered_timestamps = []

        for ts, val in zip(timestamps, data):
            if range_seconds is None:  # All data
                filtered_data.append(val)
                filtered_timestamps.append(ts)
            else:
                if (now - ts).total_seconds() <= range_seconds:
                    filtered_data.append(val)
                    filtered_timestamps.append(ts)

        if not filtered_data:
            return

        # Clear and repopulate series
        series.clear()
        series_base.clear()
        
        # ✅ Calculate flexible Y-axis range based on actual data
        min_val = min(filtered_data)
        max_val = max(filtered_data)
        
        # Add 10% padding on top and bottom for better visualization
        padding = (max_val - min_val) * 0.1 if max_val != min_val else 1
        y_min = max(0, min_val - padding)  # Don't go below 0
        y_max = max_val + padding
        
        # Ensure minimum range for visibility
        if y_max - y_min < 1:
            y_min = min_val - 0.5
            y_max = max_val + 0.5
        
        for i, (ts, val) in enumerate(zip(filtered_timestamps, filtered_data)):
            # Convert datetime to milliseconds since epoch for QDateTime
            ms = int(ts.timestamp() * 1000)
            series.append(ms, val)
            series_base.append(ms, y_min)  # Baseline at calculated y_min

        # ✅ Update X axis range flexibly
        if filtered_timestamps and len(filtered_timestamps) > 1:
            start_time = filtered_timestamps[0]
            end_time = filtered_timestamps[-1]
            
            # Add small padding to X axis (2% of time range)
            time_range = (end_time - start_time).total_seconds()
            padding_seconds = max(5, time_range * 0.02)  # At least 5 seconds padding
            
            start_padded = start_time - timedelta(seconds=padding_seconds)
            end_padded = end_time + timedelta(seconds=padding_seconds)
            
            axis_x.setRange(
                QDateTime.fromMSecsSinceEpoch(int(start_padded.timestamp() * 1000)),
                QDateTime.fromMSecsSinceEpoch(int(end_padded.timestamp() * 1000))
            )
            
            # Adjust time format based on range
            if range_seconds and range_seconds <= 300:  # 5 minutes or less
                axis_x.setFormat("HH:mm:ss")
            else:
                axis_x.setFormat("HH:mm")
        
        # ✅ Update Y axis range flexibly
        axis_y.setRange(y_min, y_max)

    def _on_range_changed(self):
        """Called when user changes time range"""
        # Refresh all charts with new time range
        self._update_chart_display(self.chart_temp)
        self._update_chart_display(self.chart_hum)
        self._update_chart_display(self.chart_light)