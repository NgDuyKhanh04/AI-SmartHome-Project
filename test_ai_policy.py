# test_ai_policy.py
# ------------------------------------------------------------
# Test AI policy (fan_delta regression + light probability)
# Works with artifacts folder containing:
#   - mlp_policy_delta.keras
#   - scaler.pkl   (often saved via joblib)
#   - feature_cols.json
#   - auto_config.json
#
# Run:
#   python test_ai_policy.py --artifacts "Backend/ai_control" --interactive
# or one-shot:
#   python test_ai_policy.py --artifacts "Backend/ai_control" --temp 28 --hum 60 --prev_fan 30 --prev_light 1
# ------------------------------------------------------------

import argparse
import json
import math
import pickle
from pathlib import Path

import numpy as np

# TensorFlow / Keras
from tensorflow import keras


# ---------------------- Robust loaders ----------------------


def read_json(path: Path, default=None):
    if not path.exists():
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_scaler(path: Path):
    """
    Robust scaler loader:
    - try joblib.load first (most common for sklearn objects)
    - fallback to pickle.load
    """
    # 1) Try joblib
    try:
        import joblib
        return joblib.load(path)
    except Exception:
        pass

    # 2) Fallback pickle
    try:
        with open(path, "rb") as f:
            return pickle.load(f)
    except Exception as e:
        # Debug info
        try:
            b = path.read_bytes()
            head = b[:32]
            head_txt = b[:120]
            sz = path.stat().st_size
        except Exception:
            head = b""
            head_txt = b""
            sz = "NA"

        raise RuntimeError(
            f"[SCALER LOAD ERROR]\n"
            f"- path: {path}\n"
            f"- error: {repr(e)}\n"
            f"- file_size: {sz}\n"
            f"- head_bytes: {head}\n"
            f"- head_as_text: {head_txt}\n"
            f"Tip: scaler.pkl thường phải load bằng joblib.load()."
        ) from e


def find_artifact(artifacts_dir: Path, patterns):
    """
    Find a file matching patterns in artifacts_dir (or a shallow recursive search).
    patterns: list like ["*.keras"] or ["scaler.pkl"]
    """
    # direct
    for pat in patterns:
        hits = list(artifacts_dir.glob(pat))
        if hits:
            return hits[0]

    # shallow recursive (2 levels)
    for pat in patterns:
        hits = list(artifacts_dir.rglob(pat))
        if hits:
            return hits[0]
    return None


# ---------------------- Policy model wrapper ----------------------


class PolicyDeltaModel:
    def __init__(self, artifacts_dir: Path, fan_scale_override=None, light_thr_override=None):
        self.artifacts_dir = Path(artifacts_dir)

        # locate files
        self.model_path = find_artifact(self.artifacts_dir, ["*.keras"])
        self.scaler_path = find_artifact(self.artifacts_dir, ["scaler.pkl", "*.pkl"])
        self.feature_path = find_artifact(self.artifacts_dir, ["feature_cols.json", "*feature*.json"])
        self.config_path = find_artifact(self.artifacts_dir, ["auto_config.json", "*config*.json"])

        if self.model_path is None:
            raise FileNotFoundError(f"Không thấy model (*.keras) trong: {self.artifacts_dir}")
        if self.scaler_path is None:
            raise FileNotFoundError(f"Không thấy scaler (*.pkl) trong: {self.artifacts_dir}")
        if self.feature_path is None:
            raise FileNotFoundError(f"Không thấy feature_cols.json trong: {self.artifacts_dir}")
        if self.config_path is None:
            # config không bắt buộc
            self.config_path = None

        self.feature_cols = read_json(self.feature_path, default=[])
        # feature_cols.json có thể là list hoặc dict {"feature_cols":[...]}
        if isinstance(self.feature_cols, dict) and "feature_cols" in self.feature_cols:
            self.feature_cols = self.feature_cols["feature_cols"]

        if not isinstance(self.feature_cols, list) or len(self.feature_cols) == 0:
            raise ValueError(f"feature_cols.json không hợp lệ: {self.feature_path}")

        self.cfg = read_json(self.config_path, default={}) if self.config_path else {}

        # defaults
        self.light_thr = float(self.cfg.get("light_thr", 0.6))
        self.fan_delta_scale = float(self.cfg.get("fan_delta_scale", 1.0))

        # override from CLI if provided
        if light_thr_override is not None:
            self.light_thr = float(light_thr_override)
        if fan_scale_override is not None:
            self.fan_delta_scale = float(fan_scale_override)

        print("=== LOAD ARTIFACTS ===")
        print("Artifacts:", str(self.artifacts_dir.resolve()))
        print("Model:", self.model_path.name)
        print("Scaler:", self.scaler_path.name)
        print("Features:", self.feature_cols)
        print(f"light_thr: {self.light_thr} | fan_delta_scale: {self.fan_delta_scale}")

        # load model + scaler
        self.model = keras.models.load_model(self.model_path)
        self.scaler = load_scaler(self.scaler_path)

        # Heuristic for delta scaling (some trainings output normalized delta)
        # We'll detect on first predict call if needed.
        self._auto_delta_mode = True

    def _build_x(self, temperature, humidity, prev_fan, prev_light):
        # Build by feature_cols order
        feat_map = {
            "temperature": float(temperature),
            "humidity": float(humidity),
            "prev_fan": float(prev_fan),
            "prev_fan_group": float(prev_fan),   # compatibility
            "prev_light": float(prev_light),
            "prev_light_group": float(prev_light),
        }
        x = []
        for c in self.feature_cols:
            if c not in feat_map:
                raise KeyError(
                    f"Thiếu feature '{c}'. Code test này hiện hỗ trợ: temperature, humidity, prev_fan, prev_light.\n"
                    f"Feature hiện tại: {self.feature_cols}"
                )
            x.append(feat_map[c])

        x = np.array(x, dtype=np.float32).reshape(1, -1)
        return x

    def predict(self, temperature, humidity, prev_fan, prev_light):
        """
        Returns:
          fan_delta_real, light_prob, light_on_pred, new_fan
        """
        x = self._build_x(temperature, humidity, prev_fan, prev_light)

        # scale features
        xs = self.scaler.transform(x)

        # forward
        y = self.model.predict(xs, verbose=0)

        # Keras multi-output could return list or dict
        fan_delta = None
        light_prob = None

        if isinstance(y, dict):
            # try known names
            for k in ["fan_delta", "fan", "fan_out"]:
                if k in y:
                    fan_delta = float(np.array(y[k]).reshape(-1)[0])
                    break
            for k in ["light", "light_out"]:
                if k in y:
                    light_prob = float(np.array(y[k]).reshape(-1)[0])
                    break
        else:
            # assume list/tuple: [fan_delta, light]
            arrs = list(y) if isinstance(y, (list, tuple)) else [y]
            if len(arrs) >= 2:
                fan_delta = float(np.array(arrs[0]).reshape(-1)[0])
                light_prob = float(np.array(arrs[1]).reshape(-1)[0])
            else:
                raise RuntimeError("Model output không đúng dạng multi-output (cần 2 output: fan_delta và light).")

        if fan_delta is None or light_prob is None:
            raise RuntimeError(f"Không parse được output model. Raw output type={type(y)}")

        # -------- delta scaling heuristic --------
        # Nếu delta quá nhỏ (|delta| <= ~1.5) thì nhiều khả năng delta đang "normalized"
        # => convert về đơn vị speed bằng *99 (rồi * fan_delta_scale).
        # Nếu delta lớn hơn thì coi là đã là đơn vị speed.
        if self._auto_delta_mode:
            if abs(fan_delta) <= 1.5:
                # normalized delta
                fan_delta_real = fan_delta * 99.0 * self.fan_delta_scale
                delta_mode = "normalized*99"
            else:
                fan_delta_real = fan_delta * self.fan_delta_scale
                delta_mode = "real"
            # lock mode after first run (to keep consistent)
            self._auto_delta_mode = False
            self._delta_mode_used = delta_mode
        else:
            # use previously chosen mode
            if getattr(self, "_delta_mode_used", "real") == "normalized*99":
                fan_delta_real = fan_delta * 99.0 * self.fan_delta_scale
            else:
                fan_delta_real = fan_delta * self.fan_delta_scale

        # light decision
        light_on_pred = 1 if light_prob >= self.light_thr else 0

        # new fan
        new_fan = int(round(float(prev_fan) + fan_delta_real))
        new_fan = max(0, min(99, new_fan))

        return float(fan_delta_real), float(light_prob), int(light_on_pred), int(new_fan)

    def explain(self):
        mode = getattr(self, "_delta_mode_used", "auto")
        return {
            "features": self.feature_cols,
            "light_thr": self.light_thr,
            "fan_delta_scale": self.fan_delta_scale,
            "delta_mode": mode,
            "model_path": str(self.model_path),
            "scaler_path": str(self.scaler_path),
        }


# ---------------------- CLI ----------------------


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifacts", type=str, required=True, help="Path to artifacts folder (e.g. Backend/ai_control)")
    ap.add_argument("--temp", type=float, default=None)
    ap.add_argument("--hum", type=float, default=None)
    ap.add_argument("--prev_fan", type=float, default=None, help="0..99")
    ap.add_argument("--prev_light", type=float, default=None, help="0 or 1")
    ap.add_argument("--fan_scale", type=float, default=None, help="override fan_delta_scale")
    ap.add_argument("--light_thr", type=float, default=None, help="override light threshold (default from config)")
    ap.add_argument("--interactive", action="store_true", help="interactive test loop")
    return ap.parse_args()


def interactive_loop(policy: PolicyDeltaModel):
    print("\n=== INTERACTIVE MODE ===")
    print("Nhập 'q' để thoát.\n")

    # show config
    info = policy.explain()
    print("Policy info:", info)

    prev_fan = 0.0
    prev_light = 0.0

    while True:
        s = input("\nNhập temp hum (vd: 28.5 60) hoặc q: ").strip()
        if s.lower() in ["q", "quit", "exit"]:
            break
        try:
            t_str, h_str = s.split()
            temp = float(t_str)
            hum = float(h_str)
        except Exception:
            print("Sai format. Ví dụ: 28.5 60")
            continue

        s2 = input(f"prev_fan prev_light (enter dùng mặc định {prev_fan} {prev_light}): ").strip()
        if s2:
            try:
                pf, pl = s2.split()
                prev_fan = float(pf)
                prev_light = float(pl)
            except Exception:
                print("Sai format. Ví dụ: 30 1")
                continue

        fan_delta_real, light_prob, light_on, new_fan = policy.predict(
            temperature=temp, humidity=hum, prev_fan=prev_fan, prev_light=prev_light
        )

        print("\n--- AI OUTPUT ---")
        print(f"fan_delta_real: {fan_delta_real:+.2f}")
        print(f"new_fan:        {new_fan} (from prev_fan={prev_fan})")
        print(f"light_prob:     {light_prob:.3f}")
        print(f"light_pred:     {'ON' if light_on else 'OFF'} (thr={policy.light_thr})")

        # update previous state (simulate applying action)
        prev_fan = float(new_fan)
        prev_light = float(light_on)

    print("Bye.")


def main():
    args = parse_args()
    artifacts_dir = Path(args.artifacts)

    policy = PolicyDeltaModel(
        artifacts_dir=artifacts_dir,
        fan_scale_override=args.fan_scale,
        light_thr_override=args.light_thr,
    )

    if args.interactive:
        interactive_loop(policy)
        return

    # one-shot mode requires all inputs
    need = [args.temp, args.hum, args.prev_fan, args.prev_light]
    if any(v is None for v in need):
        print("\nThiếu input cho one-shot mode.")
        print("Dùng interactive:")
        print('  python test_ai_policy.py --artifacts "Backend/ai_control" --interactive')
        print("Hoặc nhập đủ:")
        print('  python test_ai_policy.py --artifacts "Backend/ai_control" --temp 28 --hum 60 --prev_fan 30 --prev_light 1')
        return

    fan_delta_real, light_prob, light_on, new_fan = policy.predict(
        temperature=args.temp,
        humidity=args.hum,
        prev_fan=args.prev_fan,
        prev_light=args.prev_light,
    )

    print("\n=== RESULT ===")
    print("Inputs:")
    print(f"  temp={args.temp} hum={args.hum} prev_fan={args.prev_fan} prev_light={args.prev_light}")
    print("Outputs:")
    print(f"  fan_delta_real={fan_delta_real:+.2f}")
    print(f"  new_fan={new_fan}")
    print(f"  light_prob={light_prob:.3f}  -> light_pred={'ON' if light_on else 'OFF'} (thr={policy.light_thr})")


if __name__ == "__main__":
    main()
