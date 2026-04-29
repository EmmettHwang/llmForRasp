# ============================================================
# modules/llm_module.py
# LLM 대화 모듈 (llama-cpp-python + Gemma 4 4B)
# ============================================================

import os
import time
import logging
from datetime import datetime
from typing import Generator

logger = logging.getLogger(__name__)


class LLMModule:
    """
    Gemma 4 4B Q4_K_M 기반 대화 모듈
    - 대화 히스토리 관리 (최근 N턴 유지)
    - 감정 상태 감지
    - 스트리밍 출력 지원
    - 라즈베리파이5 CPU 최적화
    """

    def __init__(self, config: dict, persona: dict, memory_config: dict, emotion_keywords: dict):
        self.config           = config
        self.persona          = persona
        self.memory_config    = memory_config
        self.emotion_keywords = emotion_keywords
        self.llm              = None
        self.history          = []          # 대화 히스토리
        self.current_emotion  = "neutral"   # 현재 감지된 감정
        self._load_model()

    # ── 모델 로드 ──────────────────────────────────────────
    def _load_model(self):
        try:
            from llama_cpp import Llama
            logger.info(f"LLM 모델 로딩 중... (경로: {self.config['model_path']})")

            if not os.path.exists(self.config["model_path"]):
                raise FileNotFoundError(
                    f"모델 파일 없음: {self.config['model_path']}\n"
                    f"아래 명령으로 다운로드하세요:\n"
                    f"  huggingface-cli download google/gemma-4-4b-it-GGUF "
                    f"gemma-4-4b-it-Q4_K_M.gguf --local-dir ./models/"
                )

            self.llm = Llama(
                model_path    = self.config["model_path"],
                n_ctx         = self.config.get("n_ctx", 2048),
                n_threads     = self.config.get("n_threads", 4),
                n_batch       = self.config.get("n_batch", 512),
                n_gpu_layers  = self.config.get("n_gpu_layers", 0),
                verbose       = False,
            )
            logger.info("✅ LLM 모델 로드 완료")

        except ImportError:
            logger.error("llama-cpp-python 미설치: pip install llama-cpp-python")
            raise
        except FileNotFoundError as e:
            logger.error(str(e))
            raise
        except Exception as e:
            logger.error(f"LLM 모델 로드 실패: {e}")
            raise

    # ── Gemma 프롬프트 포맷 빌드 ───────────────────────────
    def _build_prompt(self, user_input: str) -> str:
        """
        Gemma 4 Chat 템플릿 형식으로 프롬프트 구성
        <start_of_turn>role\ncontent<end_of_turn>
        """
        parts = []

        # 시스템 프롬프트 + 현재 날짜/시간 컨텍스트 추가
        now = datetime.now().strftime("%Y년 %m월 %d일 %H시 %M분")
        system = (
            self.persona["system_prompt"]
            + f"\n\n현재 날짜/시간: {now}"
        )
        parts.append(f"<start_of_turn>system\n{system}<end_of_turn>")

        # 최근 대화 히스토리 (최대 max_history_turns 턴)
        max_turns = self.memory_config.get("max_history_turns", 10)
        recent    = self.history[-max_turns:]
        for turn in recent:
            parts.append(f"<start_of_turn>user\n{turn['user']}<end_of_turn>")
            parts.append(f"<start_of_turn>model\n{turn['assistant']}<end_of_turn>")

        # 현재 사용자 입력
        parts.append(f"<start_of_turn>user\n{user_input}<end_of_turn>")
        parts.append("<start_of_turn>model\n")

        return "\n".join(parts)

    # ── 감정 감지 ──────────────────────────────────────────
    def detect_emotion(self, text: str) -> str:
        """텍스트에서 감정 키워드 기반 간단 감지"""
        text_lower = text.lower()
        for emotion, keywords in self.emotion_keywords.items():
            if any(kw in text_lower for kw in keywords):
                self.current_emotion = emotion
                logger.debug(f"감정 감지: {emotion}")
                return emotion
        self.current_emotion = "neutral"
        return "neutral"

    # ── 응답 생성 (일반) ───────────────────────────────────
    def chat(self, user_input: str) -> str:
        """
        사용자 입력 → LLM 응답 텍스트 반환
        """
        if not user_input.strip():
            return ""

        # 감정 감지
        emotion = self.detect_emotion(user_input)

        # 프롬프트 구성
        prompt = self._build_prompt(user_input)

        logger.info(f"💬 사용자: '{user_input}' (감정: {emotion})")
        start_time = time.time()

        try:
            response = self.llm(
                prompt,
                max_tokens    = self.config.get("max_tokens", 256),
                temperature   = self.config.get("temperature", 0.75),
                top_p         = self.config.get("top_p", 0.9),
                repeat_penalty= self.config.get("repeat_penalty", 1.1),
                stop          = self.config.get("stop_tokens", ["<end_of_turn>"]),
                echo          = False,
            )

            answer = response["choices"][0]["text"].strip()
            elapsed = time.time() - start_time
            logger.info(f"🤖 아리: '{answer}' ({elapsed:.1f}초)")

            # 히스토리 저장
            self.history.append({
                "user"     : user_input,
                "assistant": answer,
                "emotion"  : emotion,
                "timestamp": datetime.now().isoformat(),
            })

            return answer

        except Exception as e:
            logger.error(f"LLM 응답 오류: {e}")
            return "잠깐, 제가 잘 이해하지 못했어요. 다시 말씀해 주실 수 있으세요?"

    # ── 응답 생성 (스트리밍) ───────────────────────────────
    def chat_stream(self, user_input: str) -> Generator[str, None, None]:
        """
        스트리밍 방식으로 토큰 하나씩 yield
        - TTS 실시간 연동 시 활용 가능
        """
        if not user_input.strip():
            return

        emotion = self.detect_emotion(user_input)
        prompt  = self._build_prompt(user_input)
        full_response = []

        try:
            stream = self.llm(
                prompt,
                max_tokens    = self.config.get("max_tokens", 256),
                temperature   = self.config.get("temperature", 0.75),
                top_p         = self.config.get("top_p", 0.9),
                repeat_penalty= self.config.get("repeat_penalty", 1.1),
                stop          = self.config.get("stop_tokens", ["<end_of_turn>"]),
                echo          = False,
                stream        = True,
            )

            for chunk in stream:
                token = chunk["choices"][0]["text"]
                if token:
                    full_response.append(token)
                    yield token

        except Exception as e:
            logger.error(f"LLM 스트리밍 오류: {e}")
            yield "잠깐, 문제가 생겼어요."
        finally:
            # 히스토리 저장
            answer = "".join(full_response).strip()
            if answer:
                self.history.append({
                    "user"     : user_input,
                    "assistant": answer,
                    "emotion"  : emotion,
                    "timestamp": datetime.now().isoformat(),
                })

    # ── 대화 히스토리 관리 ─────────────────────────────────
    def clear_history(self):
        """대화 히스토리 초기화"""
        self.history.clear()
        logger.info("대화 히스토리 초기화됨")

    def get_history_summary(self) -> str:
        """최근 대화 내용 요약 텍스트"""
        if not self.history:
            return "아직 대화 없음"
        lines = []
        for i, turn in enumerate(self.history[-5:], 1):
            lines.append(f"[{i}] 사용자: {turn['user']}")
            lines.append(f"    아리: {turn['assistant']}")
        return "\n".join(lines)

    def get_turn_count(self) -> int:
        return len(self.history)
