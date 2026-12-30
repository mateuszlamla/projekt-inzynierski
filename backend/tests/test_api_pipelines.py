def graph(*nodes):
    return {"version": 1, "nodes": list(nodes), "edges": [], "view": {"zoom": 1}}


def node(node_id, file_id, **data):
    return {"id": node_id, "data": {"fileId": file_id, **data}}


def transform(client, operation, sources, **extra):
    res = client.post(
        "/data/pipeline/transform",
        json={"operation": operation, "source_ids": sources, **extra},
    )
    assert res.status_code == 200, res.text
    return res.json()


def above(value):
    return {"type": "filter", "params": {"column": "sprzedaz", "operator": "gt", "value": value}}


def test_save_list_load_update_delete(client):
    saved = client.post(
        "/api/pipelines", json={"name": " Sprzedaż ", "graph": graph(node("n1", "a.csv"))}
    ).json()["pipeline"]
    assert saved["name"] == "Sprzedaż"

    listed = client.get("/api/pipelines").json()["pipelines"]
    assert [p["id"] for p in listed] == [saved["id"]]
    assert "graph" not in listed[0]

    loaded = client.get(f"/api/pipelines/{saved['id']}").json()["pipeline"]
    assert loaded["graph"] == graph(node("n1", "a.csv"))

    updated = client.put(
        f"/api/pipelines/{saved['id']}", json={"name": "Nowa nazwa", "graph": graph()}
    ).json()["pipeline"]
    assert updated["name"] == "Nowa nazwa"
    assert updated["graph"]["nodes"] == []

    assert client.delete(f"/api/pipelines/{saved['id']}").status_code == 200
    assert client.get(f"/api/pipelines/{saved['id']}").status_code == 404


def test_missing_pipeline_and_blank_name(client):
    body = {"name": "x", "graph": graph()}
    assert client.put("/api/pipelines/brak", json=body).status_code == 404
    assert client.delete("/api/pipelines/brak").status_code == 404
    assert client.post("/api/pipelines", json={**body, "name": "   "}).status_code == 422


def test_unsaved_result_is_overwritten(client, upload):
    source = upload()["file_id"]
    first = transform(client, above(50), [source])
    again = transform(client, above(150), [source], target_id=first["file_id"])

    assert again["file_id"] == first["file_id"]
    assert again["replaced"] == {}


def test_saved_results_stay_and_canvas_gets_copies(client, upload, registry):
    source = upload()["file_id"]
    parent = transform(client, above(50), [source])["file_id"]
    child = transform(client, {"type": "drop_duplicates", "params": {}}, [parent])["file_id"]
    # Zapisany tylko węzeł potomny: chroni też zbiór, z którego powstał
    client.post(
        "/api/pipelines",
        json={"name": "A", "graph": graph(node("n2", child, inputs=[parent]))},
    )

    changed = transform(client, above(150), [source], target_id=parent, canvas_ids=[child, parent])

    assert changed["file_id"] != parent
    assert changed["rows_count"] == 2
    assert set(changed["replaced"]) == {parent, child}
    assert registry.get(changed["replaced"][child]).rows_count == 2
    assert registry.get(parent).rows_count == 3
    assert registry.get(child).rows_count == 3
