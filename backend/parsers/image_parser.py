"""Image loading via Pillow (handles EXIF orientation and multi-page TIFF); returns BGR arrays one frame at a time."""
from typing import Iterator
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from parsers.errors import DocumentError

Image.MAX_IMAGE_PIXELS = 120_000_000  # decompression-bomb guard

def count_frames(path) -> int:
    try:
        with Image.open(path) as im:
            return max(1, getattr(im, "n_frames", 1))
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as e:
        raise DocumentError(f"Cannot read image: {type(e).__name__}") from e

def iter_frames(path) -> Iterator[np.ndarray]:
    try:
        with Image.open(path) as im:
            for i in range(max(1, getattr(im, "n_frames", 1))):
                im.seek(i)
                frame = ImageOps.exif_transpose(im.copy()).convert("RGB")   # honour camera orientation
                yield np.asarray(frame)[:, :, ::-1].copy()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as e:
        raise DocumentError(f"Cannot read image: {type(e).__name__}") from e
