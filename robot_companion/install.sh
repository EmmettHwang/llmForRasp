#!/bin/bash
# ============================================================
# install.sh
# 로봇 대화 시스템 자동 설치 스크립트
# 대상: Raspberry Pi 5 (Ubuntu 22.04 / Raspberry Pi OS 64-bit)
# 실행: sudo bash install.sh
# ============================================================

set -e  # 오류 시 즉시 중단

# ── 색상 출력 ─────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

info()    { echo -e "${BLUE}[INFO]${NC}  $1"; }
success() { echo -e "${GREEN}[OK]${NC}    $1"; }
warning() { echo -e "${YELLOW}[WARN]${NC}  $1"; }
error()   { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/venv"
MODEL_DIR="$SCRIPT_DIR/models"
LOG_DIR="$SCRIPT_DIR/logs"

echo ""
echo "============================================================"
echo "  🤖 로봇 대화 시스템 설치 시작"
echo "  경로: $SCRIPT_DIR"
echo "============================================================"
echo ""

# ════════════════════════════════════════════════════════════
# 1. root 권한 확인
# ════════════════════════════════════════════════════════════
if [[ $EUID -ne 0 ]]; then
    error "root 권한 필요. 'sudo bash install.sh' 로 실행하세요."
fi

# ════════════════════════════════════════════════════════════
# 2. 시스템 패키지 업데이트 및 설치
# ════════════════════════════════════════════════════════════
info "[1/8] 시스템 패키지 설치 중..."
apt-get update -qq
apt-get install -y \
    python3 python3-pip python3-venv python3-dev \
    portaudio19-dev libportaudio2 libportaudiocpp0 \
    ffmpeg mpg123 mpg321 \
    libopenblas-dev libopenblas0 \
    cmake build-essential pkg-config \
    git wget curl \
    espeak espeak-data \
    libasound2-dev \
    setserial \
    2>/dev/null || warning "일부 패키지 설치 실패 (계속 진행)"

success "시스템 패키지 설치 완료"

# ════════════════════════════════════════════════════════════
# 3. CPU 성능 모드 설정 (라즈베리파이 최적화)
# ════════════════════════════════════════════════════════════
info "[2/8] CPU 성능 모드 설정..."

# CPU governor → performance
if [ -f /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor ]; then
    for cpu in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
        echo performance > "$cpu" 2>/dev/null || true
    done
    success "CPU governor → performance 설정"
else
    warning "CPU governor 파일 없음 (가상환경 또는 비RPi)"
fi

# GPU 메모리 최소화 (LLM용 RAM 확보)
CONFIG_TXT="/boot/firmware/config.txt"
[ -f /boot/config.txt ] && CONFIG_TXT="/boot/config.txt"
if [ -f "$CONFIG_TXT" ]; then
    if ! grep -q "^gpu_mem=16" "$CONFIG_TXT"; then
        # 기존 gpu_mem 제거 후 추가
        sed -i '/^gpu_mem=/d' "$CONFIG_TXT"
        echo "gpu_mem=16" >> "$CONFIG_TXT"
        success "GPU 메모리 → 16MB 설정 (재부팅 후 적용)"
    else
        success "GPU 메모리 이미 16MB 설정됨"
    fi
fi

# ════════════════════════════════════════════════════════════
# 4. 시리얼 포트 권한 설정
# ════════════════════════════════════════════════════════════
info "[3/8] 시리얼 포트 권한 설정..."

# 현재 사용자를 dialout 그룹에 추가 (sudo 없이 /dev/ttyUSB* 접근)
REAL_USER="${SUDO_USER:-$USER}"
if id "$REAL_USER" &>/dev/null; then
    usermod -aG dialout "$REAL_USER" 2>/dev/null || true
    success "사용자 '$REAL_USER' → dialout 그룹 추가 (재로그인 후 적용)"
fi

# udev 규칙 추가 (Arduino/CH340/FTDI 자동 권한)
UDEV_RULE='/etc/udev/rules.d/99-robot-serial.rules'
cat > "$UDEV_RULE" << 'EOF'
# Arduino/CH340 USB-Serial
SUBSYSTEM=="tty", ATTRS{idVendor}=="1a86", ATTRS{idProduct}=="7523", \
    SYMLINK+="robot_serial", MODE="0666", GROUP="dialout"

# Arduino Uno/Mega (FTDI)
SUBSYSTEM=="tty", ATTRS{idVendor}=="0403", \
    MODE="0666", GROUP="dialout"

# Arduino Leonardo/Pro Micro (ATmega32U4)
SUBSYSTEM=="tty", ATTRS{idVendor}=="2341", \
    MODE="0666", GROUP="dialout"

# ESP32 / CP2102
SUBSYSTEM=="tty", ATTRS{idVendor}=="10c4", ATTRS{idProduct}=="ea60", \
    SYMLINK+="robot_serial", MODE="0666", GROUP="dialout"

# Raspberry Pi UART
SUBSYSTEM=="tty", KERNEL=="ttyAMA0", MODE="0666", GROUP="dialout"
SUBSYSTEM=="tty", KERNEL=="ttyS0",   MODE="0666", GROUP="dialout"
EOF
udevadm control --reload-rules 2>/dev/null || true
udevadm trigger            2>/dev/null || true
success "udev 시리얼 포트 규칙 등록 완료"

# ════════════════════════════════════════════════════════════
# 5. Python 가상환경 생성
# ════════════════════════════════════════════════════════════
info "[4/8] Python 가상환경 생성..."

if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv "$VENV_DIR"
    success "가상환경 생성: $VENV_DIR"
else
    success "가상환경 이미 존재: $VENV_DIR"
fi

# pip 업그레이드
"$VENV_DIR/bin/pip" install --upgrade pip setuptools wheel -q
success "pip 업그레이드 완료"

# ════════════════════════════════════════════════════════════
# 6. Python 패키지 설치
# ════════════════════════════════════════════════════════════
info "[5/8] Python 패키지 설치 중..."

# 기본 패키지 설치
"$VENV_DIR/bin/pip" install \
    faster-whisper \
    PyAudio \
    edge-tts \
    pyttsx3 \
    pygame \
    pyserial \
    numpy \
    requests \
    -q 2>&1 | grep -v "^$" | tail -5

success "기본 패키지 설치 완료"

# llama-cpp-python: OpenBLAS 가속 빌드 (RPi5 핵심 최적화)
info "  llama-cpp-python OpenBLAS 가속 빌드 중... (5~15분 소요)"
echo "  ☕ 커피 한 잔 하세요. 잠시 기다려주세요..."

CMAKE_ARGS="-DLLAMA_BLAS=ON -DLLAMA_BLAS_VENDOR=OpenBLAS" \
    "$VENV_DIR/bin/pip" install llama-cpp-python \
    --no-binary llama-cpp-python \
    -q 2>&1 | grep -E "(Building|Installed|error)" | tail -5

if [ $? -eq 0 ]; then
    success "llama-cpp-python (OpenBLAS) 설치 완료"
else
    warning "OpenBLAS 빌드 실패 → 일반 버전으로 재시도..."
    "$VENV_DIR/bin/pip" install llama-cpp-python -q
    success "llama-cpp-python (기본) 설치 완료"
fi

# HuggingFace CLI (모델 다운로드용)
"$VENV_DIR/bin/pip" install huggingface-hub -q
success "huggingface-hub 설치 완료"

# ════════════════════════════════════════════════════════════
# 7. 모델 디렉토리 및 다운로드
# ════════════════════════════════════════════════════════════
info "[6/8] Gemma 4 4B 모델 다운로드..."

mkdir -p "$MODEL_DIR"
MODEL_FILE="$MODEL_DIR/gemma-4-4b-it-Q4_K_M.gguf"

if [ -f "$MODEL_FILE" ]; then
    success "모델 이미 존재: $MODEL_FILE"
else
    info "  모델 다운로드 중 (~2.5GB, 인터넷 속도에 따라 10~30분)..."
    info "  저장 경로: $MODEL_FILE"

    # HuggingFace에서 다운로드 시도
    "$VENV_DIR/bin/python" -c "
from huggingface_hub import hf_hub_download
import sys
try:
    path = hf_hub_download(
        repo_id   = 'bartowski/google_gemma-3-4b-it-GGUF',
        filename  = 'google_gemma-3-4b-it-Q4_K_M.gguf',
        local_dir = '$MODEL_DIR',
    )
    import os, shutil
    dst = '$MODEL_FILE'
    if path != dst:
        shutil.move(path, dst)
    print(f'모델 다운로드 완료: {dst}')
except Exception as e:
    print(f'HuggingFace 다운로드 실패: {e}')
    sys.exit(1)
" 2>&1

    if [ -f "$MODEL_FILE" ]; then
        success "모델 다운로드 완료: $(du -sh "$MODEL_FILE" | cut -f1)"
    else
        warning "모델 자동 다운로드 실패."
        echo ""
        echo "  수동으로 다운로드하세요:"
        echo "  1) https://huggingface.co/bartowski/google_gemma-3-4b-it-GGUF"
        echo "     파일: google_gemma-3-4b-it-Q4_K_M.gguf"
        echo "  2) 저장 위치: $MODEL_FILE"
        echo ""
        echo "  또는 wget 사용:"
        echo "  wget -O '$MODEL_FILE' \\"
        echo "    'https://huggingface.co/bartowski/google_gemma-3-4b-it-GGUF/resolve/main/google_gemma-3-4b-it-Q4_K_M.gguf'"
    fi
fi

# ════════════════════════════════════════════════════════════
# 8. 로그 디렉토리 및 run.sh 권한 설정
# ════════════════════════════════════════════════════════════
info "[7/8] 디렉토리 및 권한 설정..."

mkdir -p "$LOG_DIR"
chmod 755 "$LOG_DIR"

# run.sh 실행 권한
[ -f "$SCRIPT_DIR/run.sh" ] && chmod +x "$SCRIPT_DIR/run.sh"
success "디렉토리 및 권한 설정 완료"

# ════════════════════════════════════════════════════════════
# 9. 설치 확인 테스트
# ════════════════════════════════════════════════════════════
info "[8/8] 설치 확인 테스트..."

"$VENV_DIR/bin/python" "$SCRIPT_DIR/test_modules.py" 2>&1 | \
    grep -E "(PASS|FAIL|통과|실패|ERROR)" | head -20

echo ""
echo "============================================================"
echo "  ✅ 설치 완료!"
echo "============================================================"
echo ""
echo "  🚀 실행 방법:"
echo "     bash run.sh"
echo ""
echo "  ⚙️  설정 변경:"
echo "     nano $SCRIPT_DIR/config/settings.py"
echo ""
echo "  📋 주요 설정 항목:"
echo "     - SERIAL.port       : 시리얼 포트 (기본: auto 자동탐색)"
echo "     - SERIAL.baudrate   : 보드레이트  (기본: 115200)"
echo "     - SERIAL.virtual_mode: True = 하드웨어 없이 테스트"
echo "     - DISPATCHER.mode  : auto/both/serial_only/ros2_only"
echo "     - ROS2.enabled     : True = ROS2 토픽 연동 활성화"
echo ""
echo "  📡 ROS2 활성화 방법 (선택):"
echo "     sudo apt install python3-rclpy ros-humble-std-msgs"
echo "     settings.py → ROS2.enabled = True"
echo "     source /opt/ros/humble/setup.bash"
echo ""
echo "  📦 모델 위치: $MODEL_FILE"
echo ""
echo "  ⚠️  재부팅 권장 (GPU 메모리 설정 + dialout 그룹 적용)"
echo "     sudo reboot"
echo ""
