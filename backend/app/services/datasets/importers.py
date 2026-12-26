"""
Konwersja wgranego pliku (CSV, JSON, NDJSON) do Parquet. Pliki CSV i NDJSON są
przetwarzane strumieniowo, więc nie muszą mieścić się w pamięci.
"""

import codecs
import csv
import json
import re
from dataclasses import dataclass

import polars as pl

from app.exceptions import InvalidRequestError

SUPPORTED_SOURCE_TYPES = ("csv", "json", "ndjson", "jsonl")
SEPARATORS = (",", ";", "\t")
ENCODINGS = ("utf-8", "cp1250")

CHUNK_SIZE = 1024 * 1024
SAMPLE_SIZE = 64 * 1024
DECIMAL_COMMA_VALUE = re.compile(r"^\s*-?\d+,\d+\s*$")
# Od jakiego udziału liczb kolumna tekstowa wygląda na liczbową z błędnymi wpisami
MOSTLY_NUMERIC_SHARE = 0.9


@dataclass
class CsvOptions:
    """Ustawienia odczytu CSV; None oznacza wykrycie automatyczne."""

    separator: str | None = None
    encoding: str | None = None


def convert_to_parquet(
    source_type: str, raw_path: str, parquet_path: str, options: CsvOptions
) -> list[str]:
    """Zapisuje plik jako Parquet i zwraca ostrzeżenia dla użytkownika."""
    if source_type == "csv":
        return _csv_to_parquet(raw_path, parquet_path, options)
    if source_type == "json" and not _looks_like_ndjson(raw_path):
        # Zwykłego JSON (jedna tablica) nie da się czytać strumieniowo
        pl.read_json(raw_path, infer_schema_length=None).write_parquet(parquet_path)
    else:
        _ndjson_to_parquet(raw_path, parquet_path)
    return _text_column_warnings(parquet_path)


def _looks_like_ndjson(path: str) -> bool:
    """Pierwsza linia jest kompletnym obiektem JSON i nie jest to cały plik."""
    with open(path, "rb") as f:
        first_line = f.readline(SAMPLE_SIZE).lstrip(codecs.BOM_UTF8).strip()
        has_more = bool(f.read(SAMPLE_SIZE).strip())
    if not has_more or not first_line.startswith(b"{"):
        return False
    try:
        return isinstance(json.loads(first_line), dict)
    except ValueError:
        return False


def _ndjson_to_parquet(path: str, parquet_path: str):
    try:
        pl.scan_ndjson(path, infer_schema_length=10000).sink_parquet(parquet_path)
    except pl.exceptions.ComputeError:
        pl.scan_ndjson(path, infer_schema_length=None).sink_parquet(parquet_path)


def _is_valid_utf8(path: str) -> bool:
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        with open(path, "rb") as f:
            while chunk := f.read(CHUNK_SIZE):
                decoder.decode(chunk)
        decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        return False
    return True


def _to_utf8(path: str, encoding: str | None) -> str:
    """Zwraca ścieżkę pliku w UTF-8; inne kodowanie przepisuje do nowego pliku."""
    with open(path, "rb") as f:
        has_utf16_mark = f.read(2) in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
    if has_utf16_mark:
        # Excel „Tekst Unicode”: znacznik jest jednoznaczny, więc wygrywa z wyborem
        encoding = "utf-16"
    elif encoding is None:
        encoding = "utf-8" if _is_valid_utf8(path) else "cp1250"
    elif encoding == "utf-8" and not _is_valid_utf8(path):
        raise InvalidRequestError("Plik nie jest w UTF-8. Wybierz kodowanie Windows-1250.")

    if encoding == "utf-8":
        return path

    utf8_path = f"{path}.utf8"
    decoder = codecs.getincrementaldecoder(encoding)(errors="replace")
    with open(path, "rb") as source, open(utf8_path, "wb") as target:
        while chunk := source.read(CHUNK_SIZE):
            target.write(decoder.decode(chunk).encode("utf-8"))
        target.write(decoder.decode(b"", final=True).encode("utf-8"))
    return utf8_path


def _sample_lines(path: str) -> list[str]:
    with open(path, "rb") as f:
        sample = f.read(SAMPLE_SIZE)
    lines = sample.decode("utf-8-sig", errors="replace").splitlines()
    # Ostatnia linia próbki może być ucięta
    return lines[:-1] if len(sample) == SAMPLE_SIZE and len(lines) > 1 else lines


def _detect_separator(lines: list[str]) -> str:
    """Separator najczęściej występujący w nagłówku, poza cudzysłowami."""
    header = re.sub(r'"[^"]*"', "", lines[0]) if lines else ""
    best = max(SEPARATORS, key=header.count)
    return best if header.count(best) else ","


def _uses_decimal_comma(lines: list[str], separator: str) -> bool:
    """Polski Excel: separator ';' i liczby w rodzaju 12,5."""
    if separator == ",":
        return False
    rows = csv.reader(lines[1:200], delimiter=separator)
    return any(DECIMAL_COMMA_VALUE.match(value) for row in rows for value in row)


def _csv_to_parquet(path: str, parquet_path: str, options: CsvOptions) -> list[str]:
    utf8_path = _to_utf8(path, options.encoding)
    lines = _sample_lines(utf8_path)
    separator = options.separator or _detect_separator(lines)
    reader = {"separator": separator, "decimal_comma": _uses_decimal_comma(lines, separator)}

    def convert(**extra):
        pl.scan_csv(utf8_path, **reader, **extra).sink_parquet(parquet_path)

    warnings = []
    try:
        # Szybka ścieżka: typy wyznaczone z pierwszych wierszy
        convert(infer_schema_length=10000)
    except pl.exceptions.ComputeError:
        try:
            # Dalej w pliku jest wartość niepasująca do typu (np. 2.5 w kolumnie
            # liczb całkowitych), więc wyznaczamy typy z całego pliku
            convert(infer_schema_length=None)
        except pl.exceptions.ComputeError:
            # Zostają wiersze z nadmiarowymi polami: obcinamy je i mówimy o tym
            convert(infer_schema_length=None, truncate_ragged_lines=True)
            count = _count_long_rows(utf8_path, separator)
            warnings.append(
                f"Wiersze z za dużą liczbą pól: {count}. Nadmiarowe wartości pominięto."
            )

    return warnings + _text_column_warnings(parquet_path)


def _count_long_rows(path: str, separator: str) -> int:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f, delimiter=separator)
        width = len(next(rows, []))
        return sum(len(row) > width for row in rows)


def _text_column_warnings(parquet_path: str) -> list[str]:
    """Kolumny prawie w całości liczbowe, które przez kilka wpisów zostały tekstem."""
    lf = pl.scan_parquet(parquet_path)
    columns = [name for name, dtype in lf.collect_schema().items() if dtype == pl.String]
    warnings = []
    for name in columns:
        value = pl.col(name).str.strip_chars().replace("", None)
        number = value.str.replace(",", ".", literal=True).cast(pl.Float64, strict=False)
        filled, numeric = (
            lf.select(value.count().alias("filled"), number.count().alias("numeric"))
            .collect(engine="streaming")
            .row(0)
        )
        bad = filled - numeric
        if bad and numeric >= filled * MOSTLY_NUMERIC_SHARE:
            warnings.append(
                f"Kolumna '{name}' jest tekstowa, bo {bad} wartości nie da się odczytać "
                "jako liczby."
            )
    return warnings
