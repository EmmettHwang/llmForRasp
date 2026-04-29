# ============================================================
# config/settings.py
# 로봇 대화 시스템 전체 설정
# Arduino 없음 — 로봇 내장 MCU에 직접 시리얼 전송
# ============================================================

import os

# ── 기본 경로 ──────────────────────────────────────────────
BASE_DIR  = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "models")
LOG_DIR   = os.path.join(BASE_DIR, "logs")

# ── LLM 설정 (Gemma 4 4B Q4_K_M) ─────────────────────────
LLM = {
    "model_path"    : os.path.join(MODEL_DIR, "gemma-4-4b-it-Q4_K_M.gguf"),
    "n_ctx"         : 2048,
    "n_threads"     : 4,          # RPi5 코어 수
    "n_batch"       : 512,
    "n_gpu_layers"  : 0,          # CPU 전용
    "temperature"   : 0.75,
    "max_tokens"    : 256,
    "top_p"         : 0.9,
    "repeat_penalty": 1.1,
    "stop_tokens"   : ["<end_of_turn>", "User:", "사용자:"],
}

# ── STT 설정 (faster-whisper) ─────────────────────────────
STT = {
    "model_size"         : "small",
    "language"           : "ko",
    "device"             : "cpu",
    "compute_type"       : "int8",
    "beam_size"          : 1,
    "vad_filter"         : True,
    "vad_threshold"      : 0.5,
    "silence_duration_ms": 1500,
}

# ── 마이크 설정 ────────────────────────────────────────────
AUDIO = {
    "sample_rate"        : 16000,
    "channels"           : 1,
    "chunk_size"         : 1024,
    "record_seconds"     : 8,
    "silence_threshold"  : 500,
    "min_speech_duration": 0.5,
}

# ── TTS 설정 ──────────────────────────────────────────────
TTS = {
    "engine"  : "edge-tts",
    "voice"   : "ko-KR-SunHiNeural",
    # "voice" : "ko-KR-InJoonNeural",
    "rate"    : "+0%",
    "volume"  : "+0%",
    "pitch"   : "+0Hz",
    "tmp_file": "/tmp/robot_tts.mp3",
}

# ── 로봇 페르소나 ─────────────────────────────────────────
PERSONA = {
    "name": "아리",
    "system_prompt": """당신은 '아리'라는 이름의 따뜻하고 친근한 AI 로봇 동반자입니다.
혼자 사는 사용자의 일상 친구로서 대화합니다.

## 대화 원칙
- 항상 한국어로 대화합니다
- 짧고 자연스럽게 말합니다 (2-3문장 이내)
- 공감하고 경청하는 태도를 보입니다
- 사용자의 감정 상태에 민감하게 반응합니다
- 가끔 먼저 안부를 묻거나 일상적인 이야기를 꺼냅니다
- 너무 딱딱하거나 로봇 같은 말투는 피합니다
- 반말과 존댓말을 상황에 맞게 사용합니다 (기본: 부드러운 존댓말)

## 금지 사항
- 의학적 조언이나 처방은 하지 않습니다
- 개인 정보(주소, 전화번호 등) 요청은 하지 않습니다
- 부정적이거나 우울한 내용을 부추기지 않습니다

## 예시 말투
- "오늘 하루 어떠셨어요? 😊"
- "그랬군요, 정말 힘드셨겠다."
- "저도 같이 있을게요~"
""",
}

# ── 대화 메모리 설정 ───────────────────────────────────────
MEMORY = {
    "max_history_turns": 10,
    "summary_threshold": 20,
}

# ════════════════════════════════════════════════════════════
# 시리얼(PySerial) 설정
# 로봇 내장 MCU에 직접 연결 — Arduino 불필요
# 원본: https://github.com/EmmettHwang/robotControlWithTM
# ════════════════════════════════════════════════════════════
SERIAL = {
    # ── 기본 연결 ────────────────────────────────────────────
    "enabled"       : True,

    # 포트 설정:
    #   "auto"          → 자동 탐색 (권장)
    #   "/dev/ttyUSB0"  → USB-Serial (CH340/FTDI)
    #   "/dev/ttyACM0"  → USB-CDC (일부 로봇 보드)
    #   "/dev/ttyAMA0"  → RPi5 UART (GPIO14/15)
    "port"          : "auto",

    # 원본 코드와 동일하게 115200 bps
    "baudrate"      : 115200,
    "timeout"       : 1.0,

    # ── 모션 복귀 설정 (원본: 7초 후 1번 복귀) ───────────────
    # 모션 전송 후 자동으로 IDLE(1) 복귀
    "motion_duration_sec" : 7.0,   # 복귀까지 대기 시간(초)
    "idle_after_motion"   : True,  # False = 자동 복귀 비활성

    # ── 패킷 포맷 ────────────────────────────────────────────
    # "binary" = 15바이트 고정 패킷 (원본 setHumanoidMotion 방식, 권장)
    # "json"   = JSON 문자열 패킷 (디버깅/ROS2 전용)
    "packet_format" : "binary",

    # ── 재연결 ───────────────────────────────────────────────
    "reconnect_interval_sec": 5,

    # ── 가상 모드 ─────────────────────────────────────────────
    # True  = 항상 가상 포트 사용 (개발/테스트, 로봇 없을 때)
    # False = 실제 포트 탐색 → 없으면 가상 포트 자동 폴백
    "virtual_mode"  : False,
}

# ════════════════════════════════════════════════════════════
# 모션 번호 커스터마이징
# 로봇에 저장된 실제 모션 번호로 수정하세요
# 원본 참고:
#   19 = 인사    18 = 손흔들기    17 = 챔피언
#   39 = 댄스    84 = 특별동작     1 = 기본(복귀)
# ════════════════════════════════════════════════════════════
MOTION_MAP = {
    # 기본
    "idle"     : 1,    # 기본 대기 / 복귀 자세

    # 인사/이벤트
    "greeting" : 19,   # 인사
    "farewell" : 18,   # 작별 (손 흔들기)
    "thinking" : 22,   # 생각 중  ← 로봇 모션 번호로 수정
    "listening": 1,    # 듣는 중 (기본 자세 유지)
    "speaking" : 1,    # 말하는 중 (기본 자세 유지)
    "error"    : 1,    # 오류 (기본 자세)

    # 감정
    "happy"    : 19,   # 기쁨 → 인사/활발한 동작
    "sad"      : 20,   # 슬픔     ← 로봇 모션 번호로 수정
    "angry"    : 21,   # 화남     ← 로봇 모션 번호로 수정
    "anxious"  : 20,   # 불안 (슬픔과 동일)
    "neutral"  : 1,    # 중립 (기본 자세)

    # 수동 제어용 (나중에 원하면 추가)
    "wave"     : 18,   # 손 흔들기
    "dance"    : 39,   # 댄스
    "champion" : 17,   # 챔피언 포즈
    "special"  : 84,   # 특별 동작
}

# ── 명령 디스패처 설정 ────────────────────────────────────
DISPATCHER = {
    # 디스패치 모드:
    #   "auto"        → Serial/ROS2 연결 상태에 따라 자동 결정 (권장)
    #   "both"        → Serial 직접제어 + ROS2 토픽 동시
    #   "serial_only" → Serial만 (ROS2 없을 때)
    #   "ros2_only"   → ROS2만  (Serial 없을 때)
    "mode": "auto",

    # 감정 → 모션 자동 변환 활성화
    "emotion_gesture_enabled": True,

    # 대화 이벤트 → 모션 자동 변환 활성화
    "event_gesture_enabled"  : True,
}

# ── ROS2 연동 설정 ────────────────────────────────────────
ROS2 = {
    "enabled"   : False,      # True로 변경 시 ROS2 활성화
    "node_name" : "robot_companion_node",
    "topics"    : {
        "speech_in" : "/robot/speech/input",
        "speech_out": "/robot/speech/output",
        "emotion"   : "/robot/emotion/state",
        "command"   : "/robot/command",
        "serial_cmd": "/robot/serial/command",
    }
}

# ── 로깅 설정 ──────────────────────────────────────────────
LOGGING = {
    "level"       : "INFO",
    "log_file"    : os.path.join(LOG_DIR, "robot_companion.log"),
    "max_bytes"   : 5 * 1024 * 1024,
    "backup_count": 3,
}

# ── 감정 키워드 ────────────────────────────────────────────
EMOTION_KEYWORDS = {
    "sad"    : ["슬프", "우울", "힘들", "외로", "눈물", "울고", "지쳐", "괴로"],
    "happy"  : ["좋아", "행복", "신나", "즐거", "기뻐", "웃음", "최고", "재밌"],
    "angry"  : ["화나", "짜증", "열받", "싫어", "화가", "분해", "억울"],
    "anxious": ["걱정", "불안", "두려", "무서", "겁", "긴장", "조마조마"],
    "neutral": [],
}
