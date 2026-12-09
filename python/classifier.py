import json
import re
import threading
import time
import requests

from config import (
    CATEGORY_DESCRIPTIONS,
    CATEGORY_LABELS_PT,
    CATEGORY_TO_CODE,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_TIMEOUT_SEC,
    LLM_URL,
    SYSTEM_PROMPT,
)

CONTAMINATION_TERMS = (
    "greasy",
    "oily",
    "dirty",
    "food stain",
    "soiled",
    "contaminated",
    "tissue",
    "napkin",
    "diaper",
    "gordura",
    "engordurado",
    "sujo",
    "guardanapo",
    "fralda",
)

CATEGORY_KEYWORDS = {
    "plastic": ("plastic", "pet", "bottle", "cup", "bag", "wrapper", "plastico", "garrafa pet", "copo"),
    "paper": ("paper", "cardboard", "box", "newspaper", "carton", "papel", "papelao", "cartao", "caixa"),
    "glass": ("glass", "jar", "wine bottle", "vidro", "frasco", "pote de vidro"),
    "metal": ("metal", "aluminum", "aluminium", "can", "tin", "foil", "lata", "aluminio", "ferro"),
    "organic": ("organic", "fruit", "peel", "food", "banana", "apple", "leaf", "organico", "casca", "comida"),
    "reject": ("reject", "trash", "landfill", "non-recyclable", "styrofoam", "rejeito", "lixo comum", "isopor"),
}


class VisionClassifier:
    def __init__(self, camera, state) -> None:
        self._camera = camera
        self._state = state
        self._session = requests.Session()
        self._inference_lock = threading.Lock()

    @staticmethod
    def _parse_bool(value) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return value != 0
        if isinstance(value, str):
            return value.strip().lower() in ("true", "1", "yes", "sim")
        return False

    @classmethod
    def _infer_category_from_text(cls, text_lower: str) -> str:
        if any(term in text_lower for term in CONTAMINATION_TERMS):
            return "reject"
        for category, terms in CATEGORY_KEYWORDS.items():
            if any(term in text_lower for term in terms):
                return category
        return ""

    @classmethod
    def parse_verdict(cls, raw_text: str) -> tuple[float, str, bool, str, str]:
        cleaned = raw_text.strip()
        data = None

        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                data = parsed
        except json.JSONDecodeError:
            match = re.search(r"\{.*?\}", cleaned, re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                    if isinstance(parsed, dict):
                        data = parsed
                except json.JSONDecodeError:
                    data = None

        item = ""
        reason = ""
        category = ""
        recyclable = None

        if data is not None:
            item = str(data.get("item") or data.get("object") or "").strip()[:60]
            reason = str(data.get("reason") or data.get("scene") or "").strip()[:120]
            raw_cat = str(data.get("category") or "").strip().lower()
            m_cat = re.search(r"\b(plastic|paper|glass|metal|organic|reject)\b", raw_cat)
            category = m_cat.group(1) if m_cat else ""
            if "recyclable" in data:
                recyclable = cls._parse_bool(data.get("recyclable"))
        else:
            reason = cleaned[:120]
            m_cat = re.search(r"\b(plastic|paper|glass|metal|organic|reject)\b", cleaned.lower())
            category = m_cat.group(1) if m_cat else ""

        combined_lower = f"{item} {reason}".lower()
        if any(term in combined_lower for term in CONTAMINATION_TERMS):
            category = "reject"
        elif not category:
            category = cls._infer_category_from_text(combined_lower)

        if category not in CATEGORY_TO_CODE or category == "idle":
            return -1.0, "invalid", False, item or "Desconhecido", f"Saída inesperada: {cleaned[:60]}"

        if recyclable is None:
            recyclable = category in ("plastic", "paper", "glass", "metal")
        elif category in ("organic", "reject"):
            recyclable = False

        final_item = item if item else CATEGORY_LABELS_PT[category]
        final_reason = reason if reason else CATEGORY_DESCRIPTIONS[category]
        return CATEGORY_TO_CODE[category], category, recyclable, final_item, final_reason

    def classify(
        self,
        image_b64: str | None = None,
        source: str = "web",
        non_blocking: bool = False,
        **_ignored,
    ) -> dict:
        acquired = self._inference_lock.acquire(blocking=not non_blocking)
        if not acquired:
            return self._state.get_status()

        try:
            vlm_b64 = (
                self._camera.get_vlm_frame_base64()
                if image_b64 is None
                else self._camera.encode_uploaded_base64(image_b64)
            )

            if not vlm_b64:
                return self._state.update_result(
                    {
                        "code": -1.0,
                        "category": "camera_error",
                        "category_label": CATEGORY_LABELS_PT["camera_error"],
                        "recyclable": False,
                        "item": "--",
                        "reason": "Câmera ainda não forneceu quadro válido.",
                        "latency_ms": 0.0,
                        "source": source,
                    }
                )

            # Sinaliza inferencia ativa para pausar a camera e o disparo do mouse
            self._state.set_busy(True)

            user_text = (
                "Identify the waste item shown and classify it for recycling "
                "(plastic, paper, glass, metal, organic, or reject). Return JSON only."
            )

            req_body = {
                "model": LLM_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_text},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{vlm_b64}"},
                            },
                        ],
                    },
                ],
                "max_tokens": LLM_MAX_TOKENS,
                "temperature": 0.0,
                "cache_prompt": True,
                "response_format": {"type": "json_object"},
            }

            t0 = time.perf_counter()
            try:
                response = self._session.post(
                    LLM_URL, json=req_body, timeout=LLM_TIMEOUT_SEC
                )
                response.raise_for_status()
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                raw_content = response.json()["choices"][0]["message"]["content"]
                print(f"[VLM-RAW] {raw_content}", flush=True)
                code, category, recyclable, item, reason = self.parse_verdict(raw_content)
                result = {
                    "code": code,
                    "category": category,
                    "category_label": CATEGORY_LABELS_PT.get(category, category),
                    "recyclable": recyclable,
                    "item": item,
                    "reason": reason,
                    "latency_ms": latency_ms,
                    "source": source,
                }
            except Exception as exc:
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                print(f"[VLM-ERR] {exc}", flush=True)
                result = {
                    "code": -1.0,
                    "category": "error",
                    "category_label": CATEGORY_LABELS_PT["error"],
                    "recyclable": False,
                    "item": "--",
                    "reason": str(exc),
                    "latency_ms": latency_ms,
                    "source": source,
                }

            return self._state.update_result(result)
        finally:
            self._state.set_busy(False)
            self._inference_lock.release()

