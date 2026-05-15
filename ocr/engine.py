from __future__ import annotations

import inspect
from typing import Any, List, Optional, Tuple

from PIL import Image


class OcrEngine:
  """Lazy-loaded PaddleOCR wrapper (兼容 2.x / 3.x)。"""

  def __init__(self, lang: str = "ch") -> None:
    self._lang = lang
    self._ocr = None
    self._api: str = "v3"

  def _ensure_loaded(self) -> None:
    if self._ocr is not None:
      return
    try:
      from paddleocr import PaddleOCR
    except ImportError as exc:
      raise ImportError(
        "未安装 PaddleOCR。请执行:\n"
        "  pip install paddleocr paddlepaddle\n"
        "（macOS/Windows 见 README）"
      ) from exc

    params = inspect.signature(PaddleOCR.__init__).parameters
    kwargs: dict[str, Any] = {"lang": self._lang}

    if "use_textline_orientation" in params:
      self._api = "v3"
      kwargs["use_doc_orientation_classify"] = False
      kwargs["use_doc_unwarping"] = False
      kwargs["use_textline_orientation"] = True
      if "text_rec_score_thresh" in params:
        kwargs["text_rec_score_thresh"] = 0.3
    else:
      self._api = "v2"
      if "use_angle_cls" in params:
        kwargs["use_angle_cls"] = True
      if "show_log" in params:
        kwargs["show_log"] = False

    try:
      self._ocr = PaddleOCR(**kwargs)
    except RuntimeError as exc:
      if "paddlepaddle" in str(exc).lower():
        raise RuntimeError(
          "缺少 paddlepaddle。请用【运行本程序的同一个 Python】安装：\n"
          "  python -m pip install paddlepaddle\n"
          "（conda 用户不要用系统自带的 pip，见 README）"
        ) from exc
      raise

  def recognize(self, image: Image.Image) -> str:
    self._ensure_loaded()
    import numpy as np

    img = self._prepare_image(image)
    arr = np.array(img)
    # OpenCV / Paddle 管道使用 BGR
    arr_bgr = arr[:, :, ::-1]

    if self._api == "v3":
      results = self._ocr.predict(arr_bgr)
      lines, diag = self._lines_from_v3(results)
    else:
      result = self._ocr.ocr(arr_bgr, cls=True)
      lines = self._lines_from_v2(result)
      diag = ""

    if not lines and diag:
      raise RuntimeError(diag)
    return "\n".join(lines)

  @staticmethod
  def _prepare_image(image: Image.Image) -> Image.Image:
    """过小区域放大，提高识别率。"""
    rgb = image.convert("RGB")
    w, h = rgb.size
    min_side = min(w, h)
    if min_side < 80:
      scale = max(2, int(80 / max(min_side, 1)))
      rgb = rgb.resize((w * scale, h * scale), Image.Resampling.LANCZOS)
    return rgb

  @staticmethod
  def _lines_from_v3(results: Any) -> Tuple[List[str], str]:
    lines: List[str] = []
    diag_parts: List[str] = []
    if not results:
      return lines, "OCR 无返回结果"

    for res in results:
      texts = OcrEngine._extract_rec_texts(res)
      if texts:
        lines.extend(texts)
        continue

      polys = None
      if isinstance(res, dict):
        polys = res.get("dt_polys") or res.get("rec_polys")
      elif hasattr(res, "get"):
        polys = res.get("dt_polys") or res.get("rec_polys")
      n_polys = len(polys) if polys is not None else 0
      if n_polys:
        diag_parts.append(f"检测到 {n_polys} 个文本框但未读出文字")
      else:
        diag_parts.append("未检测到文字区域（截图可能为空白/全黑）")

    return lines, "; ".join(diag_parts)

  @staticmethod
  def _extract_rec_texts(res: Any) -> List[str]:
    texts = None
    if isinstance(res, dict):
      texts = res.get("rec_texts")
    elif hasattr(res, "get"):
      try:
        texts = res.get("rec_texts")
      except Exception:
        texts = None
    if texts is None and hasattr(res, "rec_texts"):
      texts = res.rec_texts
    if not texts:
      return []
    return [str(t).strip() for t in texts if t and str(t).strip()]

  @staticmethod
  def _lines_from_v2(result: Optional[list]) -> List[str]:
    if not result:
      return []
    lines: List[str] = []
    page = result[0] if result else []
    if page is None:
      return []
    for item in page:
      if not item or len(item) < 2:
        continue
      text_part = item[1]
      if isinstance(text_part, (list, tuple)) and text_part:
        lines.append(str(text_part[0]))
      elif isinstance(text_part, str):
        lines.append(text_part)
    return lines
