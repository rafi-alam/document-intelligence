"""Turns drawn pages into pictures that look like scans and phone photos."""

import io
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image

type Picture = np.ndarray


def render(document: pymupdf.Document, dpi: int, color: bool = False) -> list[Picture]:
    space = pymupdf.csRGB if color else pymupdf.csGRAY
    pictures = []
    for page in document:
        pixels = page.get_pixmap(dpi=dpi, colorspace=space)
        shape = (pixels.height, pixels.width, 3) if color else (pixels.height, pixels.width)
        pictures.append(np.frombuffer(pixels.samples, np.uint8).reshape(shape).copy())
    return pictures


def tilt(picture: Picture, degrees: float) -> Picture:
    height, width = picture.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), degrees, 1)
    return cv2.warpAffine(picture, matrix, (width, height), borderValue=(255, 255, 255))


def turn(picture: Picture) -> Picture:
    return cv2.rotate(picture, cv2.ROTATE_90_CLOCKWISE)


def shade(picture: Picture, darkest: float) -> Picture:
    """Light from the left, dark on the right."""
    ramp = np.linspace(1, darkest, picture.shape[1], dtype=np.float32)
    ramp = ramp.reshape(1, -1, *([1] * (picture.ndim - 2)))
    return (picture * ramp).astype(np.uint8)


def fade(picture: Picture, blackest: int) -> Picture:
    """Weak print: black becomes gray."""
    return (blackest + picture.astype(np.float32) * (255 - blackest) / 255).astype(np.uint8)


def speckle(picture: Picture, strength: float, seed: int = 7) -> Picture:
    noise = np.random.default_rng(seed).normal(0, strength, picture.shape)
    return np.clip(picture + noise, 0, 255).astype(np.uint8)


def blur(picture: Picture, radius: float) -> Picture:
    return cv2.GaussianBlur(picture, (0, 0), radius)


def photograph(picture: Picture) -> Picture:
    """A sheet on a dark table, seen at an angle."""
    height, width = picture.shape[:2]
    corners = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    seen = np.float32(
        [
            [width * 0.07, height * 0.05],
            [width * 0.95, height * 0.03],
            [width * 0.98, height * 0.97],
            [width * 0.03, height * 0.95],
        ]
    )
    matrix = cv2.getPerspectiveTransform(corners, seen)
    return cv2.warpPerspective(picture, matrix, (width, height), borderValue=(70, 80, 95))


def stamp(picture: Picture, text: str) -> Picture:
    """A red rubber stamp over the amounts of a color page."""
    height, width = picture.shape[:2]
    ink = np.zeros((height, width), np.uint8)
    size = width / 500
    place = (int(width * 0.50), int(height * 0.50))
    cv2.putText(ink, text, place, cv2.FONT_HERSHEY_DUPLEX, size, 255, int(size * 3))
    ink = _tilt_ink(ink, 18)
    share = (ink.astype(np.float32) / 255 * 0.55)[:, :, None]
    red = np.array([200, 30, 40], np.float32)
    return (picture * (1 - share) + red * share).astype(np.uint8)


def _tilt_ink(ink: Picture, degrees: float) -> Picture:
    height, width = ink.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), degrees, 1)
    return cv2.warpAffine(ink, matrix, (width, height))


def save_picture(path: Path, pictures: list[Picture], dpi: int, quality: int = 70) -> None:
    images = [Image.fromarray(picture) for picture in pictures]
    if path.suffix == ".tiff":
        images = [image.convert("1", dither=Image.Dither.NONE) for image in images]
        options = {"compression": "group4", "save_all": True, "append_images": images[1:]}
        images[0].save(path, dpi=(dpi, dpi), **options)
    elif path.suffix == ".png":
        images[0].quantize(16).save(path, dpi=(dpi, dpi))
    else:
        images[0].save(path, dpi=(dpi, dpi), quality=quality)


def scanned_pdf(pictures: list[Picture], quality: int = 60) -> pymupdf.Document:
    document = pymupdf.open()
    for picture in pictures:
        file = io.BytesIO()
        Image.fromarray(picture).save(file, "JPEG", quality=quality)
        turned = picture.shape[1] > picture.shape[0]
        page = document.new_page(width=842 if turned else 595, height=595 if turned else 842)
        page.insert_image(page.rect, stream=file.getvalue())
    return document
