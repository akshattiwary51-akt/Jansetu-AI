"""Text extraction. OCR reads characters; it says nothing about whether a document is genuine."""
import io
import math
import subprocess
import tempfile
import time
from dataclasses import dataclass

import pypdfium2
from PIL import Image
from pypdf import PdfReader

MAX_PAGES = 5
MAX_PIXELS = 25_000_000
MAX_TEXT = 20_000
MAX_SIDE = 8_000  # pixels
MAX_ASPECT = 20
MAX_SECONDS = 45  # all pages of one file


def render_scale(width: float, height: float) -> float:
    """Scale for a PDF page so that neither a side nor the area of the bitmap is excessive."""
    short, long = sorted((width, height))
    if not short >= 36 or not long / short <= MAX_ASPECT or not math.isfinite(long):
        raise OcrError("A page has an unusual size and cannot be processed.")
    return min(2.5, MAX_SIDE / long, ((MAX_PIXELS - 2 * MAX_SIDE) / (width * height)) ** 0.5)


class OcrError(Exception):
    pass


@dataclass
class OcrResult:
    text: str
    engine: str
    truncated: bool = False


class TesseractOCR:
    def __init__(self, languages: str = "eng+hin", timeout: int = 20):
        self.languages, self.timeout = languages, timeout

    def read(self, data: bytes, mime: str) -> OcrResult:
        try:
            if mime == "application/pdf":
                return self._pdf(data)
            image = Image.open(io.BytesIO(data))
            if image.width * image.height > MAX_PIXELS:  # checked before decoding pixels
                raise OcrError("The image is too large to process.")
            return OcrResult(self._image(image)[:MAX_TEXT], "tesseract")
        except OcrError:
            raise
        except Exception as exc:  # parsers raise many types on malformed input
            raise OcrError("This file could not be read.") from exc

    def _image(self, image: Image.Image, timeout: float | None = None) -> str:
        with tempfile.NamedTemporaryFile(suffix=".png") as handle:
            image.convert("RGB").save(handle, "PNG")
            handle.flush()
            done = subprocess.run(
                ["tesseract", handle.name, "stdout", "-l", self.languages],
                capture_output=True, timeout=timeout or self.timeout, check=True)
        return done.stdout.decode("utf-8", "replace")

    def _pdf(self, data: bytes) -> OcrResult:
        reader = PdfReader(io.BytesIO(data))
        total = len(reader.pages)
        pages, used_ocr, rendered = [], False, None
        deadline, cut = time.monotonic() + MAX_SECONDS, False
        for index in range(min(total, MAX_PAGES)):
            left = deadline - time.monotonic()
            if left <= 1:
                cut = True
                break
            text = reader.pages[index].extract_text() or ""
            if len(text.strip()) < 20:  # scanned page: render and OCR it
                rendered = rendered or pypdfium2.PdfDocument(data)
                page = rendered[index]
                width, height = page.get_size()
                scale = render_scale(width, height)
                text = self._image(page.render(scale=scale).to_pil(), min(self.timeout, left))
                used_ocr = True
            pages.append(text)
        return OcrResult("\n".join(pages)[:MAX_TEXT],
                         "tesseract" if used_ocr else "pdf-text-layer", cut or total > MAX_PAGES)
