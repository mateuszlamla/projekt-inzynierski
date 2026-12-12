from app.schemas.dashboards import DashboardCreateRequest
from app.services.dashboards.store import DashboardStore


def test_dashboard_crud_lifecycle(client):
    # 1. Tworzenie dashboardu z kafelkiem wykresu i układem siatki
    create_res = client.post(
        "/api/dashboards",
        json={
            "name": "Sprzedaż Q4",
            "description": "Główny widok operacyjny",
            "file_id": "sprzedaz.csv",
            "layout": [{"i": "tile_1", "x": 0, "y": 0, "w": 6, "h": 4}],
            "tiles": [
                {
                    "id": "tile_1",
                    "type": "chart",
                    "title": "Przychód wg regionu",
                    "file_id": "sprzedaz.csv",
                    "config": {"chartType": "bar", "xAxis": "region", "yAxis": "sprzedaz"},
                }
            ],
        },
    )
    assert create_res.status_code == 200
    created = create_res.json()["dashboard"]
    dash_id = created["id"]
    assert created["name"] == "Sprzedaż Q4"
    assert len(created["tiles"]) == 1
    assert created["layout"][0]["w"] == 6

    # 2. Lista dashboardów
    list_res = client.get("/api/dashboards")
    assert list_res.status_code == 200
    assert len(list_res.json()["dashboards"]) == 1

    # 3. Odczyt pojedynczego dashboardu
    get_res = client.get(f"/api/dashboards/{dash_id}")
    assert get_res.status_code == 200
    assert get_res.json()["dashboard"]["tiles"][0]["config"]["chartType"] == "bar"

    # 4. Częściowa aktualizacja (PUT) — zmiana układu i dodanie filtra globalnego
    put_res = client.put(
        f"/api/dashboards/{dash_id}",
        json={
            "name": "Sprzedaż Q4 — Zaktualizowany",
            "layout": [{"i": "tile_1", "x": 0, "y": 0, "w": 12, "h": 5}],
            "global_filters": [{"column": "region", "operator": "eq", "value": "Kraków"}],
        },
    )
    assert put_res.status_code == 200
    updated = put_res.json()["dashboard"]
    assert updated["name"] == "Sprzedaż Q4 — Zaktualizowany"
    assert updated["layout"][0]["w"] == 12
    assert len(updated["tiles"]) == 1
    assert updated["global_filters"][0]["value"] == "Kraków"

    # 5. Usunięcie i weryfikacja 404
    del_res = client.delete(f"/api/dashboards/{dash_id}")
    assert del_res.status_code == 200

    missing_res = client.get(f"/api/dashboards/{dash_id}")
    assert missing_res.status_code == 404


def test_saved_charts_crud_lifecycle(client):
    create_res = client.post(
        "/api/charts",
        json={
            "name": "Top modele Toyoty",
            "file_id": "toyota.csv",
            "spec": {"chartType": "bar", "xAxis": "model", "yAxis": "price"},
        },
    )
    assert create_res.status_code == 200
    chart = create_res.json()["chart"]
    chart_id = chart["id"]

    list_res = client.get("/api/charts")
    assert list_res.status_code == 200
    assert len(list_res.json()["charts"]) == 1

    put_res = client.put(
        f"/api/charts/{chart_id}",
        json={"name": "Średnia cena Toyoty", "spec": {"chartType": "line"}},
    )
    assert put_res.status_code == 200
    assert put_res.json()["chart"]["name"] == "Średnia cena Toyoty"
    assert put_res.json()["chart"]["spec"]["chartType"] == "line"

    del_res = client.delete(f"/api/charts/{chart_id}")
    assert del_res.status_code == 200
    assert client.get(f"/api/charts/{chart_id}").status_code == 404


def test_sqlite_persistence_survives_store_reinitialization(tmp_path):
    db_file = str(tmp_path / "persistent.db")

    store_first = DashboardStore(db_file)
    saved = store_first.save_dashboard(
        DashboardCreateRequest(
            name="Trwały Dashboard",
            layout=[{"i": "k1", "x": 2, "y": 0, "w": 4, "h": 3}],
            tiles=[{"id": "k1", "type": "kpi", "title": "Suma sprzedaży"}],
        )
    )

    # Symulacja pełnego restartu procesu backendu otwierającego ten sam plik SQLite
    store_restarted = DashboardStore(db_file)
    reloaded = store_restarted.get_dashboard(saved["id"])

    assert reloaded["name"] == "Trwały Dashboard"
    assert reloaded["tiles"][0]["type"] == "kpi"
    assert reloaded["layout"][0]["x"] == 2


def test_dashboard_validation_and_missing_resources(client):
    empty_name = client.post("/api/dashboards", json={"name": ""})
    assert empty_name.status_code == 422

    bad_tile_type = client.post(
        "/api/dashboards",
        json={
            "name": "Test",
            "tiles": [{"id": "t1", "type": "unknown_type"}],
        },
    )
    assert bad_tile_type.status_code == 422

    assert client.delete("/api/dashboards/nie_istnieje").status_code == 404
    assert client.delete("/api/charts/nie_istnieje").status_code == 404
