# ============================================================
# modules/conversation_manager.py
# 대화 흐름 관리 + 감정 반응 + 자연스러운 대화 패턴
# ============================================================

import random
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class ConversationManager:
    """
    대화 흐름 전체 관리
    - 인사/작별 자동 감지
    - 감정 기반 공감 반응 삽입
    - 시간대별 인사 생성
    - 특수 명령 처리 (종료, 도움말 등)
    - Wake word 감지
    """

    # ── 시간대별 인사 ──────────────────────────────────────
    GREETINGS = {
        "morning"  : ["좋은 아침이에요! 오늘도 좋은 하루 시작하세요 😊",
                      "아침이에요~ 잘 주무셨어요?",
                      "굿모닝! 오늘 아침은 어떠세요?"],
        "afternoon": ["안녕하세요! 오후도 잘 보내고 계세요?",
                      "오후네요~ 점심은 드셨어요?",
                      "안녕하세요! 오늘 오후는 어떠세요?"],
        "evening"  : ["저녁이에요! 오늘 하루 어떠셨어요?",
                      "안녕하세요~ 저녁은 드셨어요?",
                      "저녁이네요. 오늘도 수고하셨어요!"],
        "night"    : ["밤이 늦었네요. 오늘 하루도 고생하셨어요.",
                      "야밤에 안녕하세요~ 잠이 안 오세요?",
                      "늦은 시간인데 괜찮으세요?"],
    }

    # ── 감정별 공감 반응 (LLM 응답 앞에 삽입 가능) ─────────
    EMPATHY_PREFIX = {
        "sad"    : ["그랬군요, 정말 힘드셨겠다. ",
                    "마음이 많이 무거우시겠어요. ",
                    "그런 일이 있었군요, 많이 속상하셨겠어요. "],
        "happy"  : ["정말 좋겠다! ",
                    "오, 신나는 일이 있었군요! ",
                    "저도 기분이 좋아지네요~ "],
        "angry"  : ["많이 화가 나셨겠네요. ",
                    "그건 정말 답답하셨겠어요. ",
                    "충분히 그럴 수 있어요. "],
        "anxious": ["많이 걱정되시는군요. ",
                    "그 마음 충분히 이해해요. ",
                    "너무 불안해하지 않아도 괜찮아요. "],
        "neutral": [],
    }

    # ── 종료 키워드 ────────────────────────────────────────
    EXIT_KEYWORDS  = ["종료", "꺼져", "그만", "안녕히", "잘게", "자러 갈게",
                      "잘자", "잘 자", "종료해", "끝내"]

    # ── 도움말 키워드 ──────────────────────────────────────
    HELP_KEYWORDS  = ["도움말", "뭘 할 수 있어", "뭐 할 수 있어", "기능이 뭐야",
                      "어떻게 써", "사용법", "뭐해줄 수 있어", "뭐 해줄 수 있어",
                      "할 수 있어", "기능"]

    # ── Wake word ─────────────────────────────────────────
    WAKE_WORDS     = ["아리야", "아리", "로봇아", "거기"]

    def __init__(self):
        self.session_start  = datetime.now()
        self.last_talk_time = datetime.now()
        self.turn_count     = 0

    # ── 시간대 가져오기 ────────────────────────────────────
    @staticmethod
    def get_time_of_day() -> str:
        hour = datetime.now().hour
        if  5 <= hour < 12: return "morning"
        if 12 <= hour < 18: return "afternoon"
        if 18 <= hour < 22: return "evening"
        return "night"

    # ── 시간대별 인사 생성 ─────────────────────────────────
    def get_greeting(self) -> str:
        tod = self.get_time_of_day()
        return random.choice(self.GREETINGS[tod])

    # ── 공감 접두사 반환 ───────────────────────────────────
    def get_empathy_prefix(self, emotion: str) -> str:
        candidates = self.EMPATHY_PREFIX.get(emotion, [])
        return random.choice(candidates) if candidates else ""

    # ── 종료 감지 ──────────────────────────────────────────
    def is_exit_request(self, text: str) -> bool:
        return any(kw in text for kw in self.EXIT_KEYWORDS)

    # ── 도움말 감지 ────────────────────────────────────────
    def is_help_request(self, text: str) -> bool:
        return any(kw in text for kw in self.HELP_KEYWORDS)

    # ── Wake word 감지 및 제거 ─────────────────────────────
    def strip_wake_word(self, text: str) -> str:
        """wake word 제거 후 순수 발화 반환"""
        for ww in self.WAKE_WORDS:
            if text.startswith(ww):
                return text[len(ww):].lstrip(",. ").strip()
        return text

    # ── 도움말 텍스트 ──────────────────────────────────────
    @staticmethod
    def get_help_text() -> str:
        return (
            "저는 아리예요! 이런 걸 할 수 있어요. "
            "일상 대화나 고민 상담, 오늘 날씨나 시간 물어보기, "
            "그냥 말동무도 해드릴 수 있어요. "
            "대화를 끝내고 싶으면 '잘게' 또는 '종료'라고 말씀해 주세요!"
        )

    # ── 작별 인사 ──────────────────────────────────────────
    @staticmethod
    def get_farewell() -> str:
        farewells = [
            "네, 잘 쉬세요! 저는 언제든 여기 있을게요 😊",
            "안녕히 주무세요~ 내일도 이야기해요!",
            "잘 자요! 좋은 꿈 꾸세요 🌙",
            "편히 쉬세요. 저는 항상 여기 있어요!",
        ]
        return random.choice(farewells)

    # ── 빈 입력 처리 ──────────────────────────────────────
    @staticmethod
    def get_retry_prompt() -> str:
        prompts = [
            "잘 못 들었어요, 다시 말씀해 주실 수 있으세요?",
            "조금 더 크게 말씀해 주세요~",
            "네? 다시 한번 말씀해 주세요!",
        ]
        return random.choice(prompts)

    # ── 처리 필요 없는 소음/짧은 입력 필터 ───────────────
    @staticmethod
    def is_noise(text: str) -> bool:
        """너무 짧거나 의미 없는 입력 필터링"""
        text = text.strip()
        if len(text) < 2:
            return True
        noise_list = ["음", "어", "아", "으", "응", "네", "예", "응?", "어?"]
        return text in noise_list

    # ── 턴 카운터 증가 ─────────────────────────────────────
    def increment_turn(self):
        self.turn_count    += 1
        self.last_talk_time = datetime.now()

    # ── 세션 시간 반환 ─────────────────────────────────────
    def get_session_duration(self) -> str:
        delta = datetime.now() - self.session_start
        minutes = int(delta.total_seconds() / 60)
        if minutes < 1:
            return "방금 시작"
        return f"{minutes}분 동안 대화"
