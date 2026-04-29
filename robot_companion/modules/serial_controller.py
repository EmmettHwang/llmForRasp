# ============================================================
# modules/serial_controller.py
# 휴머노이드 로봇 시리얼 통신 모듈
# 원본: https://github.com/EmmettHwang/robotControlWithTM
#
# 핵심: setHumanoidMotion(motionIndex) → 15바이트 패킷 전송
# Arduino 없음 — 로봇 내장 MCU에 직접 시리얼 전송
#
# ROS2 연동:
#   SerialController 생성 후 set_ros2_bridge(ros2) 를 호출하면
#   시리얼로 전송된 모든 패킷이 /robot/serial/command 토픽에 미러링됩니다.
# ============================================================

import os
import time
import queue
import logging
import threading
from typing import Optional, Callable

from modules.robot_motion import MotionCommand, PacketBuilder, MOTION

logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════
# 가상 시리얼 포트 (하드웨어 없이 테스트용)
# ════════════════════════════════════════════════════════════
class _VirtualSerial:
    """실제 로봇 없이 패킷 전송을 시뮬레이션"""

    def __init__(self):
        self.is_open  = True
        self.port     = "VIRTUAL"
        self.baudrate = 115200
        logger.info("🖥️  가상 시리얼 포트 활성화 (로봇 미연결 시뮬레이션)")

    def write(self, data: bytes) -> int:
        if len(data) == 15:
            logger.info(
                f"  [VIRTUAL TX] {PacketBuilder.describe(data)}"
            )
        return len(data)

    def read(self, size: int) -> bytes:
        time.sleep(0.01)
        return b""

    def flush(self):
        pass

    def close(self):
        self.is_open = False
        logger.info("가상 시리얼 포트 닫힘")

    @property
    def in_waiting(self) -> int:
        return 0


# ════════════════════════════════════════════════════════════
# 시리얼 컨트롤러
# ════════════════════════════════════════════════════════════
class SerialController:
    """
    휴머노이드 로봇 시리얼 제어 클래스

    원본 setHumanoidMotion() 동작 방식:
      1. 15바이트 패킷 생성
      2. ser.write(bytearray(packet)) + ser.flush()

    추가 기능:
      - 자동 포트 탐색 (/dev/ttyUSB*, /dev/ttyACM*, /dev/ttyAMA*)
      - 하드웨어 없을 때 가상 포트 자동 폴백
      - 송신 큐 스레드 (논블로킹 — STT/TTS 루프 차단 없음)
      - Watchdog 자동 재연결
      - 복귀 모션(IDLE=1) 자동 전송 타이머
      - ROS2 serial mirror: 전송 패킷을 /robot/serial/command 에 미러링
    """

    def __init__(self, config: dict):
        self.config       = config
        self.port         = config.get("port", "auto")
        self.baudrate     = config.get("baudrate", 115200)
        self.timeout      = config.get("timeout", 1.0)
        self.virtual_mode = config.get("virtual_mode", False)
        self.reconnect_interval = config.get("reconnect_interval_sec", 5)

        # 모션 복귀 타이머 (원본: 7초 후 IDLE 복귀)
        self.motion_duration_sec = config.get("motion_duration_sec", 7.0)
        self.idle_after_motion   = config.get("idle_after_motion", True)

        self._serial    = None
        self._connected = False
        self._virtual   = False

        self._tx_queue  = queue.Queue(maxsize=50)
        self._running   = False
        self._tx_thread: Optional[threading.Thread] = None
        self._rx_thread: Optional[threading.Thread] = None
        self._wd_thread: Optional[threading.Thread] = None
        self._lock      = threading.Lock()

        # ROS2 브릿지 참조 (set_ros2_bridge() 로 주입)
        self._ros2 = None

        # RX 콜백 (외부에서 등록 가능)
        self._rx_callback: Optional[Callable[[int], None]] = None

        self._stats = {
            "tx_count"    : 0,
            "tx_error"    : 0,
            "rx_count"    : 0,
            "reconnects"  : 0,
            "last_motion" : 0,
        }

    # ── ROS2 브릿지 주입 ─────────────────────────────────
    def set_ros2_bridge(self, ros2_bridge) -> None:
        """
        ROS2Bridge 인스턴스를 주입합니다.
        주입 후 send_motion() 시 /robot/serial/command 토픽에 자동 미러링됩니다.

        Args:
            ros2_bridge: ROS2Bridge 인스턴스 (또는 None)
        """
        self._ros2 = ros2_bridge
        if ros2_bridge is not None:
            logger.info("✅ SerialController ↔ ROS2Bridge 미러링 연결됨")
        else:
            logger.info("SerialController: ROS2 미러링 해제")

    # ── RX 콜백 등록 ─────────────────────────────────────
    def register_rx_callback(self, callback: Callable[[int], None]) -> None:
        """
        로봇 응답 수신 시 호출될 콜백 등록
        callback(motion_index: int) 형태
        """
        self._rx_callback = callback

    # ── 연결 ─────────────────────────────────────────────
    def connect(self) -> bool:
        """
        시리얼 포트에 연결합니다.
        virtual_mode=True 이거나 포트를 찾지 못하면 가상 포트로 폴백합니다.
        Returns:
            True  = 실제 하드웨어 포트에 연결됨
            False = 가상 포트로 폴백됨
        """
        if self.virtual_mode:
            self._use_virtual()
            self._start_threads()
            return True

        port = self._resolve_port()
        if port and self._open_port(port):
            self._connected = True
            self._virtual   = False
            self._start_threads()
            logger.info(f"✅ 시리얼 연결 성공: {port} @ {self.baudrate}bps")
            # 연결 직후 기본 자세
            self.send_motion(MOTION.IDLE, source="init", description="초기 자세")
            return True

        logger.warning("⚠️  시리얼 포트 없음 → 가상 모드로 폴백")
        self._use_virtual()
        self._start_threads()
        return False

    def _resolve_port(self) -> Optional[str]:
        fixed = self.config.get("port", "auto")
        if fixed != "auto":
            return fixed if os.path.exists(fixed) else None

        candidates = []
        try:
            import serial.tools.list_ports
            candidates = [p.device for p in serial.tools.list_ports.comports()]
            logger.info(f"감지된 포트: {candidates}")
        except Exception:
            pass

        if not candidates:
            import glob
            for pat in ["/dev/ttyUSB*", "/dev/ttyACM*", "/dev/ttyAMA*", "/dev/serial*"]:
                candidates += glob.glob(pat)

        # 우선순위: USB → ACM → AMA
        for prefix in ["/dev/ttyUSB", "/dev/ttyACM", "/dev/ttyAMA"]:
            for p in sorted(candidates):
                if p.startswith(prefix):
                    logger.info(f"포트 선택: {p}")
                    return p
        return candidates[0] if candidates else None

    def _open_port(self, port: str) -> bool:
        try:
            import serial
            self._serial = serial.Serial(
                port     = port,
                baudrate = self.baudrate,
                timeout  = self.timeout,
                bytesize = serial.EIGHTBITS,
                parity   = serial.PARITY_NONE,
                stopbits = serial.STOPBITS_ONE,
            )
            time.sleep(0.1)
            self._serial.reset_input_buffer()
            self._serial.reset_output_buffer()
            return True
        except Exception as e:
            logger.error(f"포트 열기 실패 ({port}): {e}")
            return False

    def _use_virtual(self):
        self._serial    = _VirtualSerial()
        self._connected = True
        self._virtual   = True

    # ── 스레드 ────────────────────────────────────────────
    def _start_threads(self):
        self._running   = True
        self._tx_thread = threading.Thread(target=self._tx_worker, name="robot-tx", daemon=True)
        self._rx_thread = threading.Thread(target=self._rx_worker, name="robot-rx", daemon=True)
        self._wd_thread = threading.Thread(target=self._watchdog,  name="robot-wd", daemon=True)
        self._tx_thread.start()
        self._rx_thread.start()
        self._wd_thread.start()
        logger.info("시리얼 TX / RX / Watchdog 스레드 시작")

    def disconnect(self):
        """스레드를 종료하고 포트를 닫습니다."""
        self._running = False
        try:
            self._tx_queue.put_nowait(None)   # TX 워커 종료 신호
        except queue.Full:
            pass
        for t in (self._tx_thread, self._rx_thread, self._wd_thread):
            if t and t.is_alive():
                t.join(timeout=2.0)
        with self._lock:
            if self._serial and self._serial.is_open:
                self._serial.close()
        self._connected = False
        logger.info("시리얼 연결 종료")

    # ════════════════════════════════════════════════════════
    # 핵심 API: send_motion()
    # 원본 setHumanoidMotion() 에 해당
    # ════════════════════════════════════════════════════════
    def send_motion(self,
                    motion_index: int,
                    speed: int       = PacketBuilder.DEFAULT_SPEED,
                    source: str      = "llm",
                    description: str = "") -> bool:
        """
        모션 번호 → 15바이트 패킷 → 시리얼 전송 (논블로킹)

        Args:
            motion_index : 로봇 내장 모션 번호 (예: 19=인사, 18=손흔들기)
            speed        : 동작 속도 (기본 100)
            source       : 명령 출처 로그용 ("llm" / "event" / "emotion" / "manual")
            description  : 로그용 설명
        Returns:
            True  = 큐에 삽입 성공
            False = 미연결 또는 큐 가득 참
        """
        if not self._connected:
            logger.warning(f"미연결 → 모션 무시: motion={motion_index}")
            return False
        try:
            cmd = MotionCommand(
                motion_index = motion_index,
                speed        = speed,
                source       = source,
                description  = description or f"motion_{motion_index}",
            )
            self._tx_queue.put_nowait(cmd)
            return True
        except queue.Full:
            logger.warning(f"TX 큐 가득 참 → 드롭: motion={motion_index}")
            self._stats["tx_error"] += 1
            return False

    def send_motion_with_return(self,
                                motion_index: int,
                                speed: int          = PacketBuilder.DEFAULT_SPEED,
                                duration_sec: float = None,
                                source: str         = "llm") -> bool:
        """
        모션 전송 → duration_sec 후 IDLE(1) 자동 복귀
        원본 코드의 "7초 후 1번 복귀" 로직 재현

        Args:
            motion_index : 전송할 모션 번호
            speed        : 동작 속도
            duration_sec : 복귀까지 대기 시간 (None이면 settings 기본값 사용)
            source       : 명령 출처
        """
        ok = self.send_motion(motion_index, speed, source)
        if ok and self.idle_after_motion:
            dur = duration_sec if duration_sec is not None else self.motion_duration_sec

            def _return():
                time.sleep(dur)
                logger.debug(f"복귀 타이머 → IDLE (motion={MOTION.IDLE})")
                self.send_motion(MOTION.IDLE, source="auto_return", description="자동 복귀")

            threading.Thread(target=_return, name="motion-return", daemon=True).start()
        return ok

    # ── TX 워커 ───────────────────────────────────────────
    def _tx_worker(self):
        logger.debug("TX 워커 시작")
        while self._running:
            try:
                cmd = self._tx_queue.get(timeout=0.5)
                if cmd is None:
                    break
                self._do_send(cmd)
            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"TX 워커 오류: {e}")

    def _do_send(self, cmd: MotionCommand):
        """
        실제 15바이트 패킷 전송
        원본 setHumanoidMotion 구현 그대로:
          ser.write(bytearray(packet))
          ser.flush()
        + ROS2 미러링 (set_ros2_bridge() 로 연결된 경우)
        """
        try:
            packet = cmd.to_packet()

            with self._lock:
                if self._serial and self._serial.is_open:
                    self._serial.write(bytearray(packet))
                    self._serial.flush()

            self._stats["tx_count"]   += 1
            self._stats["last_motion"] = cmd.motion_index
            logger.debug(
                f"[TX] motion={cmd.motion_index:3d}  speed={cmd.speed}"
                f"  src={cmd.source}  '{cmd.description}'"
            )

            # ── ROS2 미러링 ──────────────────────────────
            if self._ros2 is not None:
                try:
                    self._ros2.publish_serial_mirror(
                        command    = f"motion_{cmd.motion_index}",
                        params     = cmd.to_dict(),
                        raw_packet = packet.hex(" ").upper(),
                    )
                except Exception as ros_err:
                    logger.debug(f"ROS2 미러링 오류 (무시): {ros_err}")

        except Exception as e:
            logger.error(f"패킷 전송 오류 (motion={cmd.motion_index}): {e}")
            self._stats["tx_error"] += 1
            self._connected = False   # Watchdog 재연결 트리거

    # ── RX 워커 ───────────────────────────────────────────
    def _rx_worker(self):
        """
        로봇 응답 수신 워커
        15바이트 패킷이 쌓이면 패킷을 읽어 콜백 호출
        """
        logger.debug("RX 워커 시작")
        while self._running:
            try:
                if not self._serial or not self._serial.is_open or self._virtual:
                    time.sleep(0.1)
                    continue

                with self._lock:
                    waiting = getattr(self._serial, "in_waiting", 0)

                if waiting >= PacketBuilder.PACKET_LEN:
                    with self._lock:
                        data = self._serial.read(PacketBuilder.PACKET_LEN)
                    if PacketBuilder.verify(data):
                        idx = PacketBuilder.parse_motion_index(data)
                        self._stats["rx_count"] += 1
                        logger.debug(f"[RX] 로봇 응답 motion={idx}")
                        if self._rx_callback and idx is not None:
                            try:
                                self._rx_callback(idx)
                            except Exception as cb_err:
                                logger.error(f"RX 콜백 오류: {cb_err}")
                    else:
                        logger.debug(f"[RX] 잘못된 패킷 수신: {data.hex(' ').upper()}")
                else:
                    time.sleep(0.01)

            except Exception as e:
                logger.error(f"RX 워커 오류: {e}")
                time.sleep(0.1)

    # ── Watchdog ──────────────────────────────────────────
    def _watchdog(self):
        """연결 끊김 감지 후 자동 재연결"""
        logger.debug("Watchdog 시작")
        while self._running:
            time.sleep(self.reconnect_interval)
            if not self._running:
                break
            if not self._connected and not self._virtual:
                logger.warning("🔄 시리얼 재연결 시도...")
                self._stats["reconnects"] += 1
                port = self._resolve_port()
                if port and self._open_port(port):
                    self._connected = True
                    logger.info(f"✅ 재연결 성공: {port}")
                    self.send_motion(MOTION.IDLE, source="watchdog", description="재연결 초기자세")

    # ── 상태 정보 ────────────────────────────────────────
    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def is_virtual(self) -> bool:
        return self._virtual

    def get_stats(self) -> dict:
        return {
            **self._stats,
            "connected": self._connected,
            "virtual"  : self._virtual,
            "port"     : getattr(self._serial, "port", "N/A"),
            "ros2_mirror": self._ros2 is not None,
        }

    def get_port_name(self) -> str:
        return getattr(self._serial, "port", "NOT_CONNECTED") if self._serial else "NOT_CONNECTED"
