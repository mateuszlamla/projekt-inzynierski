def test_upload_returns_columns_and_types(upload):
    body = upload()

    assert body["status"] == "success"
    assert body["file_id"] == "sprzedaz.csv"
    assert body["columns"] == ["region", "produkt", "sprzedaz", "ilosc"]
    assert body["column_types"]["sprzedaz"] == "Int64"
    assert body["rows_count"] == 4


def test_upload_rejects_unsupported_format(client):
    res = client.post("/upload-csv", files={"file": ("dane.txt", b"a,b\n1,2\n", "text/plain")})

    assert res.status_code == 422
    assert ".txt" in res.json()["detail"]


def test_view_returns_requested_page(client, upload):
    upload()
    body = client.get(
        "/data/view", params={"file_id": "sprzedaz.csv", "offset": 1, "limit": 2}
    ).json()

    assert body["total_rows"] == 4
    assert [row["region"] for row in body["data"]] == ["Warszawa", "Kraków"]


def test_profile_counts_nulls(client, upload):
    upload()
    body = client.get("/data/profile", params={"file_id": "sprzedaz.csv"}).json()

    assert body["sprzedaz"]["null_count"] == 1
    assert body["region"]["unique_count"] == 3


def test_pipeline_step_add_and_undo(client, upload):
    upload()
    added = client.post(
        "/data/pipeline/add",
        json={
            "file_id": "sprzedaz.csv",
            "step_type": "drop_nulls",
            "params": {"columns": ["sprzedaz"]},
        },
    ).json()

    assert added["total_rows"] == 3
    assert [s["type"] for s in added["steps"]] == ["drop_nulls"]

    undone = client.post("/data/pipeline/undo", params={"file_id": "sprzedaz.csv"}).json()

    assert undone["total_rows"] == 4
    assert undone["steps"] == []


def test_unknown_file_returns_404(client):
    responses = [
        client.get("/data/view", params={"file_id": "brak.csv"}),
        client.get("/data/profile", params={"file_id": "brak.csv"}),
        client.post(
            "/data/pipeline/add",
            json={"file_id": "brak.csv", "step_type": "drop_nulls", "params": {}},
        ),
        client.post("/data/pipeline/undo", params={"file_id": "brak.csv"}),
    ]

    for res in responses:
        assert res.status_code == 404
        assert "brak.csv" in res.json()["detail"]


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_upload_options_and_warnings(client):
    content = "miasto;x\nŁódź;1,5\n".encode("cp1250")

    body = client.post(
        "/upload-csv",
        files={"file": ("excel.csv", content, "text/csv")},
        data={"separator": "semicolon", "encoding": "cp1250"},
    ).json()

    assert body["file_name"] == "excel.csv"
    assert body["column_types"] == {"miasto": "String", "x": "Float64"}
    assert body["warnings"] == []


def test_invalid_step_returns_422_and_keeps_preview(client, upload):
    upload()
    request = {
        "file_id": "sprzedaz.csv",
        "step_type": "filter",
        "params": {"column": "sprzedaz", "operator": "gt", "value": "abc"},
    }

    res = client.post("/data/pipeline/add", json=request)
    view = client.get("/data/view", params={"file_id": "sprzedaz.csv"})

    assert res.status_code == 422
    assert "sprzedaz" in res.json()["detail"]
    assert view.status_code == 200
    assert view.json()["steps"] == []


def test_api_transform_code_and_step_editing(client, upload):
    upload()

    body = client.post(
        "/data/pipeline/transform",
        json={
            "operation": {
                "type": "filter",
                "params": {"column": "sprzedaz", "operator": "gt", "value": "150"},
            },
            "source_ids": ["sprzedaz.csv"],
        },
    ).json()
    assert body["rows_count"] == 2
    assert "lf.filter" in client.get("/data/pipeline/code", params=body).json()["code"]

    added = client.post(
        "/data/pipeline/add",
        json={"file_id": "sprzedaz.csv", "step_type": "drop_nulls", "params": {}},
    ).json()
    step_id = added["steps"][0]["step_id"]
    removed = client.delete(
        f"/data/pipeline/steps/{step_id}", params={"file_id": "sprzedaz.csv"}
    ).json()

    assert removed["steps"] == []
    assert removed["total_rows"] == 4


def test_view_pages_through_whole_dataset(client, upload):
    upload()

    page = client.get("/data/view", params={"file_id": "sprzedaz.csv", "offset": 3, "limit": 2})

    assert page.json()["total_rows"] == 4
    assert len(page.json()["data"]) == 1
    assert client.get("/data/view", params={"file_id": "x", "offset": -1}).status_code == 422


def test_view_and_profile_survive_nan_and_infinity(client, upload):
    upload(file_name="dziwne.csv", content=b"x\n1.5\nNaN\ninf\n")
    params = {"file_id": "dziwne.csv"}

    view = client.get("/data/view", params=params)
    profile = client.get("/data/profile", params=params)

    assert [row["x"] for row in view.json()["data"]] == [1.5, "nan", "inf"]
    assert profile.status_code == 200


def test_view_keeps_huge_integers_exact(client, upload):
    upload(file_name="id.csv", content=b"id\n9007199254740993\n5\n")

    view = client.get("/data/view", params={"file_id": "id.csv"}).json()

    assert [row["id"] for row in view["data"]] == ["9007199254740993", 5]
