# Minimalny kontrast tekstu do tła według WCAG 2 (poziom AA)
MIN_CONTRAST = 4.5


def _contrast_with_white(rgb: tuple[float, ...]) -> float:
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    return 1.05 / (luminance + 0.05)


def readable_on_white(color: str) -> str:
    """Kolor marki, w razie potrzeby przyciemniony tak, żeby tekst na białym tle był czytelny."""
    channels = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    for percent in range(100, -1, -5):
        scaled = [round(c * percent / 100) for c in channels]
        if _contrast_with_white(tuple(c / 255 for c in scaled)) >= MIN_CONTRAST:
            break
    return "#" + "".join(f"{c:02x}" for c in scaled)
