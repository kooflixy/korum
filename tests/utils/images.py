from io import BytesIO

from PIL import Image


def generate_image(
    width: int = 100,
    height: int = 100,
    format: str = "JPEG",
    color: str = "red",
) -> bytes:
    with Image.new("RGB", (width, height), color) as image:
        with BytesIO() as buffer:
            image.save(buffer, format=format)
            return buffer.getvalue()
