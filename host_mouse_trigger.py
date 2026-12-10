import glob
import math
import os
import select
import struct
import time
import requests

API_BASE = os.environ.get("APP_API_URL", "http://127.0.0.1:7000")
MOUSE_DEVICE = os.environ.get("MOUSE_DEVICE", "")

MOTION_WINDOW_SEC = 0.50
STABILIZATION_DELAY_SEC = 0.80
TRIGGER_COOLDOWN_SEC = 4.0
STATUS_POLL_SEC = 1.0
MOTION_LOG_INTERVAL_SEC = 0.25

EVENT_STRUCT = struct.Struct("llHHi")
EVENT_SIZE = EVENT_STRUCT.size
EV_SYN = 0x00
SYN_REPORT = 0x00
EV_REL = 0x02
REL_X = 0x00
REL_Y = 0x01


def resolve_mouse_device() -> str | None:
    if MOUSE_DEVICE:
        return MOUSE_DEVICE if os.path.exists(MOUSE_DEVICE) else None
    matches = sorted(glob.glob("/dev/input/by-id/*-event-mouse"))
    return matches[0] if matches else None


def drain_buffer(fd: int) -> None:
    while True:
        ready, _, _ = select.select([fd], [], [], 0)
        if not ready:
            break
        try:
            if not os.read(fd, EVENT_SIZE * 32):
                break
        except BlockingIOError:
            break


def main() -> None:
    session = requests.Session()
    fd = None
    accumulated = 0.0
    frame_dx = 0
    frame_dy = 0
    window_start = time.monotonic()
    last_poll = 0.0
    last_trigger = 0.0
    last_motion_log = 0.0

    threshold = 130.0
    last_reported_threshold = None
    continuous_enabled = True
    is_busy = False

    print(
        f"[Host-Mouse] Iniciando monitor -> API={API_BASE} | EVENT_SIZE={EVENT_SIZE} bytes",
        flush=True,
    )

    while True:
        if fd is None:
            dev_path = resolve_mouse_device()
            if not dev_path:
                print("[Host-Mouse] Aguardando mouse USB...", flush=True)
                time.sleep(2.0)
                continue
            try:
                fd = os.open(dev_path, os.O_RDONLY | os.O_NONBLOCK)
                print(f"[Host-Mouse] Mouse aberto em {dev_path}", flush=True)
            except OSError as exc:
                print(f"[Host-Mouse] Erro ao abrir {dev_path}: {exc}", flush=True)
                time.sleep(2.0)
                continue

        now = time.monotonic()

        if now - last_poll >= STATUS_POLL_SEC:
            last_poll = now
            try:
                resp = session.get(f"{API_BASE}/api/status", timeout=2.0)
                if resp.ok:
                    st = resp.json()
                    threshold = float(st.get("motion_threshold", threshold))
                    continuous_enabled = bool(st.get("continuous_enabled", True))
                    is_busy = bool(st.get("busy", False))
                    if threshold != last_reported_threshold:
                        last_reported_threshold = threshold
                        print(
                            f"[Host-Mouse] Status API -> sensibilidade={st.get('sensitivity_pct')}% "
                            f"| limiar={threshold:.1f} | disparo_auto={continuous_enabled}",
                            flush=True,
                        )
                session.post(
                    f"{API_BASE}/api/mouse-heartbeat",
                    json={"connected": True, "last_motion": round(accumulated, 1)},
                    timeout=1.5,
                )
            except requests.RequestException as exc:
                print(f"[Host-Mouse] Aviso de comunicacao com API: {exc}", flush=True)

        if now - window_start >= MOTION_WINDOW_SEC:
            accumulated = 0.0
            window_start = now

        try:
            ready, _, _ = select.select([fd], [], [], 0.1)
            if not ready:
                continue
            data = os.read(fd, EVENT_SIZE * 16)
            if not data:
                continue
        except OSError as exc:
            print(f"[Host-Mouse] Mouse desconectado ({exc}).", flush=True)
            os.close(fd)
            fd = None
            time.sleep(1.0)
            continue

        moved = False
        usable_len = len(data) - (len(data) % EVENT_SIZE)
        for offset in range(0, usable_len, EVENT_SIZE):
            _, _, ev_type, ev_code, ev_value = EVENT_STRUCT.unpack_from(data, offset)
            if ev_type == EV_REL:
                if ev_code == REL_X:
                    frame_dx += ev_value
                elif ev_code == REL_Y:
                    frame_dy += ev_value
            elif ev_type == EV_SYN and ev_code == SYN_REPORT:
                if frame_dx != 0 or frame_dy != 0:
                    accumulated += math.hypot(frame_dx, frame_dy)
                    frame_dx = 0
                    frame_dy = 0
                    moved = True

        if moved and (now - last_motion_log >= MOTION_LOG_INTERVAL_SEC):
            last_motion_log = now
            print(
                f"[Host-Mouse] Movimento lido: acumulado={accumulated:.1f} / limiar={threshold:.1f} "
                f"(auto={continuous_enabled}, ocupado={is_busy})",
                flush=True,
            )

        in_cooldown = (now - last_trigger) < TRIGGER_COOLDOWN_SEC
        if continuous_enabled and not is_busy and not in_cooldown and accumulated >= threshold:
            print(
                f"[Host-Mouse] DISPARO: {accumulated:.1f} >= {threshold:.1f}. "
                f"Estabilizando ({STABILIZATION_DELAY_SEC}s)...",
                flush=True,
            )
            accumulated = 0.0
            frame_dx = 0
            frame_dy = 0
            time.sleep(STABILIZATION_DELAY_SEC)
            drain_buffer(fd)
            last_trigger = time.monotonic()

            try:
                is_busy = True
                res = session.post(
                    f"{API_BASE}/classify-camera",
                    json={"source": "mouse-sensor"},
                    timeout=185.0,
                )
                print(
                    f"[Host-Mouse] Classificacao concluida (HTTP {res.status_code}): {res.text[:160]}",
                    flush=True,
                )
            except requests.RequestException as exc:
                print(f"[Host-Mouse] Falha ao acionar classificacao: {exc}", flush=True)
            finally:
                is_busy = False
                drain_buffer(fd)
                last_trigger = time.monotonic()


if __name__ == "__main__":
    main()

