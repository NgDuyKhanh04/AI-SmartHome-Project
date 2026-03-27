# Backend/ai_control/ai_control.py
import os
import json
import math
import time
from dataclasses import dataclass
from typing import Dict, Any, Optional, Tuple

import numpy as np
import joblib

# TensorFlow/Keras
from tensorflow import keras


def _sin_cos_hour(now_ts: Optional[float] = None) -> Tuple[float, float]:
    """Return (sin_h, cos_h) from current local time."""
    if now_ts is None:
        now_ts = time.time()
    lt = time.localtime(now_ts)
    hm = lt.tm_hour + lt.tm_min / 60.0
    ang = 2 * math.pi * hm / 24.0
    return math.sin(ang), math.cos(ang)


def _safe_float(x, default=0.0) -> float:
    try:
        if x is None:
            return default
        return float(x)
    except Exception:
        return default


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _median_fan_group(data: Dict[str, Any]) -> float:
    # Support fan_1..fan_4 keys; fallback 0
    vals = []
    for k in ["fan_1", "fan_2", "fan_3", "fan_4"]:
        if k in data:
            vals.append(_safe_float(data[k], 0.0))
    if not vals:
        return 0.0
    return float(np.median(np.array(vals, dtype=np.float32)))


def _light_group(data: Dict[str, Any]) -> int:
    # Training của bạn đang group theo light_1 & light_2.
    # Nếu thiếu thì lấy trung bình tất cả light_*
    keys_12 = [k for k in ["light_1", "light_2"] if k in data]
    if len(keys_12) == 2:
        m = (_safe_float(data["light_1"], 0.0) + _safe_float(data["light_2"], 0.0)) / 2.0
    else:
        vals = []
        for k in ["light_1", "light_2", "light_3", "light_4"]:
            if k in data:
                vals.append(_safe_float(data[k], 0.0))
        m = float(np.mean(vals)) if vals else 0.0
    return 1 if m >= 0.5 else 0


@dataclass
class AutoDecision:
    target_fan: float          # 0..99
    target_light: int          # 0/1
    fan_delta_pred: float      # delta real (đơn vị 0..99)
    light_prob: float          # 0..1
    reason: str                # explain overlay rules


class PolicyDeltaController:
    """
    Predict fan_delta + light from env data sequentially.
    Uses artifacts:
      - mlp_policy_delta.keras
      - scaler.pkl
      - feature_cols.json
      - auto_config.json
    """

    def __init__(self, artifacts_dir: Optional[str] = None):
        # Default: Backend/ai_control/
        if artifacts_dir is None:
            artifacts_dir = os.path.dirname(os.path.abspath(__file__))

        self.artifacts_dir = artifacts_dir

        self.model_path = os.path.join(artifacts_dir, "mlp_policy_delta.keras")
        self.scaler_path = os.path.join(artifacts_dir, "scaler.pkl")
        self.feature_cols_path = os.path.join(artifacts_dir, "feature_cols.json")
        self.config_path = os.path.join(artifacts_dir, "auto_config.json")

        if not os.path.exists(self.model_path):
            raise FileNotFoundError(f"Missing model: {self.model_path}")
        if not os.path.exists(self.scaler_path):
            raise FileNotFoundError(f"Missing scaler: {self.scaler_path}")
        if not os.path.exists(self.feature_cols_path):
            raise FileNotFoundError(f"Missing feature_cols: {self.feature_cols_path}")
        if not os.path.exists(self.config_path):
            raise FileNotFoundError(f"Missing auto_config: {self.config_path}")

        self.model = keras.models.load_model(self.model_path, compile=False)
        self.scaler = joblib.load(self.scaler_path)
        self.feature_cols = json.load(open(self.feature_cols_path, "r", encoding="utf-8"))
        self.cfg = json.load(open(self.config_path, "r", encoding="utf-8"))

        # runtime state per device mac
        self.state: Dict[str, Dict[str, float]] = {}

        # Defaults if config missing
        self.fan_delta_scale = float(self.cfg.get("fan_delta_scale", 99.0))  # delta scaled ↔ real
        self.light_threshold = float(self.cfg.get("light_threshold", 0.5))
        self.max_step_fan = float(self.cfg.get("max_step_fan", 15.0))        # tránh nhảy quá gắt

        # Rule overlay: ưu tiên theo nhiệt độ (bạn chỉnh ở auto_config.json)
        self.temp_hot = float(self.cfg.get("temp_hot", 30.0))
        self.temp_warm = float(self.cfg.get("temp_warm", 28.0))
        self.temp_cool = float(self.cfg.get("temp_cool", 25.0))

        self.min_fan_warm = float(self.cfg.get("min_fan_warm", 35.0))
        self.min_fan_hot = float(self.cfg.get("min_fan_hot", 60.0))
        self.max_fan_cool = float(self.cfg.get("max_fan_cool", 25.0))

        # Lux rule (optional)
        self.lux_dark = float(self.cfg.get("lux_dark", 40.0))
        self.lux_bright = float(self.cfg.get("lux_bright", 150.0))

    def _get_prev(self, mac: str) -> Dict[str, float]:
        if mac not in self.state:
            self.state[mac] = {
                "lux_prev": 0.0,
                "prev_fan_group": 0.0,
                "prev_light_group": 0.0,
                "ts_prev": time.time(),
            }
        return self.state[mac]

    def _build_feature_vector(self, mac: str, env: Dict[str, Any]) -> np.ndarray:
        st = self._get_prev(mac)

        temp = _safe_float(env.get("temp") or env.get("temperature"), 0.0)
        humd = _safe_float(env.get("humd") or env.get("humidity"), 0.0)
        lux_now = _safe_float(env.get("lux"), 0.0)

        sin_h, cos_h = _sin_cos_hour()

        # features used in your training:
        # ["temperature","humidity","lux_prev","sin_h","cos_h","prev_fan_group","prev_light_group"]
        feats = {
            "temperature": temp,
            "humidity": humd,
            "lux_prev": float(st["lux_prev"]),
            "sin_h": float(sin_h),
            "cos_h": float(cos_h),
            "prev_fan_group": float(st["prev_fan_group"]),
            "prev_light_group": float(st["prev_light_group"]),
        }

        x = np.array([feats[c] for c in self.feature_cols], dtype=np.float32).reshape(1, -1)
        x_s = self.scaler.transform(x).astype(np.float32)
        return x_s, temp, humd, lux_now

    def decide(self, mac: str, env: Dict[str, Any]) -> AutoDecision:
        st = self._get_prev(mac)

        # current groups from device states (for state update)
        fan_group_now = _median_fan_group(env)
        light_group_now = _light_group(env)

        X_s, temp, humd, lux_now = self._build_feature_vector(mac, env)

        # model outputs should be dict-like: {"fan_delta":..., "light":...}
        y_pred = self.model.predict(X_s, verbose=0)
        if isinstance(y_pred, list):
            # fallback if model returns list
            fan_delta_s = float(np.array(y_pred[0]).reshape(-1)[0])
            light_prob = float(np.array(y_pred[1]).reshape(-1)[0])
        elif isinstance(y_pred, dict):
            fan_delta_s = float(np.array(y_pred.get("fan_delta")).reshape(-1)[0])
            light_prob = float(np.array(y_pred.get("light")).reshape(-1)[0])
        else:
            # very fallback: assume 2 outputs in array
            arr = np.array(y_pred)
            fan_delta_s = float(arr[0])
            light_prob = float(arr[1]) if arr.size > 1 else 0.0

        # Convert scaled delta -> real delta (đơn vị 0..99)
        fan_delta_real = fan_delta_s * self.fan_delta_scale

        # Limit step to avoid jerks
        fan_delta_real = _clip(fan_delta_real, -self.max_step_fan, self.max_step_fan)

        # Base target fan = prev_fan_group + delta
        base_target_fan = float(st["prev_fan_group"] + fan_delta_real)
        base_target_fan = _clip(base_target_fan, 0.0, 99.0)

        # Light decision
        base_light = 1 if light_prob >= self.light_threshold else 0

        # ===== Overlay rules (ưu tiên theo nhiệt độ/lux) =====
        reason = []
        target_fan = base_target_fan
        target_light = base_light

        # Temperature-driven fan min/max
        if temp >= self.temp_hot:
            if target_fan < self.min_fan_hot:
                target_fan = self.min_fan_hot
                reason.append(f"temp>=hot({self.temp_hot}) -> min_fan_hot={self.min_fan_hot}")
        elif temp >= self.temp_warm:
            if target_fan < self.min_fan_warm:
                target_fan = self.min_fan_warm
                reason.append(f"temp>=warm({self.temp_warm}) -> min_fan_warm={self.min_fan_warm}")
        elif temp <= self.temp_cool:
            if target_fan > self.max_fan_cool:
                target_fan = self.max_fan_cool
                reason.append(f"temp<=cool({self.temp_cool}) -> max_fan_cool={self.max_fan_cool}")

        # Lux-driven light override (optional)
        if lux_now <= self.lux_dark:
            if target_light == 0:
                target_light = 1
                reason.append(f"lux<=dark({self.lux_dark}) -> force light ON")
        elif lux_now >= self.lux_bright:
            if target_light == 1:
                target_light = 0
                reason.append(f"lux>=bright({self.lux_bright}) -> force light OFF")

        target_fan = float(_clip(target_fan, 0.0, 99.0))
        target_light = int(target_light)

        # ===== Update state for next step =====
        st["lux_prev"] = lux_now
        st["prev_fan_group"] = fan_group_now
        st["prev_light_group"] = float(light_group_now)
        st["ts_prev"] = time.time()

        return AutoDecision(
            target_fan=target_fan,
            target_light=target_light,
            fan_delta_pred=float(fan_delta_real),
            light_prob=float(light_prob),
            reason="; ".join(reason) if reason else "model_only",
        )
