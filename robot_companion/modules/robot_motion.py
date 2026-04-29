# ============================================================
# modules/robot_motion.py
# 휴머노이드 로봇 모션 정의 및 15바이트 패킷 프로토콜
# 원본: https://github.com/EmmettHwang/robotControlWithTM
#
# 패킷 구조 (15 bytes):
#   [0xFF][0xFF][0x4C][0x53][0x00][0x00][0x00][0x00]
#   [0x30][0x0C][0x03][motionIndex][0x00][speed][checksum]
#   checksum = sum(packet[6:14]) & 0xFF
#
# 모션 번호 커스터마이징:
#   apply_motion_map(MOTION_MAP) 을 호출하면
#   config/settings.py 의 MOTION_MAP 딕셔너리가 즉시 반영됩니다.
# ============================================================

import struct
import json
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════
# 모션 번호 상수 (로봇 내장 MCU 모션 인덱스)
# ────────────────────────────────────────────────────────────
# ★ 이 값들은 apply_motion_map(MOTION_MAP) 호출로 덮어쓸 수 있습니다.
#   실제 로봇의 모션 번호는 settings.py MOTION_MAP 에서 설정하세요.
# ════════════════════════════════════════════════════════════
class MOTION:
    """
    로봇 내장 모션 인덱스 상수
    - 원본 코드 기본값: 사람 감지→19, 로봇 감지→39, 생활용품→84
    - 수동 버튼: 인사(19), 손흔들기(18), 챔피언(17)
    - 1번: 기본 자세 복귀

    ※ apply_motion_map(MOTION_MAP) 으로 런타임에 덮어쓰기 가능
    """

    # ── 기본 자세 ─────────────────────────────────────────
    IDLE          = 1    # 기본 대기 자세 / 복귀 자세

    # ── 인사/표현 모션 ──────────────────────────────────
    GREETING      = 19   # 인사
    WAVE          = 18   # 손 흔들기
    CHAMPION      = 17   # 챔피언 포즈
    DANCE         = 39   # 댄스
    SPECIAL       = 84   # 특별 동작

    # ── 감정 모션 ─────────────────────────────────────────
    HAPPY         = 19   # 기쁨
    SAD           = 20   # 슬픔
    ANGRY         = 21   # 화남
    ANXIOUS       = 20   # 불안
    NEUTRAL       = 1    # 중립

    # ── 대화 이벤트 모션 ─────────────────────────────────
    LISTENING     = 1    # 듣는 중
    THINKING      = 22   # 생각 중
    SPEAKING      = 1    # 말하는 중
    FAREWELL      = 18   # 작별
    ERROR         = 1    # 오류


# ════════════════════════════════════════════════════════════
# settings.py MOTION_MAP → MOTION 클래스 동적 반영
# ════════════════════════════════════════════════════════════
# settings.py MOTION_MAP 키  →  MOTION 속성명 매핑 테이블
_MOTION_MAP_KEY_TO_ATTR: dict[str, str] = {
    "idle"     : "IDLE",
    "greeting" : "GREETING",
    "farewell" : "FAREWELL",
    "wave"     : "WAVE",
    "dance"    : "DANCE",
    "champion" : "CHAMPION",
    "special"  : "SPECIAL",
    "thinking" : "THINKING",
    "listening": "LISTENING",
    "speaking" : "SPEAKING",
    "error"    : "ERROR",
    "happy"    : "HAPPY",
    "sad"      : "SAD",
    "angry"    : "ANGRY",
    "anxious"  : "ANXIOUS",
    "neutral"  : "NEUTRAL",
}


def apply_motion_map(motion_map: dict) -> None:
    """
    settings.py 의 MOTION_MAP 딕셔너리를 MOTION 클래스 속성에 반영.

    main.py initialize() 에서 다른 모듈 초기화 전에 호출하면
    EMOTION_TO_MOTION / EVENT_TO_MOTION 테이블도 자동으로 갱신됩니다.

    Args:
        motion_map: settings.py 에 정의된 MOTION_MAP 딕셔너리
                    예) {"idle": 1, "greeting": 19, "happy": 19, ...}
    """
    if not motion_map:
        return

    changed = []
    for key, motion_index in motion_map.items():
        attr = _MOTION_MAP_KEY_TO_ATTR.get(key)
        if attr and hasattr(MOTION, attr):
            old = getattr(MOTION, attr)
            if old != motion_index:
                setattr(MOTION, attr, motion_index)
                changed.append(f"{attr}: {old}→{motion_index}")

    if changed:
        logger.info(f"MOTION_MAP 적용: {', '.join(changed)}")
    else:
        logger.debug("MOTION_MAP: 변경 없음 (기본값과 동일)")

    # 매핑 테이블 갱신
    _rebuild_mappings()


def _rebuild_mappings() -> None:
    """MOTION 클래스 변경 후 감정/이벤트 → 모션 매핑 테이블 재구성"""
    global EMOTION_TO_MOTION, EVENT_TO_MOTION

    EMOTION_TO_MOTION.update({
        "happy"  : MOTION.HAPPY,
        "sad"    : MOTION.SAD,
        "angry"  : MOTION.ANGRY,
        "anxious": MOTION.ANXIOUS,
        "neutral": MOTION.NEUTRAL,
    })

    EVENT_TO_MOTION.update({
        "greeting" : MOTION.GREETING,
        "farewell" : MOTION.FAREWELL,
        "thinking" : MOTION.THINKING,
        "listening": MOTION.LISTENING,
        "speaking" : MOTION.SPEAKING,
        "idle"     : MOTION.IDLE,
        "error"    : MOTION.ERROR,
    })


# ── 감정 → 모션 매핑 테이블 ──────────────────────────────
EMOTION_TO_MOTION: dict[str, int] = {
    "happy"  : MOTION.HAPPY,
    "sad"    : MOTION.SAD,
    "angry"  : MOTION.ANGRY,
    "anxious": MOTION.ANXIOUS,
    "neutral": MOTION.NEUTRAL,
}

# ── 대화 이벤트 → 모션 매핑 테이블 ──────────────────────
EVENT_TO_MOTION: dict[str, int] = {
    "greeting" : MOTION.GREETING,
    "farewell" : MOTION.FAREWELL,
    "thinking" : MOTION.THINKING,
    "listening": MOTION.LISTENING,
    "speaking" : MOTION.SPEAKING,
    "idle"     : MOTION.IDLE,
    "error"    : MOTION.ERROR,
}


# ════════════════════════════════════════════════════════════
# 15바이트 패킷 빌더
# 원본 setHumanoidMotion() 구현 그대로
# ════════════════════════════════════════════════════════════
class PacketBuilder:
    """
    원본 setHumanoidMotion() 패킷 생성 로직을 클래스로 캡슐화

    패킷 구조:
    Byte  0: 0xFF  (Header 1)
    Byte  1: 0xFF  (Header 2)
    Byte  2: 0x4C  ('L')
    Byte  3: 0x53  ('S')
    Byte  4: 0x00
    Byte  5: 0x00
    Byte  6: 0x00
    Byte  7: 0x00
    Byte  8: 0x30
    Byte  9: 0x0C
    Byte 10: 0x03
    Byte 11: motionIndex  ← 모션 번호
    Byte 12: 0x00
    Byte 13: speed        ← 속도 (기본 100)
    Byte 14: checksum     ← sum(packet[6:14]) & 0xFF
    """

    PACKET_LEN    = 15
    DEFAULT_SPEED = 100

    @staticmethod
    def build(motion_index: int, speed: int = DEFAULT_SPEED) -> bytes:
        """
        모션 번호 → 15바이트 패킷 생성
        (원본 setHumanoidMotion() 로직 그대로)
        """
        if not (0 <= motion_index <= 255):
            raise ValueError(f"motion_index 범위 초과: {motion_index} (0~255)")
        if not (0 <= speed <= 255):
            speed = max(0, min(255, speed))

        packet = [
            0xFF, 0xFF, 0x4C, 0x53,   # 헤더
            0x00, 0x00,                # 예약
            0x00, 0x00,                # 예약
            0x30, 0x0C, 0x03,          # 고정 커맨드
            motion_index & 0xFF,       # 모션 인덱스  (byte 11)
            0x00,                      # 예약         (byte 12)
            speed & 0xFF,              # 속도         (byte 13)
            0x00,                      # checksum placeholder (byte 14)
        ]
        # checksum = sum(packet[6:14]) & 0xFF
        packet[14] = sum(packet[6:14]) & 0xFF
        return bytes(packet)

    @staticmethod
    def verify(packet: bytes) -> bool:
        """패킷 유효성 검사 (헤더 + 체크섬)"""
        if len(packet) != PacketBuilder.PACKET_LEN:
            return False
        if packet[0] != 0xFF or packet[1] != 0xFF:
            return False
        expected_csum = sum(packet[6:14]) & 0xFF
        return packet[14] == expected_csum

    @staticmethod
    def parse_motion_index(packet: bytes) -> Optional[int]:
        """수신 패킷에서 모션 인덱스 추출"""
        if not PacketBuilder.verify(packet):
            return None
        return packet[11]

    @staticmethod
    def describe(packet: bytes) -> str:
        """패킷을 사람이 읽기 쉬운 문자열로 변환 (디버그용)"""
        if len(packet) != PacketBuilder.PACKET_LEN:
            return f"[INVALID LEN={len(packet)}] {packet.hex(' ').upper()}"
        motion = packet[11]
        speed  = packet[13]
        csum   = packet[14]
        ok     = "✓" if PacketBuilder.verify(packet) else "✗"
        return (
            f"motion={motion:3d}  speed={speed:3d}  "
            f"csum=0x{csum:02X}{ok}  "
            f"hex={packet.hex(' ').upper()}"
        )


# ════════════════════════════════════════════════════════════
# 모션 명령 데이터클래스
# ════════════════════════════════════════════════════════════
@dataclass
class MotionCommand:
    """로봇에 전송할 모션 명령"""
    motion_index : int
    speed        : int   = PacketBuilder.DEFAULT_SPEED
    source       : str   = "llm"      # "llm" / "event" / "emotion" / "manual"
    description  : str   = ""         # 로그용 설명
    priority     : int   = 5          # 1(긴급) ~ 10(낮음)

    def __post_init__(self):
        if not self.description:
            self.description = f"motion_{self.motion_index}"

    def to_packet(self) -> bytes:
        """15바이트 패킷으로 직렬화"""
        return PacketBuilder.build(self.motion_index, self.speed)

    def to_dict(self) -> dict:
        """ROS2 퍼블리시 / 로그용 딕셔너리"""
        return {
            "motion_index": self.motion_index,
            "speed"       : self.speed,
            "source"      : self.source,
            "description" : self.description,
        }

    def packet_hex(self) -> str:
        """패킷을 hex 문자열로 반환 (디버그용)"""
        return PacketBuilder.describe(self.to_packet())
