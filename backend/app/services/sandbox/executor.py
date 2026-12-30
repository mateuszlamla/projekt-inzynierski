import ast
import asyncio
import json
import logging
import os
import shutil
import socket
import stat
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from functools import lru_cache

from app.config import get_settings

logger = logging.getLogger(__name__)

# 128 + SIGKILL: tak kończy się kontener ubity po przekroczeniu limitu pamięci
OUT_OF_MEMORY_EXIT_CODE = 137
# Maksymalny rozmiar pojedynczego pliku wynikowego z /output wczytywanego przez backend (10 MB)
MAX_OUTPUT_FILE_BYTES = 10 * 1024 * 1024
# Maksymalny rozmiar strumieni stdout i stderr zwracanych z kontenera (1 MB)
MAX_STDIO_BYTES = 1 * 1024 * 1024

_semaphore_state: tuple[asyncio.AbstractEventLoop | None, int, asyncio.Semaphore | None] = (
    None,
    0,
    None,
)


def _get_sandbox_semaphore(max_concurrent: int) -> asyncio.Semaphore:
    """Zwraca semafor powiązany z bieżącą pętlą zdarzeń ograniczający równoległe kontenery."""
    global _semaphore_state
    loop = asyncio.get_running_loop()
    limit = max(1, int(max_concurrent))
    prev_loop, prev_limit, prev_sem = _semaphore_state
    if prev_sem is None or prev_loop is not loop or prev_limit != limit:
        prev_sem = asyncio.Semaphore(limit)
        _semaphore_state = (loop, limit, prev_sem)
    return prev_sem


def _truncate_stream(raw: bytes, max_bytes: int = MAX_STDIO_BYTES) -> str:
    if len(raw) <= max_bytes:
        return raw.decode("utf-8", errors="replace")
    clipped = raw[:max_bytes].decode("utf-8", errors="replace")
    return f"{clipped}\n[...wyjście przycięte po przekroczeniu limitu {max_bytes // 1024} KB...]"


def _safe_read_output_text(
    output_dir: str,
    filename: str,
    max_bytes: int = MAX_OUTPUT_FILE_BYTES,
) -> str | None:
    """
    Bezpiecznie odczytuje zwykły plik utworzony w /output przez kontener Sandboxa.
    Blokuje ataki przez dowiązania symboliczne (symlink traversal), potoki nazwane (FIFO),
    urządzenia specjalne oraz pliki przekraczające `max_bytes`.
    """
    candidate = os.path.join(output_dir, filename)
    try:
        st = os.lstat(candidate)
    except FileNotFoundError:
        return None
    except OSError as exc:
        logger.warning("Odrzucono plik wyjściowy %s (błąd lstat: %s)", filename, exc)
        return None

    if not stat.S_ISREG(st.st_mode):
        logger.warning(
            "Zablokowano próbę odczytu pliku niebędącego zwykłym plikiem w /output: %s (mode=%o)",
            filename,
            st.st_mode,
        )
        return None

    if st.st_size > max_bytes:
        logger.warning(
            "Zablokowano odczyt pliku %s z /output przekraczającego limit (%d > %d B)",
            filename,
            st.st_size,
            max_bytes,
        )
        return None

    real_out = os.path.realpath(output_dir)
    real_cand = os.path.realpath(candidate)
    try:
        if os.path.commonpath([real_out, real_cand]) != real_out or real_cand == real_out:
            logger.warning("Zablokowano ucieczkę ścieżki poza /output: %s", filename)
            return None
    except ValueError:
        return None

    open_flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )
    fd = None
    try:
        fd = os.open(candidate, open_flags)
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or fst.st_size > max_bytes:
            logger.warning("Odrzucono deskryptor pliku %s po weryfikacji fstat", filename)
            return None
        with os.fdopen(fd, "rb") as f:
            fd = None
            data = f.read(max_bytes + 1)
        if len(data) > max_bytes:
            logger.warning("Plik %s urósł ponad limit podczas odczytu", filename)
            return None
        return data.decode("utf-8")
    except Exception as exc:
        logger.warning("Nie udało się bezpiecznie odczytać pliku %s: %s", filename, exc)
        return None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


async def _force_remove_container(
    container_name: str, proc: asyncio.subprocess.Process | None
) -> None:
    """Ubija lokalny proces klienta docker oraz wymusza usunięcie kontenera w demonie."""
    if proc and proc.returncode is None:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        kill_proc = await asyncio.create_subprocess_exec(
            "docker",
            "rm",
            "-f",
            container_name,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await kill_proc.wait()
    except Exception as exc:
        logger.error("Nie udało się wymusić usunięcia kontenera %s: %s", container_name, exc)


@dataclass
class SandboxResult:
    """Wynik wykonania kodu w kontenerze Sandboxa."""

    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool
    execution_time_ms: int
    chart_data: dict | list | None = None
    table_data: dict | None = None
    output_objects: list[dict] = field(default_factory=list)


@lru_cache(maxsize=1)
def _get_container_app_host_path() -> str | None:
    """
    Gdy backend działa w kontenerze Docker (/.dockerenv), pobiera z demona
    rzeczywistą ścieżkę hosta zamontowaną pod /app.
    """
    if not os.path.exists("/.dockerenv"):
        return None
    try:
        fmt = '{{range .Mounts}}{{if eq .Destination "/app"}}{{.Source}}{{end}}{{end}}'
        res = subprocess.run(
            ["docker", "inspect", socket.gethostname(), "--format", fmt],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        source = res.stdout.strip()
        return source if res.returncode == 0 and source else None
    except Exception as e:
        logger.warning("Nie udało się pobrać ścieżki hosta dla /app: %s", e)
        return None


def _to_host_path(path: str) -> str:
    """Tłumaczy ścieżkę kontenera (/app/...) na ścieżkę widoczną dla demona Dockera."""
    abs_path = os.path.abspath(path).replace("\\", "/")
    host_app = _get_container_app_host_path()
    if host_app and (abs_path == "/app" or abs_path.startswith("/app/")):
        rel = abs_path.removeprefix("/app").lstrip("/")
        sep = "\\" if "\\" in host_app else "/"
        base = host_app.rstrip("/\\")
        return f"{base}{sep}{rel.replace('/', sep)}" if rel else base
    return abs_path


def _uses_df(code: str) -> bool:
    """Czy skrypt odwołuje się do `df`. Przy błędzie składni zakładamy, że tak."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return True
    return any(isinstance(node, ast.Name) and node.id == "df" for node in ast.walk(tree))


def _prepare_script(code: str, has_dataset: bool) -> str:
    """
    Wstrzykuje środowisko startowe (prelude) oraz automatyczne przechwytywanie
    wykresów (Plotly/Matplotlib) i przekształconych tabel (Polars) po kodzie użytkownika.
    """
    if has_dataset:
        # `df` to cały zbiór w pamięci, więc czytamy go tylko wtedy, gdy jest używany.
        # `lf` czyta leniwie i działa także dla danych większych niż limit pamięci
        load_df = 'pl.read_parquet("/data/dataset.parquet")' if _uses_df(code) else "None"
        prelude = (
            "import polars as pl\n"
            "import numpy as np\n"
            "try:\n"
            '    lf = pl.scan_parquet("/data/dataset.parquet")\n'
            f"    df = {load_df}\n"
            "except Exception as _e:\n"
            "    import sys\n"
            '    print(f"Błąd ładowania ramki danych: {_e}", file=sys.stderr)\n'
            "    df = pl.DataFrame()\n"
            "    lf = df.lazy()\n"
            "_initial_df_id = id(df)\n"
            "_initial_lf_id = id(lf)\n"
            "# --- Kod użytkownika ---\n"
        )
    else:
        prelude = (
            "import polars as pl\n"
            "import numpy as np\n"
            "df = None\n"
            "lf = None\n"
            "_initial_df_id = id(df)\n"
            "_initial_lf_id = id(lf)\n"
            "# --- Kod użytkownika ---\n"
        )

    epilogue = (
        "\n# --- Automatyczne przechwytywanie wszystkich obiektów wyjściowych ---\n"
        "try:\n"
        "    import json as _json\n"
        "    import os as _os\n"
        "    import sys as _sys\n"
        "    _os.makedirs('/output', exist_ok=True)\n"
        "    _objects = []\n"
        "    if _os.path.exists('/output/chart.json'):\n"
        "        with open('/output/chart.json', encoding='utf-8') as _cf:\n"
        "            _objects.append({\n"
        "                'kind': 'chart',\n"
        "                'name': 'chart.json',\n"
        "                'data': _json.load(_cf),\n"
        "            })\n"
        "    _user_items = [\n"
        "        (_k, _v) for _k, _v in list(locals().items()) if not _k.startswith('_')\n"
        "    ]\n"
        "    for _k, _v in _user_items:\n"
        "        if hasattr(_v, 'to_json') and hasattr(_v, 'data') and hasattr(_v, 'layout'):\n"
        "            _fig_dict = _json.loads(_v.to_json())\n"
        "            _objects.append({'kind': 'chart', 'name': _k, 'data': _fig_dict})\n"
        "            if _k == 'fig' and not _os.path.exists('/output/chart.json'):\n"
        "                with open('/output/chart.json', 'w', encoding='utf-8') as _f:\n"
        "                    _json.dump(_fig_dict, _f)\n"
        "    if 'matplotlib.pyplot' in _sys.modules:\n"
        "        import base64 as _b64\n"
        "        import io as _io\n"
        "        import matplotlib.pyplot as _plt\n"
        "        for _fnum in _plt.get_fignums():\n"
        "            _buf = _io.BytesIO()\n"
        "            _plt.figure(_fnum).savefig(_buf, format='png', bbox_inches='tight', dpi=140)\n"
        "            _objects.append({\n"
        "                'kind': 'chart',\n"
        "                'name': f'matplotlib #{_fnum}',\n"
        "                'data': {\n"
        "                    'format': 'png',\n"
        "                    'image_base64': _b64.b64encode(_buf.getvalue()).decode('ascii'),\n"
        "                },\n"
        "            })\n"
        "    for _k, _v in _user_items:\n"
        "        if _k == 'lf' and id(_v) == _initial_lf_id:\n"
        "            continue\n"
        "        if isinstance(_v, pl.LazyFrame):\n"
        "            _v = _v.limit(50).collect()\n"
        "        if isinstance(_v, pl.DataFrame):\n"
        "            if _k == 'df' and id(_v) == _initial_df_id:\n"
        "                continue\n"
        "            _objects.append({\n"
        "                'kind': 'table',\n"
        "                'name': _k,\n"
        "                'data': {\n"
        "                    'var_name': _k,\n"
        "                    'total_rows': _v.height,\n"
        "                    'total_cols': _v.width,\n"
        "                    'columns': _v.columns,\n"
        "                    'dtypes': {c: str(t) for c, t in zip(_v.columns, _v.dtypes)},\n"
        "                    'rows': _v.head(50).to_dicts(),\n"
        "                },\n"
        "            })\n"
        "    if _objects:\n"
        "        with open('/output/objects.json', 'w', encoding='utf-8') as _of:\n"
        "            _of.write(_json.dumps(_objects[:20], default=str))\n"
        "except Exception:\n"
        "    pass\n"
    )

    return prelude + code + epilogue


async def execute_code_in_sandbox(
    code: str,
    dataset_path: str | None = None,
    timeout: float | None = None,
    memory_limit: str | None = None,
    cpu_limit: str | None = None,
    pids_limit: int | None = None,
) -> SandboxResult:
    """
    Uruchamia kod w izolowanym, utwardzonym kontenerze Docker i przechwytuje wyniki.
    """
    settings = get_settings()
    timeout = timeout if timeout is not None else settings.sandbox_timeout_seconds
    memory = memory_limit or settings.sandbox_memory_limit
    cpus = cpu_limit or settings.sandbox_cpu_limit
    pids = pids_limit if pids_limit is not None else settings.sandbox_pids_limit
    image = settings.sandbox_image
    semaphore = _get_sandbox_semaphore(settings.sandbox_max_concurrent)

    run_id = uuid.uuid4().hex[:12]
    container_name = f"sandbox_run_{run_id}"

    # Tymczasowy katalog na pliki wyjściowe (wykresy/dane ze skryptu)
    output_dir = os.path.abspath(
        os.path.join(settings.storage_dir, "..", "sandbox_runs", run_id)
    ).replace("\\", "/")
    os.makedirs(output_dir, exist_ok=True)
    try:
        os.chmod(output_dir, 0o1777)
    except Exception:
        pass

    cmd = [
        "docker",
        "run",
        "--name",
        container_name,
        "--rm",
        "-i",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        f"--pids-limit={pids}",
        f"--memory={memory}",
        f"--memory-swap={memory}",
        f"--cpus={cpus}",
        "--network",
        "none",
        "--env",
        "MPLBACKEND=Agg",
        "--env",
        "MPLCONFIGDIR=/tmp/matplotlib",
        "--env",
        "PYTHONDONTWRITEBYTECODE=1",
        "--env",
        "POLARS_MAX_THREADS=4",
        "--env",
        "OMP_NUM_THREADS=4",
        "--env",
        "OPENBLAS_NUM_THREADS=4",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=256m",
        "--tmpfs",
        "/workspace:rw,noexec,nosuid,size=64m,uid=1000,gid=1000",
        "--mount",
        f"type=bind,src={_to_host_path(output_dir)},dst=/output",
    ]

    has_dataset = False
    staged_dataset_path: str | None = None
    if dataset_path:
        abs_path = os.path.abspath(dataset_path).replace("\\", "/")
        if not os.path.exists(abs_path):
            shutil.rmtree(output_dir, ignore_errors=True)
            return SandboxResult(
                stdout="",
                stderr=f"Błąd: Plik zbioru danych nie istnieje pod ścieżką: {dataset_path}",
                exit_code=1,
                timed_out=False,
                execution_time_ms=0,
            )

        mount_src_path = abs_path
        if _get_container_app_host_path() and not (
            abs_path == "/app" or abs_path.startswith("/app/")
        ):
            staging_dir = os.path.abspath(
                os.path.join(settings.storage_dir, "..", "sandbox_inputs")
            ).replace("\\", "/")
            os.makedirs(staging_dir, exist_ok=True)
            staged_dataset_path = f"{staging_dir}/staged_{run_id}.parquet"
            shutil.copy2(abs_path, staged_dataset_path)
            mount_src_path = staged_dataset_path

        cmd.extend(
            [
                "--mount",
                f"type=bind,src={_to_host_path(mount_src_path)},dst=/data/dataset.parquet,readonly",
            ]
        )
        has_dataset = True

    cmd.extend([image, "python3", "-"])

    script_to_run = _prepare_script(code, has_dataset=has_dataset)

    start_time = time.perf_counter()
    proc = None
    timed_out = False

    try:
        async with semaphore:
            start_time = time.perf_counter()
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(input=script_to_run.encode("utf-8")),
                timeout=timeout,
            )
        exit_code = proc.returncode or 0
        stdout = _truncate_stream(stdout_bytes)
        stderr = _truncate_stream(stderr_bytes)
        if exit_code == OUT_OF_MEMORY_EXIT_CODE:
            stderr += (
                f"Błąd: Skrypt przekroczył limit pamięci Sandboxa ({memory}). "
                "Dla dużych zbiorów użyj `lf` zamiast `df`, np. "
                'lf.group_by("kolumna").len().collect(engine="streaming").'
            )

    except TimeoutError:
        timed_out = True
        exit_code = -1
        stdout = ""
        stderr = f"Błąd: Przekroczono limit czasu wykonania skryptu ({timeout:.1f} s)."
        logger.warning("Sandbox execution timed out for container %s", container_name)
        await _force_remove_container(container_name, proc)

    except asyncio.CancelledError:
        logger.warning("Sandbox execution cancelled; cleaning up container %s", container_name)
        await asyncio.shield(_force_remove_container(container_name, proc))
        shutil.rmtree(output_dir, ignore_errors=True)
        if staged_dataset_path and os.path.exists(staged_dataset_path):
            try:
                os.remove(staged_dataset_path)
            except OSError:
                pass
        raise

    except FileNotFoundError:
        exit_code = 127
        stdout = ""
        stderr = (
            "Błąd: Narzędzie Docker nie jest zainstalowane lub nie znajduje się w zmiennej PATH."
        )
    except Exception as e:
        exit_code = 1
        stdout = ""
        stderr = f"Nieoczekiwany błąd środowiska Sandbox: {str(e)}"
    finally:
        execution_time_ms = int((time.perf_counter() - start_time) * 1000)

    output_objects: list[dict] = []
    objects_raw = _safe_read_output_text(output_dir, "objects.json")
    if objects_raw is not None:
        try:
            parsed_objects = json.loads(objects_raw)
            if isinstance(parsed_objects, list):
                output_objects = parsed_objects
        except Exception as e:
            logger.warning("Nie udało się sparsować pliku objects.json: %s", e)

    chart_data = None
    chart_json_raw = _safe_read_output_text(output_dir, "chart.json")
    chart_html_raw = (
        None if chart_json_raw is not None else _safe_read_output_text(output_dir, "chart.html")
    )

    if chart_json_raw is not None:
        try:
            chart_data = json.loads(chart_json_raw)
        except Exception as e:
            logger.warning("Nie udało się sparsować pliku chart.json: %s", e)
    elif chart_html_raw is not None:
        chart_data = {"format": "html", "html": chart_html_raw}
        output_objects.insert(0, {"kind": "chart", "name": "chart.html", "data": chart_data})

    if chart_data is None:
        first_chart = next((o["data"] for o in output_objects if o.get("kind") == "chart"), None)
        chart_data = first_chart

    table_data = next((o["data"] for o in output_objects if o.get("kind") == "table"), None)

    shutil.rmtree(output_dir, ignore_errors=True)
    if staged_dataset_path and os.path.exists(staged_dataset_path):
        try:
            os.remove(staged_dataset_path)
        except OSError:
            pass

    return SandboxResult(
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
        timed_out=timed_out,
        execution_time_ms=execution_time_ms,
        chart_data=chart_data,
        table_data=table_data,
        output_objects=output_objects,
    )
