# ============================================================
# modules/command_dispatcher.py
# 감정/이벤트 → 모션 번호 변환 + 시리얼/ROS2 라우팅
# Arduino 없음 — SerialController.send_motion(index) 직접 호출
#
# 디스패치 모드 (settings.py DISPATCHER.mode):
#   "auto"        → Serial/ROS2 연결 상태에 따라 자동 결정 (권장)
#   "both"        → Serial 직접제어 + ROS2 토픽 동시
#   "serial_only" → Serial만
#   "ros2_only"   → ROS2만
# ============================================================

import time
import queue
import logging
import threading
from typing import Optional

from modules.robot_motion import (
    MotionCommand, MOTION,
    EMOTION_TO_MOTION, EVENT_TO_MOTION,
)

logger = logging.getLogger(__name__)


# ── 디스패치 모드 상수 ────────────────────────────────────
class DispatchMode:
    SERIAL_ONLY = "serial_only"
    ROS2_ONLY   = "ros2_only"
    BOTH        = "both"
    AUTO        = "auto"


# ════════════════════════════════════════════════════════════
# CommandDispatcher
# ════════════════════════════════════════════════════════════
class CommandDispatcher:
    """
    감정/이벤트/직접명령 → 로봇 모션 번호 변환 후 전송

    아키텍처:
    ┌──────────────────────────────────────────────────┐
    │  LLM 감정 / 대화 이벤트 / 직접 모션 번호 지정    │
    │                    ↓                             │
    │       CommandDispatcher.dispatch_*()             │
    │            ↓                   ↓               │
    │   SerialController          ROS2Bridge           │
    │  .send_motion(index)    .publish_command()       │
    └──────────────────────────────────────────────────┘

    우선순위 큐 (PriorityQueue):
      priority 1 = 긴급 정지 (최고 우선순위)
      priority 5 = 일반 명령 (기본값)
      priority 10 = 낮음
    """

    def __init__(self,
                 serial_ctrl = None,
                 ros2_bridge = None,
                 mode: str   = DispatchMode.AUTO):
        self.serial = serial_ctrl
        self.ros2   = ros2_bridge
        self.mode   = mode

        # 우선순위 큐: (priority, sequence, MotionCommand)
        self._cmd_queue = queue.PriorityQueue(maxsize=100)
        self._seq       = 0
        self._running   = False
        self._worker_thread: Optional[threading.Thread] = None

        self._stats = {
            "dispatched_serial": 0,
            "dispatched_ros2"  : 0,
            "dropped"          : 0,
            "errors"           : 0,
        }

        logger.info(
            f"✅ CommandDispatcher 초기화  "
            f"모드={mode}  "
            f"serial={'있음' if serial_ctrl else '없음'}  "
            f"ros2={'있음' if ros2_bridge else '없음'}"
        )

    # ── 워커 시작/종료 ─────────────────────────────────────
    def start(self):
        """디스패처 워커 스레드 시작"""
        self._running = True
        self._worker_thread = threading.Thread(
            target = self._worker,
            name   = "cmd-dispatcher",
            daemon = True,
        )
        self._worker_thread.start()
        logger.info("CommandDispatcher 워커 시작")

    def stop(self):
        """디스패처 워커 스레드 종료"""
        self._running = False
        try:
            self._cmd_queue.put_nowait((0, 0, None))   # 종료 신호
        except queue.Full:
            pass
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=2.0)
        logger.info("CommandDispatcher 워커 종료")

    # ════════════════════════════════════════════════════════
    # 기본 디스패치 API
    # ════════════════════════════════════════════════════════
    def dispatch(self,
                 motion_index  : int,
                 speed         : int   = 100,
                 priority      : int   = 5,
                 source        : str   = "llm",
                 description   : str   = "",
                 with_return   : bool  = False,
                 duration_sec  : float = 7.0) -> bool:
        """
        모션 번호를 직접 지정하여 전송 (논블로킹)

        Args:
            motion_index : 로봇 내장 모션 번호
            speed        : 동작 속도 (기본 100, 범위 0~255)
            priority     : 우선순위 1(긴급) ~ 10(낮음)
            source       : 명령 출처 ("llm" / "event" / "emotion" / "manual")
            description  : 로그용 설명
            with_return  : True면 duration_sec 후 IDLE 자동 복귀
            duration_sec : 자동 복귀 대기 시간(초)
        Returns:
            True  = 큐 삽입 성공
            False = 큐 가득 참
        """
        cmd = MotionCommand(
            motion_index = motion_index,
            speed        = speed,
            source       = source,
            description  = description or f"motion_{motion_index}",
            priority     = priority,
        )
        # with_return 플래그를 cmd 에 임시 저장 (워커에서 참조)
        cmd._with_return  = with_return
        cmd._duration_sec = duration_sec

        try:
            self._seq += 1
            self._cmd_queue.put_nowait((priority, self._seq, cmd))
            logger.debug(
                f"[큐 삽입] motion={motion_index}  "
                f"priority={priority}  src={source}"
            )
            return True
        except queue.Full:
            logger.warning(f"디스패처 큐 가득 참 → 드롭: motion={motion_index}")
            self._stats["dropped"] += 1
            return False

    # ════════════════════════════════════════════════════════
    # 감정/이벤트 단축 API
    # ════════════════════════════════════════════════════════
    def dispatch_emotion(self, emotion: str) -> bool:
        """
        LLM이 감지한 감정 → 모션 번호 자동 변환 후 전송
        + ROS2에 감정 상태 퍼블리시

        Args:
            emotion: "happy" / "sad" / "angry" / "anxious" / "neutral"
        """
        # robot_motion.EMOTION_TO_MOTION 테이블 사용
        # (apply_motion_map() 호출 후 자동으로 갱신됨)
        motion_index = EMOTION_TO_MOTION.get(emotion, MOTION.IDLE)
        desc = f"emotion:{emotion}"
        logger.info(f"감정 디스패치: {emotion} → motion={motion_index}")

        # 중립이면 모션 전송 생략 (기본 자세 유지)
        if emotion == "neutral":
            if self.ros2:
                self.ros2.publish_emotion(emotion)
            return True

        ok = self.dispatch(
            motion_index = motion_index,
            source       = "emotion",
            description  = desc,
            with_return  = True,    # 감정 모션 후 자동 복귀
        )

        # ROS2 감정 상태 퍼블리시 (시리얼과 별개로 항상 전송)
        if self.ros2:
            self.ros2.publish_emotion(emotion)

        return ok

    def dispatch_event(self, event: str) -> bool:
        """
        대화 이벤트 → 모션 번호 자동 변환 후 전송

        Args:
            event: "greeting" / "farewell" / "thinking" /
                   "listening" / "speaking" / "idle" / "error"
        """
        # robot_motion.EVENT_TO_MOTION 테이블 사용
        motion_index = EVENT_TO_MOTION.get(event, MOTION.IDLE)
        desc = f"event:{event}"

        # IDLE / LISTENING / SPEAKING 은 자동 복귀 없이 유지
        no_return_events = {"idle", "listening", "speaking"}
        with_return = event not in no_return_events

        logger.debug(f"이벤트 디스패치: {event} → motion={motion_index}")
        return self.dispatch(
            motion_index = motion_index,
            source       = "event",
            description  = desc,
            priority     = 4,
            with_return  = with_return,
        )

    # ── 단축 메서드 ────────────────────────────────────────
    def send_greeting(self):
        """인사 모션 전송"""
        self.dispatch_event("greeting")

    def send_farewell(self):
        """작별 모션 전송"""
        self.dispatch_event("farewell")

    def send_thinking(self):
        """생각 중 모션 (LLM 응답 대기 중)"""
        self.dispatch_event("thinking")

    def send_listening(self):
        """듣는 중 모션 (STT 녹음 중)"""
        self.dispatch_event("listening")

    def send_speaking(self):
        """말하는 중 모션 (TTS 재생 중)"""
        self.dispatch_event("speaking")

    def set_idle(self):
        """대기 자세로 복귀"""
        self.dispatch(
            MOTION.IDLE,
            source      = "system",
            description = "idle",
            priority    = 3,
        )

    def emergency_stop(self):
        """긴급 정지 — 즉시 IDLE 복귀 (최고 우선순위 1)"""
        self.dispatch(
            MOTION.IDLE,
            priority    = 1,
            source      = "emergency",
            description = "EMERGENCY_STOP",
        )
        logger.warning("⚠️  긴급 정지 → IDLE 복귀 명령 전송")

    # ── 워커 스레드 ────────────────────────────────────────
    def _worker(self):
        logger.debug("디스패처 워커 루프 시작")
        while self._running:
            try:
                item = self._cmd_queue.get(timeout=0.5)
                _pri, _seq, cmd = item
                if cmd is None:
                    break
                self._execute(cmd)
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"디스패처 워커 오류: {e}", exc_info=True)

    def _execute(self, cmd: MotionCommand):
        """실제 라우팅 — Serial / ROS2 / 둘 다"""
        mode = self._resolve_mode()

        try:
            if mode in (DispatchMode.SERIAL_ONLY, DispatchMode.BOTH):
                self._send_serial(cmd)

            if mode in (DispatchMode.ROS2_ONLY, DispatchMode.BOTH):
                self._send_ros2(cmd)

        except Exception as e:
            logger.error(f"명령 실행 오류 (motion={cmd.motion_index}): {e}")
            self._stats["errors"] += 1

    def _resolve_mode(self) -> str:
        """AUTO 모드일 때 실제 전송 경로를 결정"""
        if self.mode != DispatchMode.AUTO:
            return self.mode

        serial_ok = (self.serial is not None) and self.serial.is_connected
        ros2_ok   = (self.ros2   is not None) and self.ros2.enabled

        if serial_ok and ros2_ok:
            return DispatchMode.BOTH
        elif serial_ok:
            return DispatchMode.SERIAL_ONLY
        elif ros2_ok:
            return DispatchMode.ROS2_ONLY
        else:
            # 둘 다 없음 → 가상 모드 (시뮬레이션)
            return DispatchMode.SERIAL_ONLY

    def _send_serial(self, cmd: MotionCommand):
        """SerialController.send_motion() 또는 send_motion_with_return() 호출"""
        if self.serial is None:
            return

        with_return  = getattr(cmd, "_with_return",  False)
        duration_sec = getattr(cmd, "_duration_sec", 7.0)

        if with_return:
            ok = self.serial.send_motion_with_return(
                cmd.motion_index, cmd.speed, duration_sec, cmd.source
            )
        else:
            ok = self.serial.send_motion(
                cmd.motion_index, cmd.speed, cmd.source, cmd.description
            )

        if ok:
            self._stats["dispatched_serial"] += 1
            logger.debug(f"[SERIAL ✓] motion={cmd.motion_index}")
        else:
            logger.warning(f"[SERIAL ✗] motion={cmd.motion_index}")

    def _send_ros2(self, cmd: MotionCommand):
        """
        ROS2Bridge.publish_command() 호출
        /robot/command 토픽으로 모션 정보 퍼블리시
        """
        if self.ros2 is None:
            return
        self.ros2.publish_command(
            f"motion_{cmd.motion_index}",
            cmd.to_dict(),
        )
        self._stats["dispatched_ros2"] += 1
        logger.debug(f"[ROS2 ✓] motion={cmd.motion_index}")

    # ── 상태 정보 ─────────────────────────────────────────
    def get_stats(self) -> dict:
        serial_stats = self.serial.get_stats() if self.serial else {}
        return {
            "mode"             : self.mode,
            "effective_mode"   : self._resolve_mode(),
            "queue_size"       : self._cmd_queue.qsize(),
            "dispatcher_stats" : self._stats,
            "serial_stats"     : serial_stats,
            "ros2_enabled"     : self.ros2.enabled if self.ros2 else False,
        }
