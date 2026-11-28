"""Text extraction. OCR reads characters; it says nothing about whether a document is genuine."""
import io
import subprocess
import tempfile
from dataclasses import dataclass

import pypdfium2
from PIL import Image
from pypdf import PdfReader

MAX_PAGES = 5
MAX_PIXELS = 25_000_000
MAX_TEXT = 20_000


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

    def _image(self, image: Image.Image) -> str:
        with tempfile.NamedTemporaryFile(suffix=".png") as handle:
            image.convert("RGB").save(handle, "PNG")
            handle.flush()
            done = subprocess.run(
                ["tesseract", handle.name, "stdout", "-l", self.languages],
                capture_output=True, timeout=self.timeout, check=True)
        return done.stdout.decode("utf-8", "replace")

    def _pdf(self, data: bytes) -> OcrResult:
        reader = PdfReader(io.BytesIO(data))
        total = len(reader.pages)
        pages, used_ocr, rendered = [], False, None
        for index in range(min(total, MAX_PAGES)):
            text = reader.pages[index].extract_text() or ""
            if len(text.strip()) < 20:  # scanned page: render and OCR it
                rendered = rendered or pypdfium2.PdfDocument(data)
                page = rendered[index]
                width, height = page.get_size()
                scale = min(2.5, (MAX_PIXELS / max(width * height, 1)) ** 0.5)
                text = self._image(page.render(scale=scale).to_pil())
                used_ocr = True
            pages.append(text)
        return OcrResult("\n".join(pages)[:MAX_TEXT],
                         "tesseract" if used_ocr else "pdf-text-layer", total > MAX_PAGES)
