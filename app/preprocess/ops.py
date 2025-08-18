from __future__ import annotations

from typing import Optional, Tuple, List

Image2D = List[List[int]]


def _box_filter(image: Image2D, ksize: int) -> Image2D:
    if ksize <= 1:
        return image
    h = len(image)
    w = len(image[0]) if h else 0
    pad = ksize // 2
    # pad edges
    padded: Image2D = []
    top = [row[:] for row in ([image[0]] * pad)] if h else []
    bottom = [row[:] for row in ([image[-1]] * pad)] if h else []
    middle = []
    for row in image:
        left = [row[0]] * pad
        right = [row[-1]] * pad
        middle.append(left + row[:] + right)
    padded = top + middle + bottom
    # integral image
    ih = len(padded)
    iw = len(padded[0]) if ih else 0
    integral = [[0] * (iw + 1) for _ in range(ih + 1)]
    for y in range(1, ih + 1):
        row_sum = 0
        for x in range(1, iw + 1):
            row_sum += padded[y - 1][x - 1]
            integral[y][x] = integral[y - 1][x] + row_sum
    out: Image2D = [[0] * w for _ in range(h)]
    area = ksize * ksize
    for y in range(h):
        for x in range(w):
            y0 = y
            x0 = x
            y1 = y0 + ksize
            x1 = x0 + ksize
            s = integral[y1][x1] - integral[y0][x1] - integral[y1][x0] + integral[y0][x0]
            out[y][x] = int(min(255, max(0, round(s / area))))
    return out


def denoise(image: Image2D, kernel_size: int = 3) -> Image2D:
    return _box_filter(image, max(1, kernel_size | 1))


def equalize(image: Image2D) -> Image2D:
    h = [0] * 256
    total = 0
    for row in image:
        for v in row:
            h[v] += 1
            total += 1
    cdf = [0] * 256
    c = 0
    for i in range(256):
        c += h[i]
        cdf[i] = c
    cmin = next((cdf[i] for i in range(256) if cdf[i] > 0), 0)
    if total == 0 or cmin == 0:
        return image
    out: Image2D = []
    for row in image:
        out.append([int((cdf[v] - cmin) * 255 / (total - cmin)) for v in row])
    return out


def undistort_perspective(image: Image2D) -> Image2D:
    return image


def crop_roi(image: Image2D, roi: Tuple[int, int, int, int]) -> Image2D:
    x, y, w, h = roi
    h_img = len(image)
    w_img = len(image[0]) if h_img else 0
    x1 = max(0, x)
    y1 = max(0, y)
    x2 = min(w_img, x + w)
    y2 = min(h_img, y + h)
    return [row[x1:x2] for row in image[y1:y2]]


def overlay_debug(image: Image2D, roi: Optional[Tuple[int, int, int, int]] = None, threshold: Optional[float] = None):
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None
    h = len(image)
    w = len(image[0]) if h else 0
    # Build RGB image buffer
    import array
    buf = array.array('B')
    for row in image:
        for v in row:
            buf.extend([v, v, v])
    img = Image.frombytes('RGB', (w, h), buf.tobytes())
    draw = ImageDraw.Draw(img)
    if roi:
        x, y, rw, rh = roi
        draw.rectangle((x, y, x + rw, y + rh), outline=(0, 255, 0), width=2)
    if threshold is not None:
        draw.text((10, 10), f"thr={threshold:.2f}", fill=(255, 255, 0))
    return img