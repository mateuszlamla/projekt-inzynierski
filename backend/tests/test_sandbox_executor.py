import os

import polars as pl
import pytest

from app.services.sandbox.executor import (
    _safe_read_output_text,
    _truncate_stream,
    execute_code_in_sandbox,
)


@pytest.mark.anyio
async def test_sandbox_executes_simple_code():
    code = "import polars as pl\nprint('Hello Sandbox!')"
    result = await execute_code_in_sandbox(code, timeout=5.0)

    assert result.exit_code == 0
    assert not result.timed_out
    assert "Hello Sandbox!" in result.stdout
    assert result.stderr == ""
    assert result.execution_time_ms >= 0


@pytest.mark.anyio
async def test_sandbox_captures_exceptions():
    code = "x = 1 / 0"
    result = await execute_code_in_sandbox(code, timeout=5.0)

    assert result.exit_code != 0
    assert not result.timed_out
    assert "ZeroDivisionError" in result.stderr


@pytest.mark.anyio
async def test_sandbox_enforces_timeout():
    code = "import time\ntime.sleep(5)"
    result = await execute_code_in_sandbox(code, timeout=1.0)

    assert result.timed_out is True
    assert "Przekroczono limit czasu" in result.stderr


@pytest.mark.anyio
async def test_sandbox_injects_predefined_df(tmp_path):
    parquet_file = tmp_path / "test_data.parquet"
    df_sample = pl.DataFrame({"kategoria": ["A", "B", "C"], "wartosc": [10, 20, 30]})
    df_sample.write_parquet(parquet_file)

    # Kod użytkownika korzysta ze zmiennej `df` bez importu i wczytywania
    code = "print(df.shape)\nprint(df['wartosc'].sum())"
    result = await execute_code_in_sandbox(code, dataset_path=str(parquet_file), timeout=5.0)

    assert result.exit_code == 0
    assert not result.timed_out
    assert "(3, 2)" in result.stdout
    assert "60" in result.stdout


@pytest.mark.anyio
async def test_sandbox_read_only_protection(tmp_path):
    # Weryfikacja ochrony pliku źródłowego (:ro)
    parquet_file = tmp_path / "test_ro.parquet"
    pl.DataFrame({"x": [1]}).write_parquet(parquet_file)

    code = "with open('/data/dataset.parquet', 'w') as f: f.write('hack')"
    result = await execute_code_in_sandbox(code, dataset_path=str(parquet_file), timeout=5.0)

    assert result.exit_code != 0
    assert "Read-only file system" in result.stderr or "PermissionError" in result.stderr


@pytest.mark.anyio
async def test_sandbox_captures_plotly_chart():
    # Test automatycznego przechwycenia wykresu przez zmienną `fig`
    code = (
        "import plotly.graph_objects as go\n"
        "fig = go.Figure(data=[go.Bar(x=['A', 'B'], y=[10, 20])])\n"
        "print('Wykres utworzony!')"
    )
    result = await execute_code_in_sandbox(code, timeout=10.0)

    assert result.exit_code == 0
    assert "Wykres utworzony!" in result.stdout
    assert result.chart_data is not None
    assert "data" in result.chart_data
    assert result.chart_data["data"][0]["type"] == "bar"


@pytest.mark.anyio
async def test_sandbox_captures_explicit_chart_json():
    # Test bezpośredniego zapisu pliku chart.json przez użytkownika
    code = (
        "import json\n"
        "with open('/output/chart.json', 'w') as f:\n"
        "    json.dump({'custom_type': 'test_chart', 'value': 42}, f)\n"
    )
    result = await execute_code_in_sandbox(code, timeout=5.0)

    assert result.exit_code == 0
    assert result.chart_data == {"custom_type": "test_chart", "value": 42}


@pytest.mark.anyio
async def test_sandbox_no_chart_returns_none():
    code = "print('Zwykły tekst bez wykresu')"
    result = await execute_code_in_sandbox(code, timeout=5.0)

    assert result.exit_code == 0
    assert result.chart_data is None


@pytest.mark.anyio
async def test_sandbox_lazy_frame_does_not_load_df(tmp_path):
    parquet_file = tmp_path / "lazy.parquet"
    pl.DataFrame({"x": [1, 2, 3]}).write_parquet(parquet_file)

    code = "print(lf.select(pl.col('x').sum()).collect().item())\nprint(globals()['df'])"
    result = await execute_code_in_sandbox(code, dataset_path=str(parquet_file), timeout=5.0)

    assert result.exit_code == 0, result.stderr
    assert result.stdout.split() == ["6", "None"]
    # Sama ramka `lf` nie pojawia się jako tabela wynikowa
    assert result.output_objects == []


@pytest.mark.anyio
async def test_sandbox_explains_out_of_memory():
    code = "data = bytearray(200 * 1024 * 1024)"
    result = await execute_code_in_sandbox(code, timeout=10.0, memory_limit="64m")

    assert result.exit_code == 137
    assert "limit pamięci" in result.stderr


def test_safe_read_output_blocks_symlinks_and_oversized_files(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP_SECRET_ENV", encoding="utf-8")

    out_dir = tmp_path / "output"
    out_dir.mkdir()

    # 1. Zwykły plik wewnątrz /output działa poprawnie
    valid = out_dir / "chart.json"
    valid.write_text('{"ok": true}', encoding="utf-8")
    assert _safe_read_output_text(str(out_dir), "chart.json") == '{"ok": true}'

    # 2. Dowiązanie symboliczne do pliku spoza /output zostaje odrzucone
    symlink_file = out_dir / "chart.html"
    os.symlink(secret, symlink_file)
    assert _safe_read_output_text(str(out_dir), "chart.html") is None

    # 3. Plik przekraczający dozwolony rozmiar zostaje odrzucony przed wczytaniem do RAM
    oversized = out_dir / "objects.json"
    oversized.write_bytes(b"x" * 2048)
    assert _safe_read_output_text(str(out_dir), "objects.json", max_bytes=1024) is None


def test_truncate_stream_caps_large_stdout():
    raw = b"A" * 5000
    out = _truncate_stream(raw, max_bytes=2048)
    assert out.startswith("A" * 2048)
    assert "wyjście przycięte" in out


@pytest.mark.anyio
async def test_sandbox_enforces_readonly_rootfs_and_allows_matplotlib():
    # Próba zapisu w katalogu domowym poza tmpfs (/workspace, /tmp) musi się nie powieść,
    # a jednocześnie Matplotlib musi działać bez ostrzeżeń na stderr dzięki MPLCONFIGDIR
    code = (
        "import pathlib\n"
        "try:\n"
        "    pathlib.Path('/home/sandboxuser/probe.txt').write_text('x')\n"
        "    print('ROOTFS_WRITABLE')\n"
        "except OSError:\n"
        "    print('ROOTFS_READONLY')\n"
        "pathlib.Path('/workspace/scratch.txt').write_text('ok')\n"
        "import matplotlib.pyplot as plt\n"
        "plt.plot([1, 2], [3, 4])\n"
    )
    result = await execute_code_in_sandbox(code, timeout=10.0)

    assert result.exit_code == 0, result.stderr
    assert "ROOTFS_READONLY" in result.stdout
    assert result.stderr == ""
    assert any(o.get("kind") == "chart" for o in result.output_objects)


@pytest.mark.anyio
async def test_sandbox_blocks_symlink_escape_from_container():
    code = "import os\nos.symlink('/etc/passwd', '/output/chart.html')\n"
    result = await execute_code_in_sandbox(code, timeout=5.0)

    assert result.exit_code == 0
    assert result.chart_data is None
    assert result.output_objects == []


@pytest.mark.anyio
async def test_sandbox_enforces_pids_limit():
    code = (
        "import threading, time\n"
        "ev = threading.Event()\n"
        "started = 0\n"
        "try:\n"
        "    for _ in range(100):\n"
        "        t = threading.Thread(target=ev.wait)\n"
        "        t.start()\n"
        "        started += 1\n"
        "    print('ALL_STARTED')\n"
        "except RuntimeError:\n"
        "    print('PIDS_LIMITED', started)\n"
        "finally:\n"
        "    ev.set()\n"
    )
    result = await execute_code_in_sandbox(code, timeout=5.0, pids_limit=32)

    assert result.exit_code == 0, result.stderr
    assert "PIDS_LIMITED" in result.stdout
