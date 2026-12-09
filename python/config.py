import os
import socket
import struct


def resolve_host_gateway() -> str:
    env_host = os.environ.get("LLM_HOST")
    if env_host:
        return env_host.strip()
    try:
        with open("/proc/net/route", "r", encoding="utf-8") as route_file:
            for line in route_file.readlines()[1:]:
                fields = line.strip().split()
                if len(fields) >= 3 and fields[1] == "00000000":
                    gateway_int = int(fields[2], 16)
                    return socket.inet_ntoa(struct.pack("<L", gateway_int))
    except OSError:
        pass
    return "172.20.0.1"


LLM_HOST = resolve_host_gateway()
LLM_URL = f"http://{LLM_HOST}:8081/v1/chat/completions"
LLM_MODEL = "qwen3.5-0.8b"
LLM_TIMEOUT_SEC = 180
LLM_MAX_TOKENS = 64

ENV_CAMERA_INDEX = os.environ.get("CAMERA_INDEX")

# Resolucao mantida em 480p (640x480) para captura e exibicao web
CAM_WIDTH = 640
CAM_HEIGHT = 480
STREAM_JPEG_QUALITY = 65

# Proporcao 4:3 em multiplos exatos de 28 (48 tokens visuais)
VLM_IMG_SIZE = (224, 168)
VLM_JPEG_QUALITY = 70

FLASK_HOST = "0.0.0.0"
FLASK_PORT = 7000

# Controla se o disparo automatico pelo sensor do mouse esta ativo ao iniciar
DEFAULT_CONTINUOUS = True

# Parametros do sensor de movimento via mouse USB (/dev/input/mice)
MOUSE_DEVICE = os.environ.get("MOUSE_DEVICE", "/dev/input/mice")
DEFAULT_SENSITIVITY_PCT = 50
MIN_MOTION_THRESHOLD = 10.0     # 100% de sensibilidade (movimento minimo)
MAX_MOTION_THRESHOLD = 250.0    # 1% de sensibilidade (exige movimento amplo)
MOTION_WINDOW_SEC = 0.30        # Janela de acumulacao de deslocamento
STABILIZATION_DELAY_SEC = 0.80  # Pausa para o objeto estabilizar antes da foto
TRIGGER_COOLDOWN_SEC = 4.0      # Intervalo minimo entre disparos consecutivos

LOG_CSV_PATH = os.environ.get("LOG_CSV_PATH", "data/recycling_log.csv")

SYSTEM_PROMPT = (
    "Smart recycling inspector. Identify the main waste item in front of the camera "
    "and classify it into one category: plastic, paper, glass, metal, organic, or reject. "
    "Paper or packaging that is visibly dirty, greasy, or food-stained must be reject. "
    "Reply ONLY JSON: "
    '{"item":"max 4 words","category":"plastic|paper|glass|metal|organic|reject",'
    '"recyclable":true|false,"reason":"max 8 words"}.'
)

CATEGORY_TO_CODE = {
    "idle": 0.0,
    "plastic": 1.0,
    "paper": 2.0,
    "glass": 3.0,
    "metal": 4.0,
    "organic": 5.0,
    "reject": 6.0,
}

CATEGORY_LABELS_PT = {
    "idle": "Aguardando",
    "plastic": "Plástico",
    "paper": "Papel",
    "glass": "Vidro",
    "metal": "Metal",
    "organic": "Orgânico",
    "reject": "Rejeito",
    "error": "Erro",
    "camera_error": "Erro de Câmera",
    "invalid": "Inválido",
}

CATEGORY_DESCRIPTIONS = {
    "plastic": "Material plástico encaminhado para reciclagem.",
    "paper": "Papel ou papelão limpo encaminhado para reciclagem.",
    "glass": "Recipiente ou objeto de vidro reciclável.",
    "metal": "Lata ou componente metálico reciclável.",
    "organic": "Resíduo orgânico destinado a compostagem ou coleta orgânica.",
    "reject": "Material contaminado ou não reciclável (rejeito).",
}

