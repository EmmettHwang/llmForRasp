# ============================================================
# main.py
# 로봇 대화 시스템 메인 앱 - 전체 파이프라인 통합
#
# 파이프라인:
#   STT → LLM → TTS → CommandDispatcher → Serial(PySerial) / ROS2
#
# 초기화 순서:
#   1. MOTION_MAP 주입 (settings → robot_motion 모듈)
#   2. TTS
#   3. STT
#   4. LLM
#   5. ROS2Bridge
#   6. SerialController  +  set_ros2_bridge() 로 미러링 연결
#   7. CommandDispatcher (Serial + ROS2 통합)
# ============================================================

import os
import sys
import time
import signal
import logging
import logging.handlers
from pathlib import Path

ROOT_DIR = Path(__file__).parent
sys.path.insert(0, str(ROOT_DIR))

from config.settings import (
    LLM, STT, TTS, AUDIO, PERSONA, MEMORY,
    SERIAL, DISPATCHER, ROS2, MOTION_MAP,
    LOGGING, EMOTION_KEYWORDS, LOG_DIR,
)
from modules.robot_motion       import apply_motion_map
from modules.stt_module         import STTModule
from modules.llm_module         import LLMModule
from modules.tts_module         import TTSModule
from modules.ros2_bridge        import ROS2Bridge
from modules.serial_controller  import SerialController
from modules.command_dispatcher import CommandDispatcher, DispatchMode
from modules.conversation_manager import ConversationManager


# ── 로깅 설정 ─────────────────────────────────────────────
def setup_logging():
    os.makedirs(LOG_DIR, exist_ok=True)
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    handlers = [
        logging.StreamHandler(sys.stdout),
        logging.handlers.RotatingFileHandler(
            LOGGING["log_file"],
            maxBytes    = LOGGING["max_bytes"],
            backupCount = LOGGING["backup_count"],
            encoding    = "utf-8",
        ),
    ]
    logging.basicConfig(
        level    = getattr(logging, LOGGING["level"], logging.INFO),
        format   = fmt,
        handlers = handlers,
    )


logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════
# 로봇 대화 시스템 메인 클래스
# ════════════════════════════════════════════════════════════
class RobotCompanion:
    """
    혼자 사는 분을 위한 AI 음성 대화 로봇 '아리'

    전체 파이프라인:
    ┌──────────────────────────────────────────────────────┐
    │  마이크 → STT → ConversationManager → LLM → TTS      │
    │                          ↓                           │
    │               CommandDispatcher                      │
    │                ↙              ↘                      │
    │   SerialController(PySerial)  ROS2Bridge              │
    │   로봇 내장 MCU 직접 제어      토픽 퍼블리시           │
    │   /dev/ttyUSB0 등              /robot/command 등      │
    └──────────────────────────────────────────────────────┘

    시리얼 + ROS2 동시 사용:
      - settings.py 의 DISPATCHER.mode = "both" 로 설정
      - SerialController 는 모든 전송 패킷을 ROS2 /robot/serial/command 에 미러링
      - CommandDispatcher 는 /robot/command 에도 별도 퍼블리시
    """

    def __init__(self):
        self.running    = False
        self.stt        = None
        self.llm        = None
        self.tts        = None
        self.ros2       = None
        self.serial     = None
        self.dispatcher = None
        self.conv_mgr   = ConversationManager()

    # ── 초기화 ────────────────────────────────────────────
    def initialize(self):
        logger.info("=" * 60)
        logger.info("🤖 로봇 대화 시스템 '아리' 시작 중...")
        logger.info("=" * 60)

        # ── 0. MOTION_MAP 주입 ─────────────────────────────
        # settings.py 의 MOTION_MAP을 robot_motion 모듈에 반영
        # (이 시점 이후 EMOTION_TO_MOTION / EVENT_TO_MOTION 테이블 갱신됨)
        logger.info("[0/7] 모션 맵 적용...")
        apply_motion_map(MOTION_MAP)

        # ── 1. TTS ─────────────────────────────────────────
        logger.info("[1/7] TTS 모듈 초기화...")
        self.tts = TTSModule(TTS)

        # ── 2. STT ─────────────────────────────────────────
        logger.info("[2/7] STT 모듈 초기화...")
        self.stt = STTModule({**STT, **AUDIO})

        # ── 3. LLM ─────────────────────────────────────────
        logger.info("[3/7] LLM 모듈 초기화...")
        self.llm = LLMModule(LLM, PERSONA, MEMORY, EMOTION_KEYWORDS)

        # ── 4. ROS2 브릿지 ─────────────────────────────────
        logger.info("[4/7] ROS2 브릿지 초기화...")
        self.ros2 = ROS2Bridge(ROS2)

        # ── 5. 시리얼 컨트롤러 ─────────────────────────────
        logger.info("[5/7] 시리얼(PySerial) 컨트롤러 초기화...")
        if SERIAL.get("enabled", True):
            self.serial = SerialController(SERIAL)

            # ROS2 미러링 연결: 시리얼 TX 패킷 → /robot/serial/command 토픽
            self.serial.set_ros2_bridge(self.ros2)

            connected = self.serial.connect()
            if connected and not self.serial.is_virtual:
                logger.info(f"  ✅ 실제 포트 연결: {self.serial.get_port_name()}")
            else:
                logger.info(f"  🖥️  가상 포트 모드 동작 중")
        else:
            logger.info("  시리얼 비활성 (SERIAL.enabled=False)")

        # ── 6. 명령 디스패처 (Serial + ROS2 통합) ──────────
        logger.info("[6/7] 명령 디스패처 초기화...")
        self.dispatcher = CommandDispatcher(
            serial_ctrl = self.serial,
            ros2_bridge = self.ros2,
            mode        = DISPATCHER.get("mode", DispatchMode.AUTO),
        )
        self.dispatcher.start()

        # ── 7. 상태 출력 ───────────────────────────────────
        logger.info("[7/7] 시스템 상태 확인...")
        stats = self.dispatcher.get_stats()
        serial_port = self.serial.get_port_name() if self.serial else "없음"
        logger.info(
            f"  디스패치 모드 : {stats['effective_mode']}\n"
            f"  Serial        : {'✅' if self.serial and self.serial.is_connected else '❌'}"
            f"  ({serial_port})\n"
            f"  ROS2          : {'✅' if self.ros2 and self.ros2.enabled else '❌'}\n"
            f"  ROS2 미러링   : {'✅' if self.serial and stats['serial_stats'].get('ros2_mirror') else '❌'}"
        )

        logger.info("✅ 모든 모듈 초기화 완료!")
        logger.info("=" * 60)

        # 시작 인사 + 인사 제스처
        greeting = self.conv_mgr.get_greeting()
        self._respond(greeting, event="greeting")

    # ── 핵심 응답 메서드 ──────────────────────────────────
    def _respond(self,
                 text    : str,
                 emotion : str = "neutral",
                 event   : str = ""):
        """
        TTS 재생 + CommandDispatcher(Serial/ROS2) 에 명령 전송

        Args:
            text    : 출력할 텍스트
            emotion : LLM이 감지한 감정 ("happy" / "sad" / ... / "neutral")
            event   : 대화 이벤트 ("greeting" / "farewell" / "thinking" / ...)
                      이벤트가 있으면 감정보다 우선 처리됩니다.
        """
        if not text:
            return

        # ① 이벤트 제스처 우선
        if event and DISPATCHER.get("event_gesture_enabled", True):
            self.dispatcher.dispatch_event(event)

        # ② 감정 제스처 (이벤트 없고 중립이 아닐 때)
        elif emotion != "neutral" and DISPATCHER.get("emotion_gesture_enabled", True):
            self.dispatcher.dispatch_emotion(emotion)

        # ③ ROS2 발화 퍼블리시 (/robot/speech/output)
        if self.ros2:
            self.ros2.publish_speech(text, speaker="robot")

        # ④ TTS 음성 재생
        self.tts.speak(text)

    # ── 단일 대화 턴 처리 ─────────────────────────────────
    def process_turn(self) -> bool:
        """
        1턴 처리: 듣기 → 이해 → 응답
        Returns:
            False = 사용자가 종료를 요청함
            True  = 계속 대화
        """
        # 1. 듣는 중 제스처
        if DISPATCHER.get("event_gesture_enabled", True):
            self.dispatcher.send_listening()

        # 2. 음성 입력
        user_text = self.stt.listen()

        # 빈 입력 또는 소음
        if not user_text or self.conv_mgr.is_noise(user_text):
            logger.debug("입력 없음 또는 소음 → 무시")
            return True

        # Wake word 제거
        user_text = self.conv_mgr.strip_wake_word(user_text)
        if not user_text:
            return True

        # ROS2 사용자 발화 퍼블리시 (/robot/speech/output, speaker="user")
        if self.ros2:
            self.ros2.publish_speech(user_text, speaker="user")
        print(f"\n👤 사용자: {user_text}")

        # 3. 특수 명령 처리
        if self.conv_mgr.is_exit_request(user_text):
            farewell = self.conv_mgr.get_farewell()
            print(f"🤖 아리: {farewell}")
            self._respond(farewell, event="farewell")
            return False

        if self.conv_mgr.is_help_request(user_text):
            help_text = self.conv_mgr.get_help_text()
            print(f"🤖 아리: {help_text}")
            self._respond(help_text)
            self.conv_mgr.increment_turn()
            return True

        # 4. LLM 응답 생성
        if DISPATCHER.get("event_gesture_enabled", True):
            self.dispatcher.send_thinking()

        print("🤔 생각 중...", end="", flush=True)
        response = self.llm.chat(user_text)

        # 감정 + 공감 접두사
        emotion        = self.llm.current_emotion
        prefix         = self.conv_mgr.get_empathy_prefix(emotion)
        final_response = (prefix + response) if prefix else response

        print(f"\r🤖 아리: {final_response}")

        # 5. 응답 출력 (TTS + 제스처)
        self._respond(final_response, emotion=emotion, event="speaking")
        self.conv_mgr.increment_turn()
        return True

    # ── 메인 대화 루프 ────────────────────────────────────
    def run(self):
        self.running = True
        logger.info("💬 대화 루프 시작 (종료: '잘게' 또는 Ctrl+C)")
        print("\n" + "=" * 60)
        print("🤖 아리가 준비됐어요! 말씀하세요.")
        print("   종료: '잘게' / '그만해' / Ctrl+C")
        print("=" * 60 + "\n")

        while self.running:
            try:
                # ROS2 외부 텍스트 입력 처리 (/robot/speech/input 토픽)
                if self.ros2:
                    for ext_input in self.ros2.get_pending_inputs():
                        logger.info(f"[ROS2 외부 입력] {ext_input[:80]}")
                        response = self.llm.chat(ext_input)
                        self._respond(response, emotion=self.llm.current_emotion)

                # 일반 음성 대화 처리
                if not self.process_turn():
                    self.running = False
                    break

                # ROS2 콜백 처리 (spin_once)
                if self.ros2:
                    self.ros2.spin_once()

            except KeyboardInterrupt:
                logger.info("Ctrl+C 감지 → 종료")
                self.running = False
                break
            except Exception as e:
                logger.error(f"대화 루프 오류: {e}", exc_info=True)
                self.tts.speak("잠깐 오류가 생겼어요. 다시 말씀해 주세요.")
                if self.dispatcher:
                    self.dispatcher.dispatch_event("error")
                time.sleep(1)

    # ── 정리 종료 ─────────────────────────────────────────
    def shutdown(self):
        logger.info("시스템 종료 중...")

        # 종료 전 대기 자세로
        if self.dispatcher:
            self.dispatcher.set_idle()
            time.sleep(0.5)
            self.dispatcher.stop()

        if self.serial:
            self.serial.disconnect()

        if self.ros2:
            self.ros2.shutdown()

        # 세션 통계
        duration = self.conv_mgr.get_session_duration()
        turns    = self.conv_mgr.turn_count
        logger.info(f"📊 세션 통계: {duration}, 총 {turns}턴 대화")

        if self.serial:
            s = self.serial.get_stats()
            logger.info(
                f"📡 시리얼 통계: TX={s['tx_count']}  "
                f"RX={s['rx_count']}  오류={s['tx_error']}  "
                f"재연결={s['reconnects']}  "
                f"가상={'예' if s['virtual'] else '아니오'}  "
                f"ROS2미러={'예' if s['ros2_mirror'] else '아니오'}"
            )

        # 임시 TTS 파일 정리
        tmp = TTS.get("tmp_file", "/tmp/robot_tts.mp3")
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except Exception:
                pass

        logger.info("✅ 종료 완료")


# ── 시그널 핸들러 ─────────────────────────────────────────
_robot_instance = None


def signal_handler(sig, frame):
    global _robot_instance
    print("\n\n⚠️  종료 신호 수신...")
    if _robot_instance:
        _robot_instance.running = False
        _robot_instance.shutdown()
    sys.exit(0)


# ── 진입점 ────────────────────────────────────────────────
def main():
    global _robot_instance

    setup_logging()
    signal.signal(signal.SIGINT,  signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    robot = RobotCompanion()
    _robot_instance = robot

    try:
        robot.initialize()
        robot.run()
    except Exception as e:
        logger.critical(f"치명적 오류: {e}", exc_info=True)
        sys.exit(1)
    finally:
        robot.shutdown()


if __name__ == "__main__":
    main()
