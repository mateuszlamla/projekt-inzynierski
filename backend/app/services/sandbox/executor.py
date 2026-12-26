import ast
import asyncio
import json
import logging
import os
import shutil
import socket
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from functools import lru_cache

from app.config import get_settings

logger = logging.getLogger(__name__)

# 128 + SIGKILL: tak kończy się kontener ubity po przekroczeniu limitu pamięci
OUT_OF_MEMORY_EXIT_CODE = 137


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
) -> SandboxResult:
    """
    Uruchamia kod w izolowanym kontenerze Docker i przechwytuje stdout, stderr oraz wykresy.
    """
    settings = get_settings()
    timeout = timeout if timeout is not None else settings.sandbox_timeout_seconds
    memory = memory_limit or settings.sandbox_memory_limit
    cpus = cpu_limit or settings.sandbox_cpu_limit
    image = settings.sandbox_image

    run_id = uuid.uuid4().hex[:12]
    container_name = f"sandbox_run_{run_id}"

    # Tymczasowy katalog na pliki wyjściowe (wykresy/dane ze skryptu)
    output_dir = os.path.abspath(
        os.path.join(settings.storage_dir, "..", "sandbox_runs", run_id)
    ).replace("\\", "/")
    os.makedirs(output_dir, exist_ok=True)
    try:
        os.chmod(output_dir, 0o777)
    except Exception:
        pass

    cmd = [
        "docker",
        "run",
        "--name",
        container_name,
        "--rm",
        "-i",
        f"--memory={memory}",
        f"--cpus={cpus}",
        "--network",
        "none",
        "--env",
        "MPLBACKEND=Agg",
        "--tmpfs",
        "/tmp:rw,size=256m",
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
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")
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

        if proc:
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
        except Exception as e:
            logger.error("Nie udało się wymusić usunięcia kontenera %s: %s", container_name, e)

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
    objects_json_path = os.path.join(output_dir, "objects.json")
    if os.path.exists(objects_json_path):
        try:
            with open(objects_json_path, encoding="utf-8") as f:
                output_objects = json.load(f)
        except Exception as e:
            logger.warning("Nie udało się sparsować pliku objects.json: %s", e)

    chart_data = None
    chart_json_path = os.path.join(output_dir, "chart.json")
    chart_html_path = os.path.join(output_dir, "chart.html")

    if os.path.exists(chart_json_path):
        try:
            with open(chart_json_path, encoding="utf-8") as f:
                chart_data = json.load(f)
        except Exception as e:
            logger.warning("Nie udało się sparsować pliku chart.json: %s", e)
    elif os.path.exists(chart_html_path):
        try:
            with open(chart_html_path, encoding="utf-8") as f:
                chart_data = {"format": "html", "html": f.read()}
                output_objects.insert(
                    0, {"kind": "chart", "name": "chart.html", "data": chart_data}
                )
        except Exception as e:
            logger.warning("Nie udało się odczytać pliku chart.html: %s", e)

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
