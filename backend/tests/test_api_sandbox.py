import os

from app.config import get_settings


def test_sandbox_run_endpoint_simple_script(client):
    res = client.post(
        "/api/sandbox/run",
        json={"code": "print('Test z endpointu API!')"},
    )
    assert res.status_code == 200
    body = res.json()
    assert "Test z endpointu API!" in body["stdout"]
    assert body["stderr"] == ""
    assert body["exit_code"] == 0
    assert body["execution_time_ms"] >= 0


def test_sandbox_run_endpoint_with_uploaded_dataset(client, upload):
    csv_data = b"kol1,kol2\n10,20\n30,40\n"
    upload(csv_data, "test_api_data.csv")

    res = client.post(
        "/api/sandbox/run",
        json={
            "code": "print(df.shape)\nprint(df['kol1'].sum())",
            "file_id": "test_api_data.csv",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert "(2, 2)" in body["stdout"]
    assert "40" in body["stdout"]
    assert body["exit_code"] == 0


def test_sandbox_run_endpoint_returns_chart_data(client):
    code = (
        "import plotly.graph_objects as go\n"
        "fig = go.Figure(data=[go.Bar(x=['X', 'Y'], y=[100, 200])])\n"
        "print('Wykres gotowy')"
    )
    res = client.post(
        "/api/sandbox/run",
        json={"code": code},
    )
    assert res.status_code == 200
    body = res.json()
    assert "Wykres gotowy" in body["stdout"]
    assert body["chart_data"] is not None
    assert body["chart_data"]["data"][0]["type"] == "bar"


def test_sandbox_run_endpoint_not_found_file(client):
    res = client.post(
        "/api/sandbox/run",
        json={"code": "print(1)", "file_id": "nie_istnieje.csv"},
    )
    assert res.status_code == 404


def test_sandbox_run_endpoint_mounts_cleaned_pipeline_dataset(client, upload):
    csv_data = b"miasto,sprzedaz\nKrakow,100\nWarszawa,\nGdansk,300\nPoznan,50\n"
    upload(csv_data, "cleaned_test.csv")

    # 1. Drop rows with nulls (removes Warszawa)
    res_step1 = client.post(
        "/data/pipeline/add",
        json={
            "file_id": "cleaned_test.csv",
            "step_type": "drop_nulls",
            "params": {"columns": ["sprzedaz"]},
        },
    )
    assert res_step1.status_code == 200

    # 2. Filter sprzedaz > 80 (removes Poznan=50, leaves Krakow=100 and Gdansk=300)
    res_step2 = client.post(
        "/data/pipeline/add",
        json={
            "file_id": "cleaned_test.csv",
            "step_type": "filter",
            "params": {"column": "sprzedaz", "operator": "gt", "value": 80},
        },
    )
    assert res_step2.status_code == 200

    res = client.post(
        "/api/sandbox/run",
        json={
            "code": "print(df.shape)\nprint(int(df['sprzedaz'].sum()))",
            "file_id": "cleaned_test.csv",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["exit_code"] == 0
    assert "(2, 2)" in body["stdout"]
    assert "400" in body["stdout"]

    # 3. Undo last filter step -> Poznan=50 comes back (3 rows, sum=450)
    res_undo = client.post("/data/pipeline/undo", params={"file_id": "cleaned_test.csv"})
    assert res_undo.status_code == 200

    res_after_undo = client.post(
        "/api/sandbox/run",
        json={
            "code": "print(df.shape)\nprint(int(df['sprzedaz'].sum()))",
            "file_id": "cleaned_test.csv",
        },
    )
    assert res_after_undo.status_code == 200
    body_undo = res_after_undo.json()
    assert "(3, 2)" in body_undo["stdout"]
    assert "450" in body_undo["stdout"]


def test_sandbox_cleans_up_temp_parquet_on_script_error(client, upload):
    csv_data = b"x,y\n1,10\n2,\n3,30\n"
    upload(csv_data, "cleanup_test.csv")

    client.post(
        "/data/pipeline/add",
        json={
            "file_id": "cleanup_test.csv",
            "step_type": "drop_nulls",
            "params": {"columns": ["y"]},
        },
    )

    staging_dir = os.path.abspath(os.path.join(get_settings().storage_dir, "..", "sandbox_inputs"))
    before_files = set(os.listdir(staging_dir)) if os.path.exists(staging_dir) else set()

    res = client.post(
        "/api/sandbox/run",
        json={
            "code": "raise RuntimeError('Celowy blad skryptu')",
            "file_id": "cleanup_test.csv",
        },
    )
    assert res.status_code == 200
    assert res.json()["exit_code"] != 0

    after_files = set(os.listdir(staging_dir)) if os.path.exists(staging_dir) else set()
    leaked = [f for f in (after_files - before_files) if f.startswith("cleaned_")]
    assert leaked == []


def test_sandbox_rejects_empty_or_oversized_code_payload(client):
    empty_res = client.post("/api/sandbox/run", json={"code": ""})
    assert empty_res.status_code == 422

    huge_res = client.post("/api/sandbox/run", json={"code": "x = 1\n" * 20_000})
    assert huge_res.status_code == 422
