#!/bin/bash
# ============================================================
# run.sh
# 로봇 대화 시스템 실행 스크립트
# 실행: bash run.sh [옵션]
#
# 옵션:
#   --virtual     : 가상 시리얼 모드 (하드웨어 없이 테스트)
#   --serial-only : PySerial만 사용 (ROS2 없이)
#   --ros2-only   : ROS2만 사용 (시리얼 없이)
#   --both        : Serial + ROS2 동시 사용
#   --debug       : 디버그 로그 출력
#   --test        : 모듈 테스트만 실행 후 종료
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/venv"
MAIN_PY="$SCRIPT_DIR/main.py"
SETTINGS="$SCRIPT_DIR/config/settings.py"

# ── 색상 ──────────────────────────────────────────────────
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m'

echo ""
echo "============================================================"
echo "  🤖 로봇 대화 시스템 '아리' 시작"
echo "============================================================"

# ── 옵션 파싱 ─────────────────────────────────────────────
VIRTUAL_MODE=false
DISPATCH_MODE=""
DEBUG_MODE=false
TEST_ONLY=false

for arg in "$@"; do
    case $arg in
        --virtual)     VIRTUAL_MODE=true  ;;
        --serial-only) DISPATCH_MODE="serial_only" ;;
        --ros2-only)   DISPATCH_MODE="ros2_only"   ;;
        --both)        DISPATCH_MODE="both"        ;;
        --debug)       DEBUG_MODE=true    ;;
        --test)        TEST_ONLY=true     ;;
        --help|-h)
            echo ""
            echo "사용법: bash run.sh [옵션]"
            echo ""
            echo "옵션:"
            echo "  --virtual      가상 시리얼 모드 (하드웨어 없이 테스트)"
            echo "  --serial-only  PySerial만 사용"
            echo "  --ros2-only    ROS2만 사용"
            echo "  --both         Serial + ROS2 동시 사용"
            echo "  --debug        디버그 로그 출력"
            echo "  --test         모듈 테스트만 실행"
            echo ""
            exit 0
            ;;
    esac
done

# ── 가상환경 확인 ─────────────────────────────────────────
if [ ! -d "$VENV_DIR" ]; then
    echo -e "${RED}[오류]${NC} 가상환경 없음. 먼저 install.sh를 실행하세요:"
    echo "       sudo bash install.sh"
    exit 1
fi

PYTHON="$VENV_DIR/bin/python"

# ── 모델 파일 확인 ────────────────────────────────────────
MODEL_FILE="$SCRIPT_DIR/models/gemma-4-4b-it-Q4_K_M.gguf"
if [ ! -f "$MODEL_FILE" ]; then
    echo -e "${YELLOW}[경고]${NC} 모델 파일 없음: $MODEL_FILE"
    echo "       install.sh 실행 또는 수동으로 모델을 다운로드하세요."
    echo ""
fi

# ── 시리얼 포트 정보 출력 ─────────────────────────────────
echo -e "${BLUE}[정보]${NC} 감지된 시리얼 포트:"
for port in /dev/ttyUSB* /dev/ttyACM* /dev/ttyAMA* /dev/serial*; do
    [ -e "$port" ] && echo "        $port"
done
echo ""

# ── CPU 성능 모드 (일시적) ────────────────────────────────
if [ -f /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor ]; then
    for cpu in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
        echo performance > "$cpu" 2>/dev/null || true
    done
    echo -e "${GREEN}[OK]${NC}    CPU governor → performance"
fi

# ── ROS2 환경 (설정된 경우) ───────────────────────────────
ROS2_SETUP="/opt/ros/humble/setup.bash"
[ -f "$ROS2_SETUP" ] || ROS2_SETUP="/opt/ros/iron/setup.bash"
if [ -f "$ROS2_SETUP" ]; then
    source "$ROS2_SETUP"
    echo -e "${GREEN}[OK]${NC}    ROS2 환경 로드: $ROS2_SETUP"
fi

# ── 테스트 모드 ───────────────────────────────────────────
if [ "$TEST_ONLY" = true ]; then
    echo ""
    echo "  📋 모듈 테스트 실행 중..."
    "$PYTHON" "$SCRIPT_DIR/test_modules.py"
    exit $?
fi

# ── 런타임 옵션 → 환경변수로 전달 ────────────────────────
export ROBOT_VIRTUAL_MODE="$VIRTUAL_MODE"
export ROBOT_DISPATCH_MODE="$DISPATCH_MODE"
export ROBOT_DEBUG="$DEBUG_MODE"

# 옵션 출력
echo -e "${BLUE}[설정]${NC} 가상모드: $VIRTUAL_MODE"
[ -n "$DISPATCH_MODE" ] && echo -e "${BLUE}[설정]${NC} 디스패치 모드: $DISPATCH_MODE"
echo -e "${BLUE}[설정]${NC} 디버그: $DEBUG_MODE"
echo ""

# ── 실행 ──────────────────────────────────────────────────
echo -e "${GREEN}[시작]${NC} 🤖 아리 실행 중..."
echo "       종료: Ctrl+C 또는 '잘게'라고 말하기"
echo ""

cd "$SCRIPT_DIR"
exec "$PYTHON" "$MAIN_PY"
