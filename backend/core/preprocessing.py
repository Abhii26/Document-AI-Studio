"""OpenCV preprocessing for scanned pages and photos. Conservative by design: every step is applied only when a
measurement says it is needed, handwriting strokes are never binarised or thinned, images are never upscaled,
and the original file is never touched (input is an in-memory array). The report records what was measured and done."""
import math
import cv2
import numpy as np

BLANK_INK_RATIO = 0.0008
BLANK_MAX_STD = 12.0

def _gray(img: np.ndarray) -> np.ndarray:
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

def _ink_mask(gray: np.ndarray) -> np.ndarray:
    return cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]

def estimate_noise(gray: np.ndarray) -> float:
    """Immerkaer fast noise-sigma estimate."""
    h, w = gray.shape
    if h < 3 or w < 3:
        return 0.0
    k = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float64)
    s = np.abs(cv2.filter2D(gray.astype(np.float64), -1, k)[1:-1, 1:-1]).sum()
    return float(s * math.sqrt(0.5 * math.pi) / (6.0 * (w - 2) * (h - 2)))

def assess(gray: np.ndarray) -> dict:
    h, w = gray.shape
    return {"width": w, "height": h, "blur_var": round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1),
            "contrast_std": round(float(gray.std()), 1), "noise_sigma": round(estimate_noise(gray), 2),
            "ink_ratio": round(float((_ink_mask(gray) > 0).mean()), 5)}

def is_blank(a: dict) -> bool:
    return a["ink_ratio"] < BLANK_INK_RATIO and a["contrast_std"] < BLANK_MAX_STD

def _rotate(img: np.ndarray, angle: float, border: int = 255) -> np.ndarray:
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=border)

def estimate_skew(gray: np.ndarray, max_deg: float = 10.0) -> float:
    """Rotation (degrees, cv2 convention) that best aligns text lines horizontally, via projection-profile variance."""
    scale = 800.0 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    ink = _ink_mask(small)
    if (ink > 0).sum() < 200:
        return 0.0
    def score(a: float) -> float:
        return float(np.var(_rotate(ink, a, 0).sum(axis=1)))
    coarse = max(np.arange(-max_deg, max_deg + 0.01, 0.5), key=score)
    fine = max(np.arange(coarse - 0.5, coarse + 0.51, 0.1), key=score)
    return float(fine) if score(fine) > score(0.0) * 1.02 else 0.0   # require a real gain over "no rotation"

def crop_margins(gray: np.ndarray):
    ink = _ink_mask(gray)
    ys, xs = np.where(ink > 0)
    if len(ys) < 50:
        return gray, False
    h, w = gray.shape
    pad = max(10, int(0.02 * max(h, w)))
    y0, y1, x0, x1 = max(ys.min() - pad, 0), min(ys.max() + pad, h), max(xs.min() - pad, 0), min(xs.max() + pad, w)
    if (y1 - y0) * (x1 - x0) > 0.9 * h * w:
        return gray, False
    return gray[y0:y1, x0:x1], True

def prepare(img: np.ndarray, *, max_side: int) -> tuple:
    """Return (PNG bytes, report). `img` may be BGR or gray."""
    gray = _gray(img)
    before = assess(gray)
    rep = {"before": before, "steps": [], "warnings": [], "blank": is_blank(before)}
    if rep["blank"]:
        rep["warnings"].append("page appears blank; model call skipped")
    else:
        angle = estimate_skew(gray)
        if abs(angle) >= 0.5:
            gray = _rotate(gray, angle); rep["steps"].append({"deskew_deg": round(angle, 2)})
        gray, cropped = crop_margins(gray)
        if cropped:
            rep["steps"].append("crop_margins")
        if before["noise_sigma"] > 5.0:       # light non-local-means only for genuinely noisy images
            gray = cv2.fastNlMeansDenoising(gray, None, h=min(10.0, before["noise_sigma"]), templateWindowSize=7, searchWindowSize=21)
            rep["steps"].append({"denoise_h": round(min(10.0, before["noise_sigma"]), 1)})
        if before["contrast_std"] < 45:
            gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray); rep["steps"].append("clahe_contrast")
        if before["blur_var"] < 60 and before["noise_sigma"] <= 5.0:
            blur = cv2.GaussianBlur(gray, (0, 0), 1.2)
            gray = cv2.addWeighted(gray, 1.5, blur, -0.5, 0); rep["steps"].append("unsharp_mask")
        if min(before["width"], before["height"]) < 500:
            rep["warnings"].append("low resolution (shorter side < 500 px); recognition may be unreliable")
    h, w = gray.shape
    if max(h, w) > max_side:                  # downscale only, never upscale
        s = max_side / max(h, w)
        gray = cv2.resize(gray, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA)
        rep["steps"].append({"downscale_to": [gray.shape[1], gray.shape[0]]})
    rep["output_size"] = [gray.shape[1], gray.shape[0]]
    ok, buf = cv2.imencode(".png", gray)
    if not ok:
        raise RuntimeError("PNG encoding failed")
    return buf.tobytes(), rep
