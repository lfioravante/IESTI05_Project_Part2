import math
import os
import select
import struct
import threading
import time

from config import (
    MOTION_WINDOW_SEC,
    MOUSE_DEVICE,
    STABILIZATION_DELAY_SEC,
    TRIGGER_COOLDOWN_SEC,
)


class MouseMotionSensor:
    def __init__(self, classifier, state, device_path: str = MOUSE_DEVICE) -> None:
        self._classifier = classifier
        self._state = state
        self._device_path = device_path
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._worker, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _trigger_inference(self) -> None:
        result = self._classifier.classify(
            source="mouse-sensor",
            non_blocking=True,
        )
        print(
            f"[Mouse-Trigger] category={result.get('category')} "
            f"({result.get('code')}) em {result.get('latency_ms')} ms | "
            f"{result.get('reason')}",
            flush=True,
        )

    @staticmethod
    def _drain_buffer(fd: int) -> None:
        while True:
            ready, _, _ = select.select([fd], [], [], 0)
            if not ready:
                break
            try:
                if not os.read(fd, 3):
                    break
            except BlockingIOError:
                break

    def _worker(self) -> None:
        fd = None
        accumulated = 0.0
        window_start = time.monotonic()
        last_trigger = 0.0

        while not self._stop_event.is_set():
            if fd is None:
                try:
                    fd = os.open(self._device_path, os.O_RDONLY | os.O_NONBLOCK)
                    self._state.set_mouse_connected(True)
                    print(
                        f"[Mouse] Sensor optico ativo em {self._device_path}",
                        flush=True,
                    )
                except OSError as exc:
                    self._state.set_mouse_connected(False)
                    print(
                        f"[Mouse] Aguardando {self._device_path} ({exc})...",
                        flush=True,
                    )
                    time.sleep(3.0)
                    continue

            now = time.monotonic()
            if now - window_start >= MOTION_WINDOW_SEC:
                accumulated = 0.0
                window_start = now

            try:
                ready, _, _ = select.select([fd], [], [], 0.1)
                if not ready:
                    continue
                raw = os.read(fd, 3)
                if len(raw) < 3:
                    continue
            except OSError as exc:
                print(f"[Mouse] Dispositivo desconectado ({exc}).", flush=True)
                os.close(fd)
                fd = None
                self._state.set_mouse_connected(False)
                time.sleep(1.0)
                continue

            _, dx, dy = struct.unpack("bbb", raw)
            accumulated += math.hypot(dx, dy)
            self._state.update_motion(accumulated)

            threshold = self._state.get_motion_threshold()
            in_cooldown = (now - last_trigger) < TRIGGER_COOLDOWN_SEC

            if (
                self._state.is_continuous()
                and not self._state.is_busy()
                and not in_cooldown
                and accumulated >= threshold
            ):
                print(
                    f"[Mouse] Movimento detectado ({accumulated:.1f} >= {threshold:.1f}). "
                    f"Aguardando estabilizacao ({STABILIZATION_DELAY_SEC}s)...",
                    flush=True,
                )
                accumulated = 0.0
                time.sleep(STABILIZATION_DELAY_SEC)
                self._drain_buffer(fd)
                last_trigger = time.monotonic()

                threading.Thread(
                    target=self._trigger_inference,
                    daemon=True,
                ).start()

        if fd is not None:
            os.close(fd)

