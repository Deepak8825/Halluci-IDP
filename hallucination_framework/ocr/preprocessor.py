from __future__ import annotations

import io
import numpy as np
from PIL import Image, ImageFilter, ImageOps


class ImagePreprocessor:
    """Applies image enhancements before OCR to improve recognition accuracy."""

    def preprocess(self, file_path: str) -> Image.Image:
        """Load, enhance, and return a PIL Image ready for OCR.

        Steps:
        1. Convert to grayscale (L mode)
        2. Resize to at least 300 DPI equivalent (upscale if small)
        3. Sharpen
        4. Binarize with Otsu-style thresholding via numpy
        5. Return as RGB for downstream compatibility
        """
        if str(file_path).lower().endswith(".pdf"):
            img = self._pdf_to_image(file_path)
        else:
            img = Image.open(file_path)
        img = self._to_grayscale(img)
        img = self._normalize_dpi(img)
        img = self._sharpen(img)
        img = self._binarize(img)
        return img.convert("RGB")

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _pdf_to_image(file_path: str) -> Image.Image:
        """Render the first page of a PDF to a PIL Image using PyMuPDF."""
        import fitz  # PyMuPDF
        doc = fitz.open(file_path)
        page = doc.load_page(0)
        mat = fitz.Matrix(2.0, 2.0)  # 2× zoom → ~144 DPI
        pix = page.get_pixmap(matrix=mat)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        doc.close()
        return img

    @staticmethod
    def _to_grayscale(img: Image.Image) -> Image.Image:
        return img.convert("L")

    @staticmethod
    def _normalize_dpi(img: Image.Image) -> Image.Image:
        """Upscale the image if it is smaller than 1200×1200 px."""
        min_dim = 1200
        w, h = img.size
        if w < min_dim or h < min_dim:
            scale = max(min_dim / w, min_dim / h)
            new_w = int(w * scale)
            new_h = int(h * scale)
            img = img.resize((new_w, new_h), Image.LANCZOS)
        return img

    @staticmethod
    def _sharpen(img: Image.Image) -> Image.Image:
        return img.filter(ImageFilter.SHARPEN)

    @staticmethod
    def _binarize(img: Image.Image) -> Image.Image:
        """Apply Otsu-style global threshold via numpy."""
        arr = np.array(img, dtype=np.uint8)
        # Compute histogram
        hist, bin_edges = np.histogram(arr.flatten(), bins=256, range=(0, 256))
        total = arr.size

        # Otsu's method
        best_thresh = 128
        best_var = 0.0
        cumulative_sum = 0
        cumulative_mean = 0.0

        for t in range(256):
            cumulative_sum += hist[t]
            if cumulative_sum == 0:
                continue
            background_weight = cumulative_sum / total
            foreground_weight = 1.0 - background_weight
            if foreground_weight == 0:
                break
            cumulative_mean += t * hist[t]
            background_mean = cumulative_mean / cumulative_sum
            total_mean = np.dot(np.arange(256), hist) / total
            # Between-class variance
            between_var = (
                background_weight
                * foreground_weight
                * (background_mean - (total_mean - background_weight * background_mean) / foreground_weight) ** 2
            )
            if between_var > best_var:
                best_var = between_var
                best_thresh = t

        binary = (arr > best_thresh).astype(np.uint8) * 255
        return Image.fromarray(binary, mode="L")
