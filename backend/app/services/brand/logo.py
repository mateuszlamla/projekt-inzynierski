import io
import warnings

from PIL import Image

from app.exceptions import InvalidRequestError

MAX_LOGO_BYTES = 1024 * 1024
MAX_LOGO_SIDE = 4000
# Bez SVG: może zawierać skrypty i odwołania do zewnętrznych plików
LOGO_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg"}


def validate_logo(content: bytes) -> str:
    """Typ MIME logo ustalony z zawartości pliku, a nie z nazwy ani nagłówka żądania."""
    if len(content) > MAX_LOGO_BYTES:
        raise InvalidRequestError("Logo może mieć najwyżej 1 MB.")
    try:
        with warnings.catch_warnings():
            # Rozmiar sprawdzamy sami, zanim obraz zostanie rozpakowany
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content), formats=list(LOGO_TYPES)) as image:
                if max(image.size) <= MAX_LOGO_SIDE:
                    image.load()
                size, image_format = image.size, image.format
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise InvalidRequestError("Logo musi być poprawnym plikiem PNG lub JPG.") from exc
    if max(size) > MAX_LOGO_SIDE:
        raise InvalidRequestError(
            f"Logo może mieć najwyżej {MAX_LOGO_SIDE} px szerokości i wysokości."
        )
    return LOGO_TYPES[image_format]
