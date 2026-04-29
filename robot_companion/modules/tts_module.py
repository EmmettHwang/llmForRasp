# ============================================================
# modules/tts_module.py
# 텍스트 → 음성 변환 (edge-tts 기본 / pyttsx3 오프라인 폴백)
# ============================================================

import os
import logging
import asyncio
import subprocess
import tempfile

logger = logging.getLogger(__name__)


class TTSModule:
    """
    텍스트 → 음성 변환 모듈
    - 기본: edge-tts (Microsoft, 자연스러운 한국어, 인터넷 필요)
    - 폴백: pyttsx3 (완전 오프라인, 품질 낮음)
    - 자동 전환: 인터넷 없으면 pyttsx3로 자동 폴백
    """

    def __init__(self, config: dict):
        self.config  = config
        self.engine  = config.get("engine", "edge-tts")
        self.voice   = config.get("voice", "ko-KR-SunHiNeural")
        self.rate    = config.get("rate", "+0%")
        self.volume  = config.get("volume", "+0%")
        self.pitch   = config.get("pitch", "+0Hz")
        self.tmp_file= config.get("tmp_file", "/tmp/robot_tts.mp3")
        self._pyttsx3_engine = None
        self._check_engines()

    # ── 엔진 가용성 확인 ───────────────────────────────────
    def _check_engines(self):
        """사용 가능한 TTS 엔진 확인"""
        # edge-tts 확인
        try:
            import edge_tts
            logger.info("✅ edge-tts 사용 가능")
        except ImportError:
            logger.warning("⚠️  edge-tts 미설치 → pyttsx3로 폴백")
            self.engine = "pyttsx3"

        # pyttsx3 폴백 준비
        if self.engine == "pyttsx3":
            self._init_pyttsx3()

    def _init_pyttsx3(self):
        """pyttsx3 오프라인 엔진 초기화"""
        try:
            import pyttsx3
            self._pyttsx3_engine = pyttsx3.init()
            # 한국어 음성 찾기
            voices = self._pyttsx3_engine.getProperty("voices")
            for v in voices:
                if "korean" in v.name.lower() or "ko" in v.id.lower():
                    self._pyttsx3_engine.setProperty("voice", v.id)
                    logger.info(f"pyttsx3 한국어 음성: {v.name}")
                    break
            self._pyttsx3_engine.setProperty("rate", 160)   # 말하기 속도
            self._pyttsx3_engine.setProperty("volume", 0.9)
            logger.info("✅ pyttsx3 초기화 완료")
        except ImportError:
            logger.error("pyttsx3 미설치: pip install pyttsx3")
            raise

    # ── edge-tts 음성 합성 ─────────────────────────────────
    async def _synthesize_edge_tts(self, text: str, output_path: str) -> bool:
        """edge-tts로 음성 파일 생성"""
        try:
            import edge_tts
            communicate = edge_tts.Communicate(
                text   = text,
                voice  = self.voice,
                rate   = self.rate,
                volume = self.volume,
                pitch  = self.pitch,
            )
            await communicate.save(output_path)
            return True
        except Exception as e:
            logger.error(f"edge-tts 합성 오류: {e}")
            return False

    # ── 오디오 재생 ────────────────────────────────────────
    def _play_audio(self, audio_path: str):
        """
        오디오 파일 재생
        - mpg123 (MP3), aplay (WAV) 우선 사용
        - 없으면 pygame 사용
        """
        if not os.path.exists(audio_path):
            logger.error(f"오디오 파일 없음: {audio_path}")
            return

        # mpg123 (가장 가볍고 빠름, RPi 권장)
        for player_cmd in [
            ["mpg123", "-q", audio_path],
            ["mpg321", "-q", audio_path],
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", audio_path],
        ]:
            try:
                result = subprocess.run(
                    player_cmd,
                    capture_output=True,
                    timeout=30,
                )
                if result.returncode == 0:
                    return
            except (FileNotFoundError, subprocess.TimeoutExpired):
                continue

        # pygame 폴백
        try:
            import pygame
            pygame.mixer.init()
            pygame.mixer.music.load(audio_path)
            pygame.mixer.music.play()
            while pygame.mixer.music.get_busy():
                pygame.time.Clock().tick(10)
            pygame.mixer.quit()
        except Exception as e:
            logger.error(f"오디오 재생 실패: {e}")

    # ── 메인 speak 메서드 ─────────────────────────────────
    def speak(self, text: str):
        """
        텍스트를 음성으로 변환 후 재생 (메인 인터페이스)
        """
        if not text or not text.strip():
            return

        # 너무 긴 텍스트 분할 (edge-tts 한계 고려)
        text = text.strip()
        logger.info(f"🔊 TTS: '{text}'")

        if self.engine == "edge-tts":
            self._speak_edge_tts(text)
        else:
            self._speak_pyttsx3(text)

    def _speak_edge_tts(self, text: str):
        """edge-tts 방식 재생"""
        try:
            # 비동기 합성 실행
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            success = loop.run_until_complete(
                self._synthesize_edge_tts(text, self.tmp_file)
            )
            loop.close()

            if success:
                self._play_audio(self.tmp_file)
            else:
                # edge-tts 실패 → pyttsx3 폴백
                logger.warning("edge-tts 실패 → pyttsx3 폴백")
                self._init_pyttsx3()
                self._speak_pyttsx3(text)
        except Exception as e:
            logger.error(f"edge-tts speak 오류: {e}")
            # 폴백 시도
            try:
                self._init_pyttsx3()
                self._speak_pyttsx3(text)
            except Exception:
                pass

    def _speak_pyttsx3(self, text: str):
        """pyttsx3 방식 재생 (오프라인)"""
        try:
            if self._pyttsx3_engine is None:
                self._init_pyttsx3()
            self._pyttsx3_engine.say(text)
            self._pyttsx3_engine.runAndWait()
        except Exception as e:
            logger.error(f"pyttsx3 speak 오류: {e}")

    # ── 음성 파일만 생성 (재생 안 함) ─────────────────────
    def synthesize_to_file(self, text: str, output_path: str) -> bool:
        """음성 파일로만 저장 (재생 없음)"""
        if self.engine == "edge-tts":
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(
                self._synthesize_edge_tts(text, output_path)
            )
            loop.close()
            return result
        else:
            try:
                if self._pyttsx3_engine is None:
                    self._init_pyttsx3()
                self._pyttsx3_engine.save_to_file(text, output_path)
                self._pyttsx3_engine.runAndWait()
                return True
            except Exception as e:
                logger.error(f"파일 저장 오류: {e}")
                return False

    # ── 사용 가능한 한국어 음성 목록 ──────────────────────
    @staticmethod
    async def _list_voices_async():
        import edge_tts
        voices = await edge_tts.list_voices()
        return [v for v in voices if v["Locale"].startswith("ko-")]

    def list_korean_voices(self):
        """사용 가능한 한국어 음성 목록 출력"""
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            voices = loop.run_until_complete(self._list_voices_async())
            loop.close()
            print("\n=== 사용 가능한 한국어 음성 ===")
            for v in voices:
                print(f"  {v['ShortName']:30s}  {v['Gender']:6s}  {v['FriendlyName']}")
            return voices
        except Exception as e:
            logger.error(f"음성 목록 오류: {e}")
            return []
