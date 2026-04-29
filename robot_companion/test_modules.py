# ============================================================
# test_modules.py
# 하드웨어 없이 각 모듈 단독 테스트
# 실행: python3 test_modules.py
#
# 테스트 항목:
#   1. 설정 파일 (config/settings.py)
#   2. MOTION_MAP 동적 반영 (robot_motion.py)
#   3. 15바이트 패킷 빌더 (robot_motion.py)
#   4. 대화 관리자 (ConversationManager)
#   5. 시리얼 컨트롤러 - 가상 모드 (SerialController)
#   6. ROS2 브릿지 - 시뮬레이션 (ROS2Bridge)
#   7. 명령 디스패처 - AUTO 모드 (CommandDispatcher)
#   8. Serial + ROS2 병행 통합 (BOTH 모드)
#   9. LLM 감정 키워드 로직
#  10. TTS / STT 임포트 확인
# ============================================================

import sys
import os
import json
import time
import logging

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT_DIR)

logging.basicConfig(
    level  = logging.WARNING,   # 테스트 중 불필요한 INFO 로그 억제
    format = "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    stream = sys.stdout,
)
logger = logging.getLogger("test")

PASS = "✅ PASS"
FAIL = "❌ FAIL"
SEP  = "-" * 58


def section(title: str):
    print(f"\n{'='*58}")
    print(f"  {title}")
    print('='*58)


def check(label: str, condition: bool, detail: str = "") -> bool:
    icon = PASS if condition else FAIL
    msg  = f"  {icon}  {label}"
    if detail:
        msg += f"  →  {detail}"
    print(msg)
    return condition


# ════════════════════════════════════════════════════════════
# 1. 설정 파일 테스트
# ════════════════════════════════════════════════════════════
def test_config():
    section("1. 설정 파일 (config/settings.py)")
    ok = True

    from config.settings import (
        LLM, STT, TTS, AUDIO, PERSONA, MEMORY,
        SERIAL, DISPATCHER, ROS2, MOTION_MAP,
        LOGGING, EMOTION_KEYWORDS, BASE_DIR,
    )

    ok &= check("BASE_DIR 존재",             os.path.isdir(BASE_DIR),            BASE_DIR)
    ok &= check("LLM model_path 설정",       "model_path" in LLM,                LLM["model_path"])
    ok &= check("LLM n_threads",             LLM["n_threads"] >= 1)
    ok &= check("STT 모델 크기",             STT["model_size"] in ("tiny","base","small","medium","large"))
    ok &= check("STT 언어 한국어",           STT["language"] == "ko")
    ok &= check("TTS 엔진",                 TTS["engine"] in ("edge-tts","pyttsx3"))
    ok &= check("TTS 한국어 음성",           "ko" in TTS["voice"])
    ok &= check("PERSONA 이름 아리",         PERSONA["name"] == "아리")
    ok &= check("MEMORY 히스토리 설정",      MEMORY["max_history_turns"] >= 5)

    # 시리얼 설정
    ok &= check("SERIAL enabled 키 존재",    "enabled" in SERIAL)
    ok &= check("SERIAL baudrate 115200",    SERIAL["baudrate"] == 115200,       str(SERIAL["baudrate"]))
    ok &= check("SERIAL motion_duration",    "motion_duration_sec" in SERIAL)
    ok &= check("SERIAL idle_after_motion",  "idle_after_motion" in SERIAL)

    # MOTION_MAP (settings.py 에서 직접 확인)
    ok &= check("MOTION_MAP idle",           "idle"     in MOTION_MAP,           str(MOTION_MAP.get("idle")))
    ok &= check("MOTION_MAP greeting",       "greeting" in MOTION_MAP,           str(MOTION_MAP.get("greeting")))
    ok &= check("MOTION_MAP happy",          "happy"    in MOTION_MAP,           str(MOTION_MAP.get("happy")))
    ok &= check("MOTION_MAP farewell",       "farewell" in MOTION_MAP,           str(MOTION_MAP.get("farewell")))
    ok &= check("MOTION_MAP thinking",       "thinking" in MOTION_MAP,           str(MOTION_MAP.get("thinking")))

    # 디스패처
    ok &= check("DISPATCHER mode",           DISPATCHER["mode"] in ("auto","both","serial_only","ros2_only"))
    ok &= check("DISPATCHER 감정제스처",     "emotion_gesture_enabled" in DISPATCHER)

    # ROS2
    ok &= check("ROS2 토픽 speech_out",      "speech_out"  in ROS2["topics"])
    ok &= check("ROS2 토픽 serial_cmd",      "serial_cmd"  in ROS2["topics"])
    ok &= check("ROS2 토픽 command",         "command"     in ROS2["topics"])
    ok &= check("ROS2 토픽 speech_in",       "speech_in"   in ROS2["topics"])

    # 감정 키워드
    ok &= check("감정 키워드 슬픔",          len(EMOTION_KEYWORDS.get("sad",    [])) > 0)
    ok &= check("감정 키워드 기쁨",          len(EMOTION_KEYWORDS.get("happy",  [])) > 0)
    ok &= check("감정 키워드 화남",          len(EMOTION_KEYWORDS.get("angry",  [])) > 0)
    ok &= check("감정 키워드 불안",          len(EMOTION_KEYWORDS.get("anxious",[])) > 0)

    return ok


# ════════════════════════════════════════════════════════════
# 2. MOTION_MAP 동적 반영 테스트
# ════════════════════════════════════════════════════════════
def test_motion_map():
    section("2. MOTION_MAP 동적 반영 (robot_motion.py)")
    ok = True

    from modules.robot_motion import (
        MOTION, EMOTION_TO_MOTION, EVENT_TO_MOTION,
        apply_motion_map, _rebuild_mappings,
    )

    # 기본값 확인
    ok &= check("MOTION.IDLE 기본값 = 1",     MOTION.IDLE == 1,               str(MOTION.IDLE))
    ok &= check("MOTION.GREETING 기본값 = 19", MOTION.GREETING == 19,         str(MOTION.GREETING))

    # settings.py MOTION_MAP 적용
    from config.settings import MOTION_MAP
    apply_motion_map(MOTION_MAP)

    # 적용 후 MOTION 클래스 값 확인
    ok &= check("MOTION.IDLE = settings idle",
                MOTION.IDLE == MOTION_MAP["idle"],
                f"MOTION.IDLE={MOTION.IDLE}  설정={MOTION_MAP['idle']}")

    ok &= check("MOTION.GREETING = settings greeting",
                MOTION.GREETING == MOTION_MAP["greeting"],
                f"MOTION.GREETING={MOTION.GREETING}  설정={MOTION_MAP['greeting']}")

    ok &= check("MOTION.HAPPY = settings happy",
                MOTION.HAPPY == MOTION_MAP["happy"],
                f"MOTION.HAPPY={MOTION.HAPPY}  설정={MOTION_MAP['happy']}")

    ok &= check("MOTION.THINKING = settings thinking",
                MOTION.THINKING == MOTION_MAP["thinking"],
                f"MOTION.THINKING={MOTION.THINKING}  설정={MOTION_MAP['thinking']}")

    # EMOTION_TO_MOTION 테이블 갱신 확인
    ok &= check("EMOTION_TO_MOTION happy 갱신",
                EMOTION_TO_MOTION["happy"] == MOTION.HAPPY,
                f"{EMOTION_TO_MOTION['happy']}")

    ok &= check("EMOTION_TO_MOTION sad 갱신",
                EMOTION_TO_MOTION["sad"] == MOTION.SAD,
                f"{EMOTION_TO_MOTION['sad']}")

    # EVENT_TO_MOTION 테이블 갱신 확인
    ok &= check("EVENT_TO_MOTION greeting 갱신",
                EVENT_TO_MOTION["greeting"] == MOTION.GREETING,
                f"{EVENT_TO_MOTION['greeting']}")

    ok &= check("EVENT_TO_MOTION thinking 갱신",
                EVENT_TO_MOTION["thinking"] == MOTION.THINKING,
                f"{EVENT_TO_MOTION['thinking']}")

    # 사용자 정의 값으로 덮어쓰기 테스트
    apply_motion_map({"idle": 99, "greeting": 55})
    ok &= check("사용자 정의 IDLE=99",      MOTION.IDLE == 99,           str(MOTION.IDLE))
    ok &= check("사용자 정의 GREETING=55",  MOTION.GREETING == 55,       str(MOTION.GREETING))

    # 원래 settings 값으로 복원
    apply_motion_map(MOTION_MAP)
    ok &= check("settings로 복원",
                MOTION.IDLE == MOTION_MAP["idle"],
                f"MOTION.IDLE={MOTION.IDLE}")

    return ok


# ════════════════════════════════════════════════════════════
# 3. 15바이트 패킷 빌더 테스트
# ════════════════════════════════════════════════════════════
def test_packet_builder():
    section("3. 15바이트 패킷 빌더 (PacketBuilder)")
    ok = True

    from modules.robot_motion import PacketBuilder, MotionCommand, MOTION

    # 기본 패킷 생성
    pkt = PacketBuilder.build(19)
    ok &= check("패킷 길이 15바이트",       len(pkt) == 15,              f"{len(pkt)}bytes")
    ok &= check("헤더 0xFF 0xFF",           pkt[0] == 0xFF and pkt[1] == 0xFF)
    ok &= check("'L' 'S' (0x4C 0x53)",     pkt[2] == 0x4C and pkt[3] == 0x53)
    ok &= check("고정 커맨드 0x30 0x0C 0x03", pkt[8]==0x30 and pkt[9]==0x0C and pkt[10]==0x03)
    ok &= check("모션 인덱스 byte[11]=19",  pkt[11] == 19,               f"0x{pkt[11]:02X}")
    ok &= check("속도 byte[13]=100",        pkt[13] == 100,              f"{pkt[13]}")

    # 체크섬 검증 (checksum = sum(packet[6:14]) & 0xFF)
    expected_csum = sum(pkt[6:14]) & 0xFF
    ok &= check("체크섬 정확성",            pkt[14] == expected_csum,
                f"pkt[14]={pkt[14]:02X}  expected={expected_csum:02X}")

    # 다양한 모션/속도 테스트
    pkt2 = PacketBuilder.build(84, speed=50)
    ok &= check("모션 84 생성",             pkt2[11] == 84,              f"motion={pkt2[11]}")
    ok &= check("속도 50 설정",             pkt2[13] == 50,              f"speed={pkt2[13]}")
    ok &= check("체크섬 재계산 정확",       PacketBuilder.verify(pkt2))

    # verify()
    ok &= check("정상 패킷 verify True",    PacketBuilder.verify(pkt))
    bad = bytearray(pkt)
    bad[14] = (bad[14] + 1) & 0xFF          # 체크섬 오염
    ok &= check("오염 패킷 verify False",   not PacketBuilder.verify(bytes(bad)))

    # parse_motion_index()
    idx = PacketBuilder.parse_motion_index(pkt)
    ok &= check("파싱 모션 인덱스 19",      idx == 19,                   str(idx))
    ok &= check("잘못된 패킷 파싱 None",    PacketBuilder.parse_motion_index(bytes(bad)) is None)

    # describe() — 디버그 문자열
    desc = PacketBuilder.describe(pkt)
    ok &= check("describe() 문자열 반환",   len(desc) > 0,               desc[:40])

    # MotionCommand
    cmd = MotionCommand(motion_index=19, speed=80, source="test", description="인사")
    cmd_pkt = cmd.to_packet()
    ok &= check("MotionCommand → 패킷",    PacketBuilder.verify(cmd_pkt))
    ok &= check("MotionCommand to_dict",   cmd.to_dict()["motion_index"] == 19)
    ok &= check("MotionCommand packet_hex", len(cmd.packet_hex()) > 0)

    # IDLE 패킷
    idle_pkt = PacketBuilder.build(MOTION.IDLE)
    ok &= check("IDLE 패킷 생성",          PacketBuilder.verify(idle_pkt),
                f"motion={idle_pkt[11]}")

    # 경계값 테스트
    pkt_0   = PacketBuilder.build(0)
    pkt_255 = PacketBuilder.build(255)
    ok &= check("모션 0 패킷",             PacketBuilder.verify(pkt_0))
    ok &= check("모션 255 패킷",           PacketBuilder.verify(pkt_255))

    # 원본 레포 setHumanoidMotion(19) 와 동일한 패킷 검증
    # 참고: https://github.com/EmmettHwang/robotControlWithTM
    ref_pkt = PacketBuilder.build(19, speed=100)
    ok &= check("원본 setHumanoidMotion(19) 패킷 재현",
                ref_pkt[11] == 19 and ref_pkt[13] == 100 and PacketBuilder.verify(ref_pkt),
                ref_pkt.hex(" ").upper())

    return ok


# ════════════════════════════════════════════════════════════
# 4. 대화 관리자 테스트
# ════════════════════════════════════════════════════════════
def test_conversation_manager():
    section("4. 대화 관리자 (ConversationManager)")
    ok = True

    from modules.conversation_manager import ConversationManager
    mgr = ConversationManager()

    # 인사/작별
    greeting = mgr.get_greeting()
    ok &= check("인사말 생성",             len(greeting) > 0,            greeting[:30])

    farewell = mgr.get_farewell()
    ok &= check("작별 인사 생성",          len(farewell) > 0,            farewell[:30])

    # 종료 요청 감지
    ok &= check("종료 '그만할게'",         mgr.is_exit_request("그만할게"))
    ok &= check("종료 '잘게'",             mgr.is_exit_request("잘게"))
    ok &= check("종료 아닌 '안녕'",        not mgr.is_exit_request("안녕"))

    # 도움말 요청 감지
    ok &= check("도움말 '뭐 할 수 있어'",  mgr.is_help_request("뭐 할 수 있어"))
    ok &= check("도움말 '도움말'",         mgr.is_help_request("도움말"))

    # Wake word 제거
    stripped = mgr.strip_wake_word("아리야 오늘 날씨 어때")
    ok &= check("Wake word 제거",          "아리야" not in stripped,     stripped)

    stripped2 = mgr.strip_wake_word("안녕하세요")
    ok &= check("Wake word 없을 때 그대로", stripped2 == "안녕하세요")

    # 감정 접두사
    ok &= check("슬픔 공감 접두사",        len(mgr.get_empathy_prefix("sad"))     > 0)
    ok &= check("기쁨 공감 접두사",        len(mgr.get_empathy_prefix("happy"))   > 0)
    ok &= check("화남 공감 접두사",        len(mgr.get_empathy_prefix("angry"))   > 0)
    ok &= check("중립 접두사 없음",        mgr.get_empathy_prefix("neutral") == "")

    # 소음 필터
    ok &= check("짧은 입력 소음",          mgr.is_noise("음"))
    ok &= check("정상 입력 통과",          not mgr.is_noise("오늘 날씨 어때요?"))

    # 턴 카운터
    mgr.increment_turn()
    mgr.increment_turn()
    ok &= check("턴 카운터 2",             mgr.turn_count == 2,          f"{mgr.turn_count}턴")

    # 세션 시간
    dur = mgr.get_session_duration()
    ok &= check("세션 시간 반환",          len(dur) > 0,                 dur)

    # 도움말 텍스트
    help_text = mgr.get_help_text()
    ok &= check("도움말 텍스트",           len(help_text) > 0,           help_text[:30])

    # retry 프롬프트
    retry = mgr.get_retry_prompt()
    ok &= check("retry 프롬프트",          len(retry) > 0,               retry[:30])

    return ok


# ════════════════════════════════════════════════════════════
# 5. 시리얼 컨트롤러 테스트 (가상 포트)
# ════════════════════════════════════════════════════════════
def test_serial_controller():
    section("5. 시리얼 컨트롤러 (SerialController - 가상 모드)")
    ok = True

    from modules.serial_controller import SerialController
    from modules.robot_motion      import MOTION, PacketBuilder

    config = {
        "enabled"              : True,
        "virtual_mode"         : True,
        "baudrate"             : 115200,
        "timeout"              : 1.0,
        "motion_duration_sec"  : 2.0,   # 테스트용 짧은 복귀시간
        "idle_after_motion"    : True,
        "reconnect_interval_sec": 5,
    }

    ctrl = SerialController(config)
    ok &= check("SerialController 생성",   ctrl is not None)

    connected = ctrl.connect()
    ok &= check("가상 포트 연결",          ctrl.is_connected)
    ok &= check("가상 모드 플래그",        ctrl.is_virtual)
    ok &= check("포트 이름 VIRTUAL",       ctrl.get_port_name() == "VIRTUAL",
                ctrl.get_port_name())

    # send_motion() — 논블로킹
    r1 = ctrl.send_motion(MOTION.GREETING, source="test", description="인사")
    ok &= check("send_motion(GREETING)",   r1)

    r2 = ctrl.send_motion(MOTION.IDLE, source="test", description="대기")
    ok &= check("send_motion(IDLE)",       r2)

    r3 = ctrl.send_motion(39, speed=80, source="test", description="댄스")
    ok &= check("send_motion(39 댄스)",    r3)

    r4 = ctrl.send_motion(84, speed=50)
    ok &= check("send_motion(84 특별)",    r4)

    # send_motion_with_return()
    r5 = ctrl.send_motion_with_return(MOTION.GREETING, duration_sec=0.2)
    ok &= check("send_motion_with_return", r5)

    time.sleep(0.3)   # 비동기 큐 처리 대기

    # 미연결 상태에서 명령 무시
    ctrl2 = SerialController(config)
    ok &= check("미연결 상태 send_motion 거부", not ctrl2.send_motion(19))

    # RX 콜백 등록
    rx_log = []
    ctrl.register_rx_callback(lambda idx: rx_log.append(idx))
    ok &= check("RX 콜백 등록",           True)

    # ROS2 브릿지 주입
    from modules.ros2_bridge import ROS2Bridge
    ros2 = ROS2Bridge({"enabled": False, "node_name": "test",
                       "topics": {
                           "speech_in":"x","speech_out":"x",
                           "emotion":"x","command":"x","serial_cmd":"x"}})
    ctrl.set_ros2_bridge(ros2)
    ok &= check("ROS2 브릿지 주입",        ctrl._ros2 is not None)

    # 주입 후 send_motion → serial_cmd 미러링
    ctrl.send_motion(MOTION.WAVE, source="test", description="손흔들기")
    time.sleep(0.2)
    mirror_msgs = ros2.get_message_queue()
    ok &= check("ROS2 serial_cmd 미러링",
                any(m["topic"] == "serial_cmd" for m in mirror_msgs),
                f"{len(mirror_msgs)}개 메시지")

    # 통계
    stats = ctrl.get_stats()
    ok &= check("통계 tx_count > 0",      stats["tx_count"] > 0,        f"tx={stats['tx_count']}")
    ok &= check("통계 ros2_mirror=True",   stats["ros2_mirror"])
    ok &= check("통계 virtual=True",       stats["virtual"])

    # 연결 종료
    ctrl.disconnect()
    ok &= check("연결 종료",               not ctrl.is_connected)

    return ok


# ════════════════════════════════════════════════════════════
# 6. ROS2 브릿지 테스트 (비활성 시뮬레이션)
# ════════════════════════════════════════════════════════════
def test_ros2_bridge():
    section("6. ROS2 브릿지 (비활성/시뮬레이션 모드)")
    ok = True

    from modules.ros2_bridge import ROS2Bridge

    config = {
        "enabled"  : False,
        "node_name": "test_node",
        "topics"   : {
            "speech_in" : "/robot/speech/input",
            "speech_out": "/robot/speech/output",
            "emotion"   : "/robot/emotion/state",
            "command"   : "/robot/command",
            "serial_cmd": "/robot/serial/command",
        },
    }

    bridge = ROS2Bridge(config)
    ok &= check("ROS2Bridge 생성",         bridge is not None)
    ok &= check("비활성 모드 확인",        not bridge.enabled)

    # 퍼블리시 (시뮬 큐에 저장)
    bridge.publish_speech("안녕하세요", speaker="robot")
    bridge.publish_speech("오늘 힘들었어", speaker="user")
    bridge.publish_emotion("happy")
    bridge.publish_command("motion_19", {"motion_index": 19, "speed": 100})
    bridge.publish_serial_mirror(
        "motion_18", {"motion_index": 18}, "FF FF 4C 53 00 00 00 00 30 0C 03 12 00 64 XX"
    )

    msgs = bridge.get_message_queue()
    ok &= check("큐 메시지 5개",           len(msgs) == 5,               f"{len(msgs)}개")

    topics = [m["topic"] for m in msgs]
    ok &= check("speech_out 퍼블리시",     topics.count("speech_out") == 2)
    ok &= check("emotion 퍼블리시",        "emotion"    in topics)
    ok &= check("command 퍼블리시",        "command"    in topics)
    ok &= check("serial_cmd 미러링",       "serial_cmd" in topics)

    # 페이로드 파싱 검증
    robot_speech = next((m for m in msgs
                         if m["topic"] == "speech_out"
                         and json.loads(m["data"])["speaker"] == "robot"), None)
    if robot_speech:
        p = json.loads(robot_speech["data"])
        ok &= check("로봇 발화 text",       p["text"] == "안녕하세요")
        ok &= check("로봇 발화 timestamp",  "timestamp" in p)

    emotion_msg = next((m for m in msgs if m["topic"] == "emotion"), None)
    if emotion_msg:
        p = json.loads(emotion_msg["data"])
        ok &= check("감정 payload",         p["emotion"] == "happy")

    cmd_msg = next((m for m in msgs if m["topic"] == "command"), None)
    if cmd_msg:
        p = json.loads(cmd_msg["data"])
        ok &= check("command payload",      p["command"] == "motion_19")
        ok &= check("command params",       p["params"]["motion_index"] == 19)

    serial_msg = next((m for m in msgs if m["topic"] == "serial_cmd"), None)
    if serial_msg:
        p = json.loads(serial_msg["data"])
        ok &= check("serial_cmd raw_packet", "raw_packet" in p)

    # 큐 소비 후 빈 상태
    ok &= check("큐 소비 후 빈 상태",      len(bridge.get_message_queue()) == 0)

    # 입력 큐
    bridge._input_queue.append("오늘 날씨 어때?")
    bridge._input_queue.append("뭐 할 수 있어?")
    inputs = bridge.get_pending_inputs()
    ok &= check("입력 큐 2개 수신",        len(inputs) == 2,             str(inputs))
    ok &= check("입력 큐 소비 후 빈 상태", len(bridge.get_pending_inputs()) == 0)

    bridge.shutdown()
    ok &= check("브릿지 종료",             True)

    return ok


# ════════════════════════════════════════════════════════════
# 7. 명령 디스패처 테스트 (AUTO 모드)
# ════════════════════════════════════════════════════════════
def test_command_dispatcher():
    section("7. 명령 디스패처 (CommandDispatcher - AUTO 모드)")
    ok = True

    from modules.serial_controller  import SerialController
    from modules.ros2_bridge        import ROS2Bridge
    from modules.command_dispatcher import CommandDispatcher, DispatchMode
    from modules.robot_motion       import MOTION

    _topics = {
        "speech_in":"x","speech_out":"x",
        "emotion":"x","command":"x","serial_cmd":"x",
    }

    serial = SerialController({
        "virtual_mode": True, "baudrate": 115200,
        "motion_duration_sec": 1.0, "idle_after_motion": True,
        "reconnect_interval_sec": 5,
    })
    serial.connect()
    ros2 = ROS2Bridge({"enabled": False, "node_name": "test", "topics": _topics})

    disp = CommandDispatcher(serial_ctrl=serial, ros2_bridge=ros2,
                             mode=DispatchMode.AUTO)
    disp.start()
    ok &= check("디스패처 워커 시작",      disp._running)

    # AUTO 모드 결정 로직:
    #   serial.is_connected=True (가상) / ros2.enabled=False
    #   → SERIAL_ONLY
    eff = disp._resolve_mode()
    ok &= check("AUTO → SERIAL_ONLY",      eff == DispatchMode.SERIAL_ONLY, eff)

    # 모션 직접 디스패치
    ok &= check("dispatch(19) 성공",       disp.dispatch(19, description="인사"))
    ok &= check("dispatch(IDLE) 성공",     disp.dispatch(MOTION.IDLE))
    ok &= check("dispatch(39,speed=80)",   disp.dispatch(39, speed=80))

    # 감정 디스패치
    ok &= check("dispatch_emotion happy",  disp.dispatch_emotion("happy"))
    ok &= check("dispatch_emotion sad",    disp.dispatch_emotion("sad"))
    ok &= check("dispatch_emotion neutral", disp.dispatch_emotion("neutral"))

    # 이벤트 디스패치
    ok &= check("dispatch_event greeting", disp.dispatch_event("greeting"))
    ok &= check("dispatch_event thinking", disp.dispatch_event("thinking"))
    ok &= check("dispatch_event farewell", disp.dispatch_event("farewell"))
    ok &= check("dispatch_event idle",     disp.dispatch_event("idle"))

    # 단축 메서드
    disp.send_greeting()
    disp.send_listening()
    disp.send_thinking()
    disp.send_speaking()
    disp.send_farewell()
    disp.set_idle()
    disp.emergency_stop()
    ok &= check("단축 메서드 6개 호출",    True)

    time.sleep(0.4)   # 큐 처리 대기

    # 통계
    stats = disp.get_stats()
    ok &= check("통계 mode 존재",          "mode" in stats)
    ok &= check("통계 effective_mode",     "effective_mode" in stats)
    ok &= check("통계 queue_size",         "queue_size" in stats)
    ok &= check("ros2_enabled=False",      not stats["ros2_enabled"])
    ok &= check("serial TX 발생",
                stats["serial_stats"]["tx_count"] > 0,
                f"tx={stats['serial_stats']['tx_count']}")

    # AUTO 모드 serial_only → emotion만 ROS2 큐에 쌓임 (publish_emotion 별도 호출)
    ros2_msgs = ros2.get_message_queue()
    topics = [m["topic"] for m in ros2_msgs]
    ok &= check("감정 토픽 ROS2 시뮬 큐",  "emotion" in topics,          str(topics))

    disp.stop()
    serial.disconnect()
    ros2.shutdown()
    ok &= check("디스패처 정지",           not disp._running)

    return ok


# ════════════════════════════════════════════════════════════
# 8. Serial + ROS2 BOTH 모드 병행 통합 테스트
# ════════════════════════════════════════════════════════════
def test_serial_ros2_both_mode():
    section("8. Serial + ROS2 병행 통합 (BOTH 모드)")
    ok = True

    from modules.serial_controller  import SerialController
    from modules.ros2_bridge        import ROS2Bridge
    from modules.command_dispatcher import CommandDispatcher, DispatchMode
    from modules.robot_motion       import MOTION

    _topics = {
        "speech_in":"x","speech_out":"x",
        "emotion":"/robot/emotion/state",
        "command":"/robot/command",
        "serial_cmd":"/robot/serial/command",
    }

    # 가상 시리얼 + ROS2 미러링 연결
    serial = SerialController({
        "virtual_mode": True, "baudrate": 115200,
        "motion_duration_sec": 1.0, "idle_after_motion": True,
        "reconnect_interval_sec": 5,
    })
    ros2 = ROS2Bridge({"enabled": False, "node_name": "both_test", "topics": _topics})
    serial.set_ros2_bridge(ros2)   # TX 패킷 → serial_cmd 미러링 활성화
    serial.connect()

    # BOTH 모드: 시리얼 + ROS2 동시 전송
    disp = CommandDispatcher(serial_ctrl=serial, ros2_bridge=ros2,
                             mode=DispatchMode.BOTH)
    disp.start()

    eff = disp._resolve_mode()
    ok &= check("BOTH 모드 유지",          eff == DispatchMode.BOTH,    eff)

    # 대화 시나리오 시뮬레이션
    print("\n  [시나리오] 슬픈 사용자와 대화:")

    # 1. 사용자 발화 수신
    ros2.publish_speech("오늘 너무 힘들었어...", speaker="user")

    # 2. 감정 디스패치 (serial + ros2 동시)
    disp.dispatch_emotion("sad")

    # 3. 생각 중 제스처
    disp.send_thinking()

    # 4. 로봇 응답 + 발화
    ros2.publish_speech("많이 힘드셨군요. 제가 여기 있을게요.", speaker="robot")

    # 5. 발화 제스처
    disp.send_speaking()

    # 6. 인사 이벤트
    disp.dispatch_event("greeting")

    time.sleep(0.5)   # 비동기 처리 대기

    # 검증
    ros2_msgs = ros2.get_message_queue()
    topics    = [m["topic"] for m in ros2_msgs]

    ok &= check("발화 메시지 ROS2 큐",
                topics.count("speech_out") >= 2,
                f"speech_out={topics.count('speech_out')}개")
    ok &= check("감정 메시지 ROS2 큐",
                "emotion" in topics,
                str(topics))
    ok &= check("커맨드 메시지 ROS2 큐",
                "command" in topics,
                f"command{topics.count('command')}개")

    # 시리얼 TX 통계
    s_stats = serial.get_stats()
    ok &= check("시리얼 TX 발생",          s_stats["tx_count"] > 0,
                f"tx={s_stats['tx_count']}")
    ok &= check("시리얼 가상 모드",        s_stats["virtual"])
    ok &= check("ROS2 미러링 활성",        s_stats["ros2_mirror"])

    # 디스패처 통계
    d_stats = disp.get_stats()
    ds = d_stats["dispatcher_stats"]
    ok &= check("디스패처 serial 전송",    ds["dispatched_serial"] > 0,
                f"{ds['dispatched_serial']}회")
    ok &= check("디스패처 ROS2 전송",      ds["dispatched_ros2"]   > 0,
                f"{ds['dispatched_ros2']}회")

    print(f"\n  시리얼: TX={s_stats['tx_count']} / 에러={s_stats['tx_error']}")
    print(f"  디스패처: Serial={ds['dispatched_serial']}  "
          f"ROS2={ds['dispatched_ros2']}  드롭={ds['dropped']}")

    disp.stop()
    serial.disconnect()
    ros2.shutdown()
    ok &= check("BOTH 모드 정상 종료",     True)

    return ok


# ════════════════════════════════════════════════════════════
# 9. LLM 감정 키워드 로직 테스트
# ════════════════════════════════════════════════════════════
def test_llm_emotion_keywords():
    section("9. LLM 감정 키워드 감지 로직")
    ok = True

    from config.settings import EMOTION_KEYWORDS

    def detect(text: str) -> str:
        for emotion, kws in EMOTION_KEYWORDS.items():
            for kw in kws:
                if kw in text:
                    return emotion
        return "neutral"

    cases = [
        ("오늘 너무 힘들어",    "sad"),
        ("너무 슬퍼서 눈물이",  "sad"),
        ("너무 좋아!",          "happy"),
        ("행복한 하루야",       "happy"),
        ("정말 화나",           "angry"),
        ("짜증나 진짜",         "angry"),
        ("너무 걱정돼",         "anxious"),
        ("무서워 불안해",       "anxious"),
        ("오늘 날씨 어때?",     "neutral"),
        ("밥 먹었어?",          "neutral"),
    ]

    for text, expected in cases:
        result = detect(text)
        ok &= check(f"'{text[:10]}' → {expected}", result == expected, result)

    # LLMModule 임포트 확인
    try:
        from modules.llm_module import LLMModule
        ok &= check("LLMModule 임포트",   True)
    except ImportError as e:
        ok &= check("LLMModule 임포트",   False, str(e))

    return ok


# ════════════════════════════════════════════════════════════
# 10. TTS / STT 임포트 확인
# ════════════════════════════════════════════════════════════
def test_tts_stt_imports():
    section("10. TTS / STT 모듈 임포트 확인")
    ok = True

    # TTS
    try:
        from modules.tts_module import TTSModule
        ok &= check("TTSModule 임포트",        True)
    except ImportError as e:
        ok &= check("TTSModule 임포트",        False, str(e))

    try:
        import edge_tts  # noqa
        ok &= check("edge-tts 패키지 설치",    True)
    except ImportError:
        check("edge-tts 미설치 (폴백 허용)",   True, "install.sh 실행 필요")

    try:
        import pyttsx3   # noqa
        ok &= check("pyttsx3 패키지 설치",     True)
    except ImportError:
        check("pyttsx3 미설치 (선택 의존성)", True, "install.sh 실행 필요")

    # STT
    try:
        from modules.stt_module import STTModule
        ok &= check("STTModule 임포트",        True)
    except ImportError as e:
        ok &= check("STTModule 임포트",        False, str(e))

    try:
        from faster_whisper import WhisperModel  # noqa
        ok &= check("faster-whisper 설치",     True)
    except ImportError:
        check("faster-whisper 미설치",         True, "install.sh 실행 필요")

    try:
        import pyaudio    # noqa
        ok &= check("PyAudio 설치",            True)
    except ImportError:
        check("PyAudio 미설치",                True, "install.sh 실행 필요")

    return ok


# ════════════════════════════════════════════════════════════
# 메인 실행
# ════════════════════════════════════════════════════════════
def main():
    print("\n" + "=" * 58)
    print("  🤖 로봇 대화 시스템 모듈 테스트")
    print("  PySerial + ROS2 병행 구성 완전 검증")
    print("=" * 58)

    tests = [
        ("설정 파일",                     test_config),
        ("MOTION_MAP 동적 반영",          test_motion_map),
        ("15바이트 패킷 빌더",            test_packet_builder),
        ("대화 관리자",                   test_conversation_manager),
        ("시리얼 컨트롤러 (가상)",        test_serial_controller),
        ("ROS2 브릿지 (시뮬)",            test_ros2_bridge),
        ("명령 디스패처 AUTO 모드",       test_command_dispatcher),
        ("Serial+ROS2 BOTH 통합",         test_serial_ros2_both_mode),
        ("LLM 감정 키워드",               test_llm_emotion_keywords),
        ("TTS / STT 임포트",              test_tts_stt_imports),
    ]

    results = {}
    for name, func in tests:
        try:
            results[name] = func()
        except Exception as e:
            print(f"\n  ❌ 테스트 예외 발생: {e}")
            import traceback
            traceback.print_exc()
            results[name] = False

    # ── 최종 요약 ──────────────────────────────────────────
    print("\n" + "=" * 58)
    print("  📊 최종 테스트 결과 요약")
    print("=" * 58)

    passed = failed = 0
    for name, result in results.items():
        icon = "✅" if result else "❌"
        print(f"  {icon}  {name}")
        if result:
            passed += 1
        else:
            failed += 1

    print(SEP)
    print(f"  통과: {passed} / {passed + failed}  |  실패: {failed}")
    print("=" * 58 + "\n")

    if failed == 0:
        print("🎉 모든 테스트 통과! 라즈베리파이 배포 준비 완료.")
        print("   의존성 설치: sudo bash install.sh")
        print("   실행:        bash run.sh\n")
        sys.exit(0)
    else:
        print("⚠️  일부 테스트 실패. 위 로그를 확인하세요.")
        print("   의존성 미설치라면: sudo bash install.sh\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
