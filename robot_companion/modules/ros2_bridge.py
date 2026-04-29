# ============================================================
# modules/ros2_bridge.py
# ROS2 연동 브릿지 모듈 (시리얼 명령 미러링 포함)
# - 음성 입출력 토픽 퍼블리시/서브스크라이브
# - 감정 상태 퍼블리시
# - 로봇 명령 퍼블리시 (시리얼과 동시 사용 가능)
# - 비활성 모드에서도 메시지 큐 유지 (시뮬레이션)
# ============================================================

import logging
import json
from datetime import datetime

logger = logging.getLogger(__name__)


class ROS2Bridge:
    """
    ROS2 토픽 연동 브릿지

    ## 퍼블리시 토픽
      /robot/speech/output  - 로봇/사용자 발화 내용
      /robot/emotion/state  - 감지된 감정 상태
      /robot/command        - 로봇 동작 명령 (시리얼과 동시 가능)
      /robot/serial/command - 시리얼 전송 명령 미러링

    ## 서브스크라이브 토픽
      /robot/speech/input   - 외부 텍스트 → 대화 입력

    ## 활성화 방법 (config/settings.py)
      ROS2 = { "enabled": True, ... }
      실행 전: source /opt/ros/humble/setup.bash
    """

    def __init__(self, config: dict):
        self.config         = config
        self.enabled        = config.get("enabled", False)
        self.node           = None
        self._message_queue = []    # 비활성 시 메시지 임시 저장
        self._input_queue   = []    # 수신된 speech_in 메시지

        if self.enabled:
            self._init_ros2()
        else:
            logger.info("🔌 ROS2 브릿지: 비활성 모드 (시뮬레이션)")

    # ── ROS2 초기화 ────────────────────────────────────────
    def _init_ros2(self):
        try:
            import rclpy
            from rclpy.node import Node
            from std_msgs.msg import String

            rclpy.init()
            node_name = self.config.get("node_name", "robot_companion_node")
            topics    = self.config.get("topics", {})

            bridge_self = self   # 클로저용 참조

            class CompanionNode(Node):
                def __init__(self_node):
                    super().__init__(node_name)

                    # ── 퍼블리셔 ─────────────────────────
                    self_node.speech_out_pub = self_node.create_publisher(
                        String,
                        topics.get("speech_out", "/robot/speech/output"), 10
                    )
                    self_node.emotion_pub = self_node.create_publisher(
                        String,
                        topics.get("emotion", "/robot/emotion/state"), 10
                    )
                    self_node.command_pub = self_node.create_publisher(
                        String,
                        topics.get("command", "/robot/command"), 10
                    )
                    self_node.serial_cmd_pub = self_node.create_publisher(
                        String,
                        topics.get("serial_cmd", "/robot/serial/command"), 10
                    )

                    # ── 서브스크라이버 ────────────────────
                    self_node.create_subscription(
                        String,
                        topics.get("speech_in", "/robot/speech/input"),
                        self_node.on_speech_in,
                        10
                    )
                    self_node.get_logger().info(
                        f"ROS2 노드 '{node_name}' 시작"
                    )

                def on_speech_in(self_node, msg):
                    """외부 speech_in 토픽 수신"""
                    logger.info(f"[ROS2 수신] speech_in: {msg.data[:60]}")
                    bridge_self._input_queue.append(msg.data)

            self.node = CompanionNode()
            logger.info(f"✅ ROS2 노드 시작: '{node_name}'")

        except ImportError:
            logger.error("rclpy 미설치 → ROS2 비활성화")
            logger.error("  설치: sudo apt install python3-rclpy ros-humble-std-msgs")
            self.enabled = False
        except Exception as e:
            logger.error(f"ROS2 초기화 실패: {e}")
            self.enabled = False

    # ════════════════════════════════════════════════════════
    # 퍼블리시 메서드
    # ════════════════════════════════════════════════════════

    def publish_speech(self, text: str, speaker: str = "robot"):
        """
        발화 내용 퍼블리시
        토픽: /robot/speech/output
        """
        payload = json.dumps({
            "speaker"  : speaker,
            "text"     : text,
            "timestamp": datetime.now().isoformat(),
        }, ensure_ascii=False)
        self._publish("speech_out", payload,
                      lambda: self.node.speech_out_pub)

    def publish_emotion(self, emotion: str):
        """
        감정 상태 퍼블리시
        토픽: /robot/emotion/state
        → 감정에 따라 LED·표정 모터 등을 다른 ROS2 노드에서 제어 가능
        """
        payload = json.dumps({
            "emotion"  : emotion,
            "timestamp": datetime.now().isoformat(),
        }, ensure_ascii=False)
        self._publish("emotion", payload,
                      lambda: self.node.emotion_pub)

    def publish_command(self, command: str, params: dict = None):
        """
        로봇 동작 명령 퍼블리시
        토픽: /robot/command
        → PySerial 시리얼과 동시에 또는 단독으로 사용 가능
        """
        payload = json.dumps({
            "command"  : command,
            "params"   : params or {},
            "timestamp": datetime.now().isoformat(),
        }, ensure_ascii=False)
        self._publish("command", payload,
                      lambda: self.node.command_pub)

    def publish_serial_mirror(self, command: str, params: dict = None,
                              raw_packet: str = ""):
        """
        시리얼로 전송된 명령을 ROS2 토픽에도 미러링
        토픽: /robot/serial/command
        → ROS2 시스템이 시리얼 하드웨어 상태를 모니터링할 때 활용
        """
        payload = json.dumps({
            "command"   : command,
            "params"    : params or {},
            "raw_packet": raw_packet,
            "timestamp" : datetime.now().isoformat(),
        }, ensure_ascii=False)
        self._publish("serial_cmd", payload,
                      lambda: self.node.serial_cmd_pub)

    # ── 공통 퍼블리시 헬퍼 ────────────────────────────────
    def _publish(self, topic_key: str, payload: str, pub_getter):
        if self.enabled and self.node:
            try:
                from std_msgs.msg import String
                msg      = String()
                msg.data = payload
                pub_getter().publish(msg)
                logger.debug(f"[ROS2 TX] {topic_key}: {payload[:60]}...")
            except Exception as e:
                logger.error(f"ROS2 퍼블리시 오류 ({topic_key}): {e}")
        else:
            # 비활성 → 큐에 저장 (시뮬레이션 로그)
            self._message_queue.append({
                "topic": topic_key,
                "data" : payload,
            })
            logger.debug(f"[ROS2 SIM] {topic_key}: {payload[:60]}...")

    # ════════════════════════════════════════════════════════
    # 수신 메서드
    # ════════════════════════════════════════════════════════

    def spin_once(self):
        """ROS2 메시지 한 번 처리 (메인 루프에서 주기적 호출)"""
        if self.enabled and self.node:
            try:
                import rclpy
                rclpy.spin_once(self.node, timeout_sec=0.01)
            except Exception:
                pass

    def get_pending_inputs(self) -> list[str]:
        """
        외부 speech_in 토픽으로 수신된 텍스트 목록 반환
        (반환 후 내부 큐 초기화)
        """
        inputs = self._input_queue.copy()
        self._input_queue.clear()
        return inputs

    def get_message_queue(self) -> list[dict]:
        """
        시뮬레이션 모드에서 쌓인 퍼블리시 메시지 반환
        (반환 후 내부 큐 초기화)
        """
        msgs = self._message_queue.copy()
        self._message_queue.clear()
        return msgs

    # ── 종료 ───────────────────────────────────────────────
    def shutdown(self):
        if self.enabled and self.node:
            try:
                import rclpy
                self.node.destroy_node()
                rclpy.shutdown()
                logger.info("ROS2 노드 종료")
            except Exception:
                pass
