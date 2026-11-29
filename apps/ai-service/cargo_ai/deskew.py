"""Estimate small scan rotations without modifying the document preview."""

import math

from PIL import Image, ImageChops, ImageOps

DESKEW_VERSION = "deskew-v1"
DESKEW_CONFIG = {
    "sampleMaxEdge": 384,
    "maxCorrectionDegrees": 6,
    "coarseStepDegrees": 1,
    "searchStepDegrees": 0.5,
    "minCorrectionDegrees": 1.0,
    "minProjectionGain": 1.08,
    "rotatedPngCompression": 1,
}


def projection_score(edges: Image.Image, angle: float) -> int:
    rotated = edges.rotate(angle, resample=Image.Resampling.BILINEAR)
    # A horizontal projection peaks when strokes from the same text line share rows.
    rows = rotated.resize((1, rotated.height), Image.Resampling.BOX).tobytes()
    return sum(density**2 for density in rows)


def correction_angle(image: Image.Image) -> float:
    sample = image.copy()
    limit = DESKEW_CONFIG["sampleMaxEdge"]
    sample.thumbnail((limit, limit))
    # Horizontal differences highlight glyph strokes and suppress solid backgrounds and rules.
    edges = ImageChops.difference(sample, ImageChops.offset(sample, 2, 0))
    border_x, border_y = edges.width // 20, edges.height // 20
    edges = ImageOps.crop(edges, (border_x, border_y, border_x, border_y))
    initial = projection_score(edges, 0)
    if not initial:
        return 0

    maximum = DESKEW_CONFIG["maxCorrectionDegrees"]
    scores = {0.0: initial}
    for degree in range(-maximum, maximum + 1, DESKEW_CONFIG["coarseStepDegrees"]):
        if degree != 0:
            scores[float(degree)] = projection_score(edges, degree)
    coarse = max(scores, key=scores.__getitem__)
    step = DESKEW_CONFIG["searchStepDegrees"]
    for angle in (coarse - step, coarse + step):
        if abs(angle) < maximum:
            scores[angle] = projection_score(edges, angle)
    best_angle = max(scores, key=scores.__getitem__)
    if (
        not DESKEW_CONFIG["minCorrectionDegrees"] <= abs(best_angle) < maximum
        or scores[best_angle] < initial * DESKEW_CONFIG["minProjectionGain"]
    ):
        return 0
    return best_angle


def deskew_image(image: Image.Image, *, max_edge: int, max_pixels: int) -> Image.Image:
    angle = correction_angle(image)
    if not angle:
        return image
    cosine, sine = math.cos(math.radians(angle)), abs(math.sin(math.radians(angle)))
    # Pillow's expanded canvas rounds both sides outwards. Bound it before allocating.
    width = math.ceil(image.width * cosine + image.height * sine) + 2
    height = math.ceil(image.width * sine + image.height * cosine) + 2
    if max(width, height) > max_edge or width * height > max_pixels:
        return image
    return image.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
