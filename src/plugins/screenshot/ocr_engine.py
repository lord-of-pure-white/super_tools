"""OCR engine based on PaddleOCR (CPU)"""
import os
import threading
from typing import Callable

# ── 必须在任何 paddle 导入前禁用 oneDNN ──
os.environ.setdefault("FLAGS_use_mkldnn", "0")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

from PySide6.QtCore import QObject, Signal
from loguru import logger


class OCREngine(QObject):
    result_ready = Signal(list)
    error_occurred = Signal(str)

    def __init__(self):
        super().__init__()
        self._ocr = None
        self._initialized = False
        self._init_lock = threading.Lock()
        self._callback = None

    def _ensure_init(self):
        if self._initialized:
            return True
        with self._init_lock:
            if self._initialized:
                return True
            try:
                from paddleocr import PaddleOCR
                init_tried = []
                for kwargs in [
                    {"lang": "ch", "use_angle_cls": True, "enable_mkldnn": False},
                    {"lang": "ch", "enable_mkldnn": False},
                    {"lang": "ch", "use_angle_cls": True},
                    {"lang": "ch"},
                ]:
                    try:
                        self._ocr = PaddleOCR(**kwargs)
                        logger.info(f"PaddleOCR initialized with: {kwargs}")
                        self._initialized = True
                        return True
                    except TypeError as e:
                        init_tried.append(str(kwargs))
                        continue
                logger.error(f"PaddleOCR init failed, tried: {init_tried}")
                self.error_occurred.emit("OCR init failed: incompatible API")
                return False
            except Exception as e:
                logger.error(f"PaddleOCR init failed: {e}")
                self.error_occurred.emit(f"OCR init failed: {e}")
                return False

    def preload(self):
        threading.Thread(target=self._ensure_init, daemon=True).start()

    def recognize(self, image_path, callback=None):
        self._callback = callback
        threading.Thread(
            target=self._do_recognize,
            args=(image_path,),
            daemon=True,
        ).start()

    def _parse_v3_result(self, result) -> list:
        parsed = []
        if isinstance(result, dict):
            texts = result.get("rec_texts", [])
            scores = result.get("rec_scores", [])
            polys = result.get("dt_polys", [])
        else:
            texts = getattr(result, "rec_texts", [])
            scores = getattr(result, "rec_scores", [])
            polys = getattr(result, "dt_polys", [])
        for i, text in enumerate(texts):
            score = scores[i] if i < len(scores) else 0
            box = polys[i].tolist() if i < len(polys) and hasattr(polys[i], "tolist") else []
            parsed.append({
                "text": text,
                "confidence": round(float(score), 3),
                "box": box,
            })
        return parsed

    def _parse_v2_results(self, results) -> list:
        parsed = []
        if results and results[0]:
            for line in results[0]:
                box = line[0]
                if isinstance(line[1], (list, tuple)) and len(line[1]) > 1:
                    text, confidence = line[1][0], line[1][1]
                else:
                    text, confidence = line[1], 0
                parsed.append({
                    "text": text,
                    "confidence": round(float(confidence), 3),
                    "box": box,
                })
        return parsed

    def _do_recognize(self, image_path):
        if not self._ensure_init():
            return
        try:
            try:
                raw = self._ocr.predict(image_path)
                parsed = []
                for r in raw:
                    if isinstance(r, dict):
                        parsed.extend(self._parse_v3_result(r))
                    elif hasattr(r, "rec_texts"):
                        parsed.extend(self._parse_v3_result(r))
                    elif isinstance(r, list):
                        parsed.extend(self._parse_v2_results([r]))
            except (AttributeError, TypeError):
                try:
                    raw = self._ocr.ocr(image_path)
                except TypeError:
                    raw = self._ocr.ocr(image_path, cls=True)
                parsed = self._parse_v2_results(raw)
            self.result_ready.emit(parsed)
            if self._callback:
                self._callback(parsed)
        except Exception as e:
            logger.error(f"OCR error: {e}")
            self.error_occurred.emit(str(e))
