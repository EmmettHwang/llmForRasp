# 🤖 로봇 대화 시스템 - 아리 (ARI)
### 라즈베리파이5 + Gemma 4 로컬 LLM 기반 음성 대화 로봇

> 혼자 사는 분을 위한 AI 음성 대화 로봇 동반자  
> 인터넷/클라우드 API 없이 **완전 오프라인** 동작  
> PySerial(하드웨어 직접 제어) + ROS2(토픽 연동) **동시 병행 지원**

---

## 📋 목차

1. [프로젝트 개요](#1-프로젝트-개요)
2. [시스템 아키텍처](#2-시스템-아키텍처)
3. [파일 구조](#3-파일-구조)
4. [하드웨어 요구사항](#4-하드웨어-요구사항)
5. [소프트웨어 스택](#5-소프트웨어-스택)
6. [설치 방법](#6-설치-방법)
7. [설정 방법](#7-설정-방법)
8. [실행 방법](#8-실행-방법)
9. [모듈 상세 설명](#9-모듈-상세-설명)
10. [시리얼 통신 프로토콜](#10-시리얼-통신-프로토콜)
11. [ROS2 토픽 연동](#11-ros2-토픽-연동)
12. [PySerial + ROS2 병행 사용](#12-pyserial--ros2-병행-사용)
13. [Arduino 펌웨어](#13-arduino-펌웨어)
14. [성능 및 리소스](#14-성능-및-리소스)
15. [문제 해결](#15-문제-해결)
16. [개발 로드맵](#16-개발-로드맵)

---

## 1. 프로젝트 개요

### 🎯 목적
혼자 생활하는 분들을 위해 **일상 대화 상대**가 되어주는 AI 로봇 동반자입니다.  
클라우드 API에 의존하지 않고 라즈베리파이5 위에서 **완전 오프라인**으로 동작합니다.

### ✨ 주요 특징

| 특징 | 설명 |
|------|------|
| **완전 오프라인** | 인터넷 없이 동작 (모델 다운로드는 최초 1회만) |
| **한국어 특화** | STT·LLM·TTS 전 과정 한국어 최적화 |
| **감정 인식** | 사용자 감정(슬픔/기쁨/화남/불안) 자동 감지 → 공감 응답 |
| **음성 I/O** | 마이크 입력 → STT → LLM → TTS → 스피커 출력 |
| **이중 제어** | PySerial 하드웨어 직접 제어 + ROS2 토픽 동시 사용 |
| **가상 모드** | 하드웨어 없이도 테스트/개발 가능 |
| **자동 재연결** | 시리얼 연결 끊김 시 자동 재연결 |

### 💬 대화 예시

```
🤖 아리: 안녕하세요! 오늘도 좋은 하루 시작해요 😊
👤 사용자: 아리야, 오늘 너무 힘들었어...
🤖 아리: 많이 힘드셨군요. 제가 여기 있으니 편하게 이야기해요.
         오늘 어떤 일이 있었나요?
👤 사용자: 회사에서 실수를 했어
🤖 아리: 누구나 실수를 할 수 있어요. 그게 성장의 발판이 되기도 하니까요.
         너무 자책하지 마세요 🤗
```

---

## 2. 시스템 아키텍처

### 전체 파이프라인

```
┌─────────────────────────────────────────────────────────────────┐
│                    라즈베리파이 5 (16GB)                         │
│                                                                   │
│  🎤 마이크                                                        │
│     ↓                                                             │
│  ┌──────────┐    ┌────────────────────┐    ┌──────────────────┐  │
│  │  STT     │    │  ConversationMgr   │    │  LLM Module      │  │
│  │ faster-  │ →  │  - Wake word 제거  │ →  │  Gemma 4 4B      │  │
│  │ whisper  │    │  - 감정 감지       │    │  (Q4_K_M GGUF)   │  │
│  │ (small)  │    │  - 대화 흐름 제어  │    │  llama-cpp       │  │
│  └──────────┘    └────────────────────┘    └──────────────────┘  │
│                                                    ↓              │
│                                           ┌─────────────────┐    │
│                                           │  CommandDispatcher│   │
│                                           │  (단일 진입점)   │    │
│                                           └────────┬────────┘    │
│                           ┌────────────────────────┤             │
│                           ↓                        ↓             │
│                  ┌─────────────────┐    ┌──────────────────┐     │
│                  │ SerialController│    │   ROS2Bridge     │     │
│                  │  (PySerial)     │    │  (선택적 활성화)  │     │
│                  │  TX/RX 스레드   │    │  토픽 퍼블리시   │     │
│                  │  Watchdog 재연결│    │  서브스크라이브  │     │
│                  └───────┬─────────┘    └──────────────────┘     │
│                          ↓                                        │
│                  ┌───────────────┐                                │
│                  │  TTS Module   │                                │
│                  │  edge-tts     │                                │
│                  │  (한국어 여성) │                                │
│                  └───────────────┘                                │
│                          ↓                                        │
│                       🔊 스피커                                   │
└─────────────────────────────────────────────────────────────────┘
          ↕ USB / UART                    ↕ ROS2 토픽
   ┌──────────────┐              ┌──────────────────────┐
   │  Arduino /   │              │  외부 ROS2 노드      │
   │  ESP32 MCU   │              │  (내비게이션, 비전 등) │
   │  서보/모터   │              └──────────────────────┘
   │  LED RGB     │
   └──────────────┘
```

### CommandDispatcher 동작 모드

| 모드 | 설명 | 사용 시기 |
|------|------|----------|
| `auto` | Serial/ROS2 연결 상태에 따라 자동 결정 | **권장** (기본값) |
| `both` | Serial 하드웨어 제어 + ROS2 토픽 동시 전송 | 실제 로봇 + ROS2 동시 |
| `serial_only` | PySerial 하드웨어만 직접 제어 | ROS2 없을 때 |
| `ros2_only` | ROS2 토픽만 발행 | 시리얼 없을 때 |

---

## 3. 파일 구조

```
robot_companion/
│
├── main.py                    # 🚀 메인 앱 진입점 (전체 파이프라인 통합)
├── run.sh                     # 실행 스크립트 (옵션 지원)
├── install.sh                 # 자동 설치 스크립트
├── requirements.txt           # Python 패키지 목록
├── test_modules.py            # 전체 모듈 테스트 (하드웨어 없이 실행 가능)
│
├── config/
│   ├── __init__.py
│   └── settings.py            # ⚙️  전체 설정 파일 (여기서 모든 것 조정)
│
├── modules/
│   ├── __init__.py
│   ├── stt_module.py          # 🎤 음성인식 (faster-whisper, 한국어, VAD)
│   ├── llm_module.py          # 🧠 언어모델 (Gemma 4 4B, llama-cpp-python)
│   ├── tts_module.py          # 🔊 음성합성 (edge-tts + pyttsx3 폴백)
│   ├── conversation_manager.py # 💬 대화 흐름 제어 (감정/이벤트/Wake word)
│   ├── robot_commands.py      # 📦 명령 상수 + 시리얼 패킷 프로토콜 정의
│   ├── serial_controller.py   # 🔌 PySerial 시리얼 제어 (TX/RX 스레드, Watchdog)
│   ├── command_dispatcher.py  # 🎛️  Serial + ROS2 통합 명령 라우터
│   └── ros2_bridge.py         # 📡 ROS2 토픽 브릿지 (선택적 활성화)
│
├── models/
│   └── gemma-4-4b-it-Q4_K_M.gguf  # LLM 모델 (install.sh로 자동 다운로드)
│
├── arduino/
│   └── robot_controller.ino   # 🤖 Arduino 펌웨어 (서보/모터/LED 제어)
│
└── logs/
    └── robot_companion.log    # 로그 파일 (자동 로테이션)
```

---

## 4. 하드웨어 요구사항

### 필수 하드웨어

| 항목 | 사양 | 비고 |
|------|------|------|
| **Raspberry Pi 5** | 16GB RAM | 8GB도 가능 (1B 모델 권장) |
| **스토리지** | NVMe SSD 64GB 이상 | microSD는 속도 부족 |
| **마이크** | USB 마이크 또는 USB 사운드카드 | 노이즈 캔슬링 권장 |
| **스피커** | USB 스피커 또는 3.5mm 출력 | |
| **전원** | 5V 5A USB-C | 공식 전원 어댑터 권장 |

### 선택 하드웨어 (로봇 제어)

| 항목 | 예시 | 비고 |
|------|------|------|
| **MCU 보드** | Arduino Uno/Nano/Mega, ESP32 | 시리얼 통신용 |
| **서보 모터** | SG90, MG996R | 머리/팔/손 동작 |
| **DC 모터** | L298N + DC 모터 | 이동 제어 |
| **RGB LED** | WS2812B 또는 개별 RGB | 감정 상태 표시 |
| **연결** | USB-Serial 케이블 (CH340/FTDI) | RPi → Arduino |

### 하드웨어 연결 (Arduino ↔ RPi5)

```
방법 1: USB 연결 (권장, 간단)
  RPi5 USB-A ──────── Arduino USB 포트
  포트: /dev/ttyUSB0 또는 /dev/ttyACM0

방법 2: UART 직결 (GPIO)
  RPi5 GPIO14 (TXD) ──── Arduino RX
  RPi5 GPIO15 (RXD) ──── Arduino TX
  RPi5 GND           ──── Arduino GND
  포트: /dev/ttyAMA0
  주의: 전압 레벨 확인 (RPi5: 3.3V, Arduino Uno: 5V → 레벨 쉬프터 필요)
```

---

## 5. 소프트웨어 스택

```
Python 3.11+ (가상환경 권장)
│
├── llama-cpp-python     # Gemma 4 GGUF 추론 엔진 (OpenBLAS 가속)
├── faster-whisper       # STT - Whisper 모델 (CPU int8 최적화)
├── edge-tts             # TTS - Microsoft 한국어 음성 (온라인)
├── pyttsx3              # TTS 폴백 - 오프라인 음성 합성
├── PyAudio              # 마이크 입력
├── pygame               # 오디오 재생 폴백
├── pyserial             # 시리얼 통신 (로봇 MCU 제어)
└── rclpy (선택)         # ROS2 Python 바인딩 (별도 설치)

시스템:
├── mpg123 / mpg321      # MP3 오디오 재생
├── OpenBLAS             # llama.cpp 수치연산 가속
└── ffmpeg               # 오디오 변환
```

---

## 6. 설치 방법

### 방법 A: 자동 설치 (권장)

```bash
# 저장소 클론
git clone https://github.com/yourname/robot_companion.git
cd robot_companion

# 자동 설치 실행 (~20~30분 소요)
sudo bash install.sh
```

`install.sh`가 자동으로 처리하는 작업:
1. 시스템 패키지 설치 (portaudio, ffmpeg, mpg123, OpenBLAS, cmake 등)
2. CPU governor → performance 설정
3. GPU 메모리 → 16MB 설정 (LLM용 RAM 확보)
4. 시리얼 포트 권한 설정 (`dialout` 그룹, udev rules)
5. Python 가상환경 생성
6. llama-cpp-python OpenBLAS 가속 빌드
7. Gemma 4 4B 모델 자동 다운로드 (~2.5GB)
8. 모듈 테스트 자동 실행

### 방법 B: 수동 설치

```bash
# 1. 시스템 패키지
sudo apt-get update
sudo apt-get install -y \
    python3 python3-pip python3-venv python3-dev \
    portaudio19-dev libportaudio2 \
    ffmpeg mpg123 \
    libopenblas-dev cmake build-essential

# 2. 시리얼 포트 권한
sudo usermod -aG dialout $USER
# (재로그인 필요)

# 3. 가상환경 생성
python3 -m venv venv
source venv/bin/activate

# 4. 기본 패키지 설치
pip install faster-whisper PyAudio edge-tts pyttsx3 pygame pyserial numpy

# 5. llama-cpp-python (OpenBLAS 가속 빌드 - 5~15분)
CMAKE_ARGS="-DLLAMA_BLAS=ON -DLLAMA_BLAS_VENDOR=OpenBLAS" \
    pip install llama-cpp-python --no-binary llama-cpp-python

# 6. 모델 다운로드 (~2.5GB)
mkdir -p models
pip install huggingface-hub
python3 -c "
from huggingface_hub import hf_hub_download
hf_hub_download(
    repo_id='bartowski/google_gemma-3-4b-it-GGUF',
    filename='google_gemma-3-4b-it-Q4_K_M.gguf',
    local_dir='./models'
)
"
```

### 모델 파일 수동 다운로드

인터넷이 느리거나 자동 다운로드가 실패하면:

```bash
# wget 직접 다운로드
wget -O models/gemma-4-4b-it-Q4_K_M.gguf \
  "https://huggingface.co/bartowski/google_gemma-3-4b-it-GGUF/resolve/main/google_gemma-3-4b-it-Q4_K_M.gguf"
```

---

## 7. 설정 방법

모든 설정은 `config/settings.py` 파일에서 관리합니다.

### 기본 설정 확인

```python
# config/settings.py

# ── LLM 설정 ──────────────────────────────────────────────
LLM = {
    "model_path"  : "models/gemma-4-4b-it-Q4_K_M.gguf",
    "n_ctx"       : 2048,     # 컨텍스트 길이 (늘리면 RAM↑)
    "n_threads"   : 4,        # RPi5 코어 수
    "temperature" : 0.75,     # 창의성 (0.0~1.0)
    "max_tokens"  : 256,      # 응답 최대 길이
}

# ── STT 설정 ──────────────────────────────────────────────
STT = {
    "model_size"  : "small",  # tiny(빠름) / small(균형) / medium(정확)
    "language"    : "ko",
}

# ── TTS 설정 ──────────────────────────────────────────────
TTS = {
    "voice" : "ko-KR-SunHiNeural",   # 여성 음성
    # "voice": "ko-KR-InJoonNeural",  # 남성 음성
    "rate"  : "+0%",                  # 속도 (-20%~+20%)
}

# ── 페르소나 ─────────────────────────────────────────────
PERSONA = {
    "name": "아리",            # 로봇 이름 (Wake word에도 적용)
    "system_prompt": "...",   # 성격/규칙 정의
}
```

### 시리얼(PySerial) 설정

```python
SERIAL = {
    "enabled"       : True,       # False = 시리얼 완전 비활성
    "port"          : "auto",     # 자동 탐색 (권장)
                                  # 직접 지정: "/dev/ttyUSB0"
                                  #            "/dev/ttyACM0"
                                  #            "/dev/ttyAMA0" (UART)
    "baudrate"      : 115200,     # Arduino 코드와 반드시 일치
    "packet_format" : "binary",   # "binary"(권장) / "json"(디버그용)
    "virtual_mode"  : False,      # True = 하드웨어 없이 테스트
    "reconnect_interval_sec": 5,
}
```

### 명령 디스패처 설정

```python
DISPATCHER = {
    # 디스패치 모드 선택
    "mode": "auto",         # auto / both / serial_only / ros2_only

    # 감정·이벤트 → 제스처 자동 변환
    "emotion_gesture_enabled": True,
    "event_gesture_enabled"  : True,
}
```

**모드별 동작:**

```
DISPATCHER.mode = "auto"         → Serial 연결되면 BOTH, 아니면 상황에 따라
DISPATCHER.mode = "both"         → Serial 하드웨어 제어 + ROS2 토픽 동시
DISPATCHER.mode = "serial_only"  → PySerial만 (ROS2 없을 때)
DISPATCHER.mode = "ros2_only"    → ROS2만  (시리얼 없을 때)
```

### ROS2 설정 (선택)

```python
ROS2 = {
    "enabled"  : False,    # ← True로 변경하면 ROS2 활성화
    "node_name": "robot_companion_node",
    "topics"   : {
        "speech_in" : "/robot/speech/input",   # 수신 (외부 → 대화 입력)
        "speech_out": "/robot/speech/output",  # 발화 내용 발행
        "emotion"   : "/robot/emotion/state",  # 감정 상태 발행
        "command"   : "/robot/command",        # 동작 명령 발행
        "serial_cmd": "/robot/serial/command", # 시리얼 명령 미러링
    }
}
```

---

## 8. 실행 방법

### 기본 실행

```bash
cd robot_companion
bash run.sh
```

### 옵션별 실행

```bash
# 하드웨어 없이 테스트 (가상 시리얼 모드)
bash run.sh --virtual

# PySerial 하드웨어만 사용
bash run.sh --serial-only

# ROS2만 사용 (시리얼 없이)
bash run.sh --ros2-only

# Serial + ROS2 동시 (강제)
bash run.sh --both

# 디버그 모드 (상세 로그)
bash run.sh --debug

# 모듈 테스트만 실행
bash run.sh --test
```

### 수동 실행

```bash
source venv/bin/activate
python3 main.py
```

### 시스템 서비스로 등록 (자동 시작)

```bash
# 서비스 파일 생성
sudo nano /etc/systemd/system/robot-companion.service
```

```ini
[Unit]
Description=Robot Companion ARI
After=network.target sound.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/robot_companion
ExecStart=/home/pi/robot_companion/venv/bin/python main.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable robot-companion
sudo systemctl start robot-companion
sudo systemctl status robot-companion
```

---

## 9. 모듈 상세 설명

### `modules/stt_module.py` — 음성 인식

- **엔진**: `faster-whisper` (OpenAI Whisper 경량화 버전)
- **모델**: `small` (한국어 정확도/속도 균형)
- **특징**:
  - VAD(Voice Activity Detection) 내장 → 침묵 자동 감지
  - 무음 1.5초 → 발화 종료 판단
  - 최대 8초 녹음 제한
  - CPU int8 연산 (RPi5 최적화)

```python
# 직접 사용 예시
from modules.stt_module import STTModule
stt = STTModule(config)
text = stt.listen()   # 마이크 녹음 → 텍스트 반환
```

### `modules/llm_module.py` — 언어 모델

- **모델**: Gemma 4 4B Q4_K_M (GGUF 형식)
- **추론**: `llama-cpp-python` (OpenBLAS 가속)
- **특징**:
  - 한국어 시스템 프롬프트 내장
  - 최근 10턴 대화 히스토리 유지
  - 감정 키워드 자동 감지 → `current_emotion` 속성 업데이트
  - 스트리밍 응답 지원 (`chat_stream()`)

```python
# 감정 인식 예시
llm.chat("오늘 너무 힘들었어")
print(llm.current_emotion)  # → "sad"
```

### `modules/tts_module.py` — 음성 합성

- **1순위**: `edge-tts` — Microsoft 한국어 음성 (자연스러운 고품질, 온라인 필요)
- **2순위**: `pyttsx3` — 오프라인 폴백 (다소 기계적)
- **재생**: `mpg123` → `mpg321` → `pygame` 순서로 폴백

```python
# 한국어 음성 목록 확인
tts.list_korean_voices()

# 음성 변경 (settings.py TTS.voice 수정)
# ko-KR-SunHiNeural  : 여성 (기본)
# ko-KR-InJoonNeural : 남성
# ko-KR-HyunsuNeural : 남성
```

### `modules/conversation_manager.py` — 대화 관리

- Wake word 감지 및 제거 (`아리야`, `아리`)
- 종료 키워드 감지 (`잘게`, `그만`, `종료` 등)
- 도움말 키워드 감지 (`뭐 할 수 있어`, `도움말`)
- 시간대별 인사말 (`아침/오후/저녁/밤`)
- 감정별 공감 접두사 자동 삽입
- 소음/짧은 발화 필터링

### `modules/robot_commands.py` — 명령 정의

- 모든 로봇 명령 상수 정의 (`CMD.*`)
- 시리얼 패킷 빌더 (`PacketBuilder`)
- 감정 → 제스처 매핑 (`EMOTION_TO_GESTURE`)
- 감정 → LED 색상 매핑 (`EMOTION_TO_LED`)
- 대화 이벤트 → 제스처 매핑 (`EVENT_TO_GESTURE`)

### `modules/serial_controller.py` — 시리얼 제어

- **송신 큐 스레드**: 논블로킹 명령 전송 (메인 루프 차단 없음)
- **수신 파싱 스레드**: ACK/상태 비동기 수신
- **Watchdog 스레드**: 연결 끊김 자동 재연결
- **가상 포트**: 하드웨어 없이 시뮬레이션

### `modules/command_dispatcher.py` — 명령 디스패처

- **단일 진입점**: 모든 명령이 여기서 라우팅
- **우선순위 큐**: 긴급(1) ~ 낮음(10) 명령 처리
- **감정 자동 변환**: `dispatch_emotion("happy")` 한 번으로 제스처+LED 전송
- **이벤트 자동 변환**: `dispatch_event("greeting")` → 인사 제스처 시퀀스

### `modules/ros2_bridge.py` — ROS2 연동

- **비활성 모드**: 메시지 큐 유지 (시뮬레이션용)
- **활성 모드**: 실제 ROS2 노드 생성 및 토픽 퍼블리시
- **시리얼 미러링**: 시리얼로 전송된 명령을 `/robot/serial/command` 토픽에도 게시

---

## 10. 시리얼 통신 프로토콜

### 패킷 구조

```
[STX][CMD][LEN][DATA...][CSUM][ETX]
 1B   1B   1B   N바이트   1B    1B

STX  = 0xAA (패킷 시작)
ETX  = 0xBB (패킷 종료)
CMD  = 명령 코드 (아래 표 참조)
LEN  = DATA 바이트 수
CSUM = CMD ^ LEN ^ DATA[0] ^ ... ^ DATA[N-1]  (XOR 체크섬)
```

### 패킷 예시

```
# HEAD_NOD (2회 끄덕임)
AA  10  01  02  13  BB
│   │   │   │   │   └─ ETX
│   │   │   │   └───── CSUM (0x10 ^ 0x01 ^ 0x02)
│   │   │   └───────── DATA[0] = times=2
│   │   └───────────── LEN = 1
│   └───────────────── CMD = 0x10 (HEAD_NOD)
└───────────────────── STX

# LED_COLOR (R=255, G=200, B=0)
AA  48  03  FF  C8  00  8F  BB
│   │   │   │   │   │   │   └─ ETX
│   │   │   │   │   │   └───── CSUM
│   │   │   │   │   └───────── DATA[2] = B=0
│   │   │   │   └───────────── DATA[1] = G=200
│   │   │   └───────────────── DATA[0] = R=255
│   │   └───────────────────── LEN = 3
│   └───────────────────────── CMD = 0x48 (LED_COLOR)
└───────────────────────────── STX
```

### 명령 코드 전체 목록

| 카테고리 | 명령 | 코드 | 파라미터 |
|---------|------|------|---------|
| **머리** | HEAD_NOD | 0x10 | times(1B) |
| | HEAD_SHAKE | 0x11 | times(1B) |
| | HEAD_TILT_LEFT | 0x12 | - |
| | HEAD_TILT_RIGHT | 0x13 | - |
| | HEAD_CENTER | 0x14 | - |
| **팔/손** | ARM_WAVE | 0x20 | times(1B) |
| | ARM_RAISE_LEFT | 0x21 | - |
| | ARM_RAISE_RIGHT | 0x22 | - |
| | ARM_RAISE_BOTH | 0x23 | - |
| | ARM_DOWN | 0x24 | - |
| | HAND_OPEN | 0x25 | - |
| | HAND_CLOSE | 0x26 | - |
| **이동** | BODY_FORWARD | 0x30 | speed(1B), duration/100ms(1B) |
| | BODY_BACKWARD | 0x31 | speed(1B), duration/100ms(1B) |
| | BODY_TURN_LEFT | 0x32 | speed(1B), duration/100ms(1B) |
| | BODY_TURN_RIGHT | 0x33 | speed(1B), duration/100ms(1B) |
| | BODY_STOP | 0x34 | - |
| | BODY_BOW | 0x35 | - |
| **표정/LED** | FACE_HAPPY | 0x40 | - |
| | FACE_SAD | 0x41 | - |
| | FACE_ANGRY | 0x42 | - |
| | FACE_SURPRISED | 0x43 | - |
| | FACE_NEUTRAL | 0x44 | - |
| | LED_ON | 0x45 | - |
| | LED_OFF | 0x46 | - |
| | LED_BLINK | 0x47 | times(1B), interval/10ms(1B) |
| | LED_COLOR | 0x48 | R(1B), G(1B), B(1B) |
| **복합제스처** | GESTURE_GREETING | 0x50 | - |
| | GESTURE_HAPPY | 0x51 | - |
| | GESTURE_COMFORT | 0x52 | - |
| | GESTURE_THINKING | 0x53 | - |
| | GESTURE_LISTENING | 0x54 | - |
| | GESTURE_FAREWELL | 0x55 | - |
| | GESTURE_SURPRISED | 0x56 | - |
| **시스템** | SYS_PING | 0xF0 | - |
| | SYS_RESET | 0xF1 | - |
| | SYS_STATUS | 0xF2 | - |
| | SYS_IDLE | 0xF3 | - |

### ACK 패킷 (Arduino → RPi5)

```
[0xAA][0xE0][0x02][echo_cmd][status][CSUM][0xBB]
status: 0x06 = OK,  0x15 = ERROR
```

---

## 11. ROS2 토픽 연동

### ROS2 활성화

```bash
# 1. ROS2 설치 (Humble 또는 Iron)
sudo apt install python3-rclpy ros-humble-std-msgs

# 2. settings.py 수정
# ROS2 = { "enabled": True, ... }

# 3. ROS2 환경 로드 후 실행
source /opt/ros/humble/setup.bash
bash run.sh
```

### 발행 토픽 목록

| 토픽 | 타입 | 설명 | 예시 페이로드 |
|------|------|------|--------------|
| `/robot/speech/output` | `std_msgs/String` | 로봇/사용자 발화 | `{"speaker":"robot","text":"안녕하세요","timestamp":"..."}` |
| `/robot/emotion/state` | `std_msgs/String` | 감지된 감정 | `{"emotion":"happy","timestamp":"..."}` |
| `/robot/command` | `std_msgs/String` | 동작 명령 | `{"command":"head_nod","params":{"times":2},"timestamp":"..."}` |
| `/robot/serial/command` | `std_msgs/String` | 시리얼 명령 미러 | `{"command":"led_color","params":{"r":255,...},"raw_packet":"AA 48..."}` |

### 구독 토픽 목록

| 토픽 | 타입 | 설명 |
|------|------|------|
| `/robot/speech/input` | `std_msgs/String` | 외부 텍스트 → 대화 입력 |

### ROS2 구독 노드 예시

```python
# external_subscriber.py
import rclpy, json
from rclpy.node import Node
from std_msgs.msg import String

class RobotMonitor(Node):
    def __init__(self):
        super().__init__('robot_monitor')
        self.create_subscription(String, '/robot/emotion/state',
                                 self.on_emotion, 10)
        self.create_subscription(String, '/robot/command',
                                 self.on_command, 10)

    def on_emotion(self, msg):
        data = json.loads(msg.data)
        self.get_logger().info(f"감정: {data['emotion']}")

    def on_command(self, msg):
        data = json.loads(msg.data)
        self.get_logger().info(f"명령: {data['command']} {data['params']}")

rclpy.init()
node = RobotMonitor()
rclpy.spin(node)
```

---

## 12. PySerial + ROS2 병행 사용

### 동시 사용 구조

```python
# settings.py에서 설정
SERIAL = {
    "enabled"      : True,    # 시리얼 활성
    "virtual_mode" : False,   # 실제 하드웨어 사용
    "baudrate"     : 115200,
}

DISPATCHER = {
    "mode": "both",           # Serial + ROS2 동시 전송
}

ROS2 = {
    "enabled": True,          # ROS2 활성
}
```

### 동작 흐름 (BOTH 모드)

```
LLM 감정 "happy" 감지
        ↓
CommandDispatcher.dispatch_emotion("happy")
        ↓
    [BOTH 모드]
    ┌────────────────────────────────────────┐
    │                                        │
    ▼                                        ▼
SerialController                       ROS2Bridge
  → CMD_GESTURE_HAPPY (0x51) 패킷 전송   → /robot/emotion/state 퍼블리시
  → CMD_FACE_HAPPY    (0x40) 패킷 전송   → /robot/command 퍼블리시
  → CMD_LED_COLOR     (0x48) 패킷 전송   → /robot/serial/command 미러링
        ↓
   Arduino MCU
   → 양팔 올리기
   → LED 노란색
```

### 시나리오별 권장 설정

```python
# 시나리오 1: 개발/테스트 (하드웨어 없음)
SERIAL = {"enabled": True, "virtual_mode": True}
ROS2   = {"enabled": False}
DISPATCHER = {"mode": "auto"}

# 시나리오 2: 시리얼만 (ROS2 없이 로봇 직접 제어)
SERIAL = {"enabled": True, "virtual_mode": False, "port": "/dev/ttyUSB0"}
ROS2   = {"enabled": False}
DISPATCHER = {"mode": "serial_only"}

# 시나리오 3: ROS2만 (다른 노드가 하드웨어 제어)
SERIAL = {"enabled": False}
ROS2   = {"enabled": True}
DISPATCHER = {"mode": "ros2_only"}

# 시나리오 4: 풀 연동 (Serial 직접 제어 + ROS2 모니터링 동시)
SERIAL = {"enabled": True, "virtual_mode": False}
ROS2   = {"enabled": True}
DISPATCHER = {"mode": "both"}
```

---

## 13. Arduino 펌웨어

### 업로드 방법

```bash
# Arduino IDE 사용
1. arduino/robot_controller.ino 열기
2. 보드: Arduino Uno (또는 해당 보드) 선택
3. 포트: /dev/ttyUSB0 선택
4. 업로드 (Ctrl+U)

# Arduino CLI 사용
arduino-cli compile --fqbn arduino:avr:uno arduino/robot_controller.ino
arduino-cli upload  --fqbn arduino:avr:uno --port /dev/ttyUSB0 arduino/robot_controller.ino
```

### 핀 설정 수정

`arduino/robot_controller.ino` 상단의 핀 정의 수정:

```cpp
// 서보 모터 핀 (실제 연결에 맞게 수정)
#define PIN_SERVO_HEAD_YAW    9    // 머리 좌우
#define PIN_SERVO_HEAD_PITCH  10   // 머리 상하
#define PIN_SERVO_ARM_LEFT    5    // 왼팔
#define PIN_SERVO_ARM_RIGHT   6    // 오른팔

// RGB LED 핀 (PWM 핀 사용)
#define PIN_LED_R  3
#define PIN_LED_G  11
#define PIN_LED_B  12

// 모터 드라이버 핀 (L298N)
#define PIN_MOTOR_L_FWD   4
#define PIN_MOTOR_L_BWD   7
#define PIN_MOTOR_R_FWD   8
#define PIN_MOTOR_R_BWD   13
```

### 시리얼 통신 테스트

```bash
# Python으로 Arduino에 직접 명령 전송 테스트
python3 << 'EOF'
from modules.serial_controller import SerialController
from modules.robot_commands import CMD

ctrl = SerialController({"port": "/dev/ttyUSB0", "baudrate": 115200,
                          "virtual_mode": False, "packet_format": "binary",
                          "reconnect_interval_sec": 5})
ctrl.connect()
ctrl.send_command(CMD.SYS_PING)               # 연결 확인
ctrl.send_command(CMD.HEAD_NOD, {"times": 3}) # 고개 3번 끄덕
ctrl.send_command(CMD.LED_COLOR, {"r":255,"g":220,"b":0})  # LED 노란색
import time; time.sleep(2)
ctrl.disconnect()
EOF
```

---

## 14. 성능 및 리소스

### RPi5 16GB 예상 성능

| 항목 | Gemma 4 1B | Gemma 4 4B | 비고 |
|------|-----------|-----------|------|
| **RAM 사용** | ~2GB | ~6-8GB | OS+앱 포함 |
| **STT 응답** | 0.5~1s | 0.5~1s | faster-whisper small |
| **LLM 응답** | 1~3s | 3~8s | 4 스레드 |
| **TTS 응답** | 0.5~1s | 0.5~1s | edge-tts |
| **총 응답** | **2~5초** | **4~10초** | 체감 지연 |
| **추론속도** | ~10 tok/s | ~3-5 tok/s | OpenBLAS |

### 메모리 분배 (16GB 기준)

```
OS + 프로세스       ~2GB
STT (faster-whisper) ~0.5GB
LLM (Gemma 4 4B Q4)  ~4-6GB
TTS + 버퍼          ~0.3GB
여유                  ~7GB
```

### 성능 최적화 팁

```bash
# 1. CPU 최대 성능 모드 유지
for cpu in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
    echo performance > $cpu
done

# 2. 불필요한 서비스 비활성화
sudo systemctl disable bluetooth
sudo systemctl disable avahi-daemon

# 3. GPU 메모리 최소화 (/boot/firmware/config.txt)
gpu_mem=16

# 4. 스왑 비활성화 (NVMe SSD 사용 시)
sudo swapoff -a

# 5. STT 모델 메모리 상주
# settings.py STT.device = "cpu" (기본값 유지)
```

---

## 15. 문제 해결

### 마이크 인식 안 됨

```bash
# 연결된 오디오 장치 확인
arecord -l
# 또는
python3 -c "import pyaudio; p=pyaudio.PyAudio(); \
  [print(p.get_device_info_by_index(i)) for i in range(p.get_device_count())]"

# 마이크 테스트 (5초 녹음 후 재생)
arecord -d 5 -r 16000 -c 1 -f S16_LE test.wav
aplay test.wav
```

### 시리얼 포트 접근 거부

```bash
# 그룹 확인
groups $USER

# dialout 그룹 추가 (설치 후 재로그인 필요)
sudo usermod -aG dialout $USER
newgrp dialout   # 또는 재로그인

# 포트 수동 권한 부여 (임시)
sudo chmod 666 /dev/ttyUSB0
```

### 시리얼 포트 자동 탐색 실패

```bash
# 연결된 포트 확인
ls -la /dev/ttyUSB* /dev/ttyACM* /dev/ttyAMA* 2>/dev/null

# USB 장치 확인
lsusb | grep -i "ch340\|ftdi\|arduino"

# settings.py에서 직접 지정
SERIAL = {"port": "/dev/ttyUSB0", ...}
```

### LLM 응답 없거나 느림

```bash
# 모델 파일 확인
ls -lh models/
# → gemma-4-4b-it-Q4_K_M.gguf 약 2.5GB

# OpenBLAS 가속 확인
python3 -c "from llama_cpp import Llama; print('OK')"

# 더 작은 모델로 변경 (1B - 더 빠름)
# settings.py: LLM.model_path = "models/gemma-4-1b-it-Q4_K_M.gguf"
```

### edge-tts 오류 (오프라인 환경)

```bash
# edge-tts는 인터넷 필요 → pyttsx3 폴백으로 전환
# settings.py 수정
TTS = {"engine": "pyttsx3", ...}

# 또는 오프라인 TTS 확인
python3 -c "import pyttsx3; e=pyttsx3.init(); e.say('테스트'); e.runAndWait()"
```

### 로그 확인

```bash
# 실시간 로그
tail -f logs/robot_companion.log

# 에러만 필터링
grep "ERROR\|CRITICAL" logs/robot_companion.log

# 시리얼 통신 로그
grep "SERIAL\|TX\|RX" logs/robot_companion.log
```

### 모듈 테스트 실행

```bash
# 전체 테스트 (하드웨어 없이 가능)
python3 test_modules.py

# 또는
bash run.sh --test
```

---

## 16. 개발 로드맵

### ✅ 완성된 기능

- [x] STT 모듈 (faster-whisper, 한국어, VAD 자동 감지)
- [x] LLM 모듈 (Gemma 4 4B Q4_K_M, 대화 히스토리, 감정 감지)
- [x] TTS 모듈 (edge-tts 한국어 + pyttsx3 오프라인 폴백)
- [x] 대화 관리자 (Wake word, 감정 공감, 시간대 인사)
- [x] 로봇 명령 상수 + 시리얼 패킷 프로토콜 (바이너리/JSON)
- [x] PySerial 컨트롤러 (TX/RX 스레드, Watchdog 자동 재연결, 가상 모드)
- [x] 명령 디스패처 (Serial + ROS2 동시 라우팅, 우선순위 큐)
- [x] ROS2 브릿지 (퍼블리시/서브스크라이브, 시리얼 미러링)
- [x] 메인 통합 파이프라인
- [x] Arduino 펌웨어 (서보/모터/LED/복합 제스처)
- [x] 전체 모듈 테스트 스크립트
- [x] 자동 설치 스크립트 (OpenBLAS, 시리얼 권한, 모델 다운로드)

### 🔧 개발 예정 (우선순위 높음)

- [ ] 실제 RPi5에서 성능 측정 및 최적화
- [ ] wake word 엔진 교체 (Porcupine - 더 정확)
- [ ] LLM 스트리밍 응답 + 실시간 TTS 연동
- [ ] 하루 일과 알림 (약 복용, 식사 시간 등)
- [ ] 날씨/시간 정보 제공 (오프라인 캐시 방식)

### 💡 향후 아이디어

- [ ] 카메라 + 얼굴 인식 (사용자 감정 시각화)
- [ ] 로컬 음악 재생 연동
- [ ] 일정 기억 기능 (로컬 DB)
- [ ] Hailo AI HAT+ 연동 (추론 속도 3~5배 향상)
- [ ] 대화 내용 요약 저장 (프라이버시 보호)

---

## 📝 라이선스

MIT License - 자유롭게 사용, 수정, 배포 가능

## 🙏 기여

- [llama.cpp](https://github.com/ggerganov/llama.cpp)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [edge-tts](https://github.com/rany2/edge-tts)
- [Google Gemma](https://huggingface.co/google/gemma-3-4b-it)

---

*아리와 함께 매일이 조금 덜 외롭기를 바랍니다 🤖💙*
