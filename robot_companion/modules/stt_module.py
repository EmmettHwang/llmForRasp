# ============================================================
# modules/stt_module.py
# 음성 → 텍스트 변환 (faster-whisper + pyaudio)
# ============================================================

import os
import sys
import wave
import time
import logging
import tempfile
import threading
import numpy as np

logger = logging.getLogger(__name__)


class STTModule:
    """
    음성 입력 → 텍스트 변환 모듈
    - faster-whisper 기반 (RPi5 CPU int8 최적화)
    - VAD(음성 감지) 자동 처리
    - 침묵 감지로 발화 종료 자동 인식
    """

    def __init__(self, config: dict):
        self.config = config
        self.model = None
        self.is_listening = False
        self._load_model()

    # ── 모델 로드 ──────────────────────────────────────────
    def _load_model(self):
        try:
            from faster_whisper import WhisperModel
            logger.info(f"STT 모델 로딩 중... ({self.config['model_size']})")
            self.model = WhisperModel(
                self.config["model_size"],
                device=self.config["device"],
                compute_type=self.config["compute_type"],
            )
            logger.info("✅ STT 모델 로드 완료")
        except ImportError:
            logger.error("faster-whisper 미설치: pip install faster-whisper")
            raise
        except Exception as e:
            logger.error(f"STT 모델 로드 실패: {e}")
            raise

    # ── 마이크 녹음 (침묵 감지 자동 종료) ─────────────────
    def record_audio(self) -> str | None:
        """
        마이크로부터 음성 녹음 후 임시 WAV 파일 경로 반환
        - 침묵이 silence_duration_ms 이상 지속되면 자동 종료
        - 최대 record_seconds 초 녹음
        """
        try:
            import pyaudio
        except ImportError:
            logger.error("pyaudio 미설치: pip install pyaudio")
            return None

        sample_rate    = self.config.get("sample_rate", 16000)
        channels       = self.config.get("channels", 1)
        chunk          = self.config.get("chunk_size", 1024)
        max_seconds    = self.config.get("record_seconds", 8)
        silence_thresh = self.config.get("silence_threshold", 500)
        silence_ms     = self.config.get("silence_duration_ms", 1500)
        min_speech     = self.config.get("min_speech_duration", 0.5)

        silence_chunks = int(silence_ms / (chunk / sample_rate * 1000))
        max_chunks     = int(max_seconds * sample_rate / chunk)

        pa = pyaudio.PyAudio()
        stream = pa.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=sample_rate,
            input=True,
            frames_per_buffer=chunk,
        )

        logger.info("🎤 듣고 있어요...")
        frames = []
        silent_count  = 0
        has_speech    = False
        speech_chunks = 0

        try:
            for _ in range(max_chunks):
                data = stream.read(chunk, exception_on_overflow=False)
                frames.append(data)

                # RMS 계산으로 음량 감지
                audio_np = np.frombuffer(data, dtype=np.int16)
                rms = int(np.sqrt(np.mean(audio_np.astype(np.float32) ** 2)))

                if rms > silence_thresh:
                    has_speech    = True
                    speech_chunks += 1
                    silent_count  = 0
                else:
                    if has_speech:
                        silent_count += 1
                    # 발화 후 침묵 감지 → 종료
                    if has_speech and silent_count >= silence_chunks:
                        logger.info("🔇 침묵 감지 → 녹음 종료")
                        break
        finally:
            stream.stop_stream()
            stream.close()
            pa.terminate()

        # 최소 발화 시간 미달 시 무시
        min_chunks = int(min_speech * sample_rate / chunk)
        if speech_chunks < min_chunks:
            logger.debug("발화 시간 너무 짧음 → 무시")
            return None

        # WAV 임시 파일 저장
        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        with wave.open(tmp.name, "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(pa.get_sample_size(pyaudio.paInt16) if False else 2)
            wf.setframerate(sample_rate)
            wf.writeframes(b"".join(frames))

        logger.debug(f"녹음 저장: {tmp.name}")
        return tmp.name

    # ── Whisper 변환 ───────────────────────────────────────
    def transcribe(self, audio_path: str) -> str:
        """WAV 파일 → 텍스트 변환"""
        if not audio_path or not os.path.exists(audio_path):
            return ""
        try:
            segments, info = self.model.transcribe(
                audio_path,
                language=self.config["language"],
                beam_size=self.config.get("beam_size", 1),
                vad_filter=self.config.get("vad_filter", True),
                vad_parameters=dict(
                    threshold=self.config.get("vad_threshold", 0.5),
                    min_silence_duration_ms=self.config.get("silence_duration_ms", 1500),
                ),
            )
            text = " ".join(seg.text for seg in segments).strip()
            logger.info(f"📝 STT 결과: '{text}'")
            return text
        except Exception as e:
            logger.error(f"STT 변환 오류: {e}")
            return ""
        finally:
            # 임시 파일 삭제
            try:
                os.unlink(audio_path)
            except Exception:
                pass

    # ── 통합: 녹음 + 변환 ─────────────────────────────────
    def listen(self) -> str:
        """마이크 녹음 후 텍스트 반환 (메인 인터페이스)"""
        audio_path = self.record_audio()
        if not audio_path:
            return ""
        return self.transcribe(audio_path)
