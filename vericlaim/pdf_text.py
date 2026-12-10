"""Read native PDF text and recognize scanned pages locally in French."""

import os
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from threading import Lock

import pymupdf
from pypdf import PdfReader


DEFAULT_TESSDATA = Path(__file__).resolve().parents[1] / "models" / "tessdata"
MAX_OCR_PAGES = 20
# PyMuPDF contexts must not be used concurrently by the attachment worker threads.
_render_lock = Lock()


@dataclass(frozen=True)
class DocumentPage:
    text: str
    method: str
    error: str | None = None


def tessdata_dir() -> Path:
    return Path(os.environ.get("TESSDATA_PREFIX") or DEFAULT_TESSDATA)


def recognize_page(content: bytes, index: int, native: str) -> DocumentPage:
    with _render_lock, pymupdf.open(stream=content, filetype="pdf") as doc:
        page = doc[index]
        if any(c.isalnum() for c in native):
            # A short page number or header can sit on top of a full-page scan.
            if not any((page.rect & pymupdf.Rect(img["bbox"])).get_area() >= page.rect.get_area() / 2
                       for img in page.get_image_info()):
                return DocumentPage(native, "pdf_text")
        # Bound the raster size even when the PDF declares an oversized page.
        dpi = min(250, int(3200 * 72 / max(page.rect.width, page.rect.height)))
        if dpi < 1:
            raise ValueError("Dimensions de page incompatibles avec la lecture OCR.")
        pixels = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
        # bytes.count scans the raster in C, including entirely blank A4 pages.
        samples = pixels.samples
        if samples.count(b"\xff") == len(samples):
            return DocumentPage("", "ocr")
        del samples
        directory = tessdata_dir()
        if not (directory / "fra.traineddata").is_file():
            raise ValueError("Le modèle OCR français est indisponible sur le serveur.")
        layer = pixels.pdfocr_tobytes(language="fra", tessdata=str(directory))
        with pymupdf.open(stream=layer, filetype="pdf") as recognized:
            text = recognized[0].get_text("text", sort=True)
        if not any(c.isalnum() for c in text):
            raise ValueError("L’OCR ne reconnaît aucun texte lisible.")
        return DocumentPage(text, "ocr")


def read_pdf_pages(content: bytes, *, max_pages: int | None = None) -> list[DocumentPage]:
    reader = PdfReader(BytesIO(content))
    if reader.is_encrypted:
        raise ValueError("Le PDF est protégé. Utilisez une copie sans mot de passe.")
    if max_pages and len(reader.pages) > max_pages:
        raise ValueError(f"La déclaration PDF est limitée à {max_pages} pages.")
    pages = []
    attempts = 0
    for index, page in enumerate(reader.pages):
        try:
            native = page.extract_text() or ""
        except Exception:
            native = ""
        characters = sum(c.isalnum() for c in native)
        if characters >= 80 or (characters and not page.images):
            pages.append(DocumentPage(native, "pdf_text"))
            continue
        if attempts >= MAX_OCR_PAGES:
            pages.append(DocumentPage(native, "pdf_text", "Limite de pages OCR atteinte."))
            continue
        attempts += 1
        try:
            pages.append(recognize_page(content, index, native))
        except (ValueError, RuntimeError) as exc:
            pages.append(DocumentPage(native, "pdf_text", str(exc)))
    return pages
