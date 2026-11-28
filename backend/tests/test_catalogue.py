def test_catalogue_search_and_sample_labelling(client):
    r = client.get("/api/v1/services")
    assert r.status_code == 200 and r.json["total"] == 6
    assert all(s["is_sample"] for s in r.json["items"])
    found = client.get("/api/v1/services?q=income").json["items"]
    assert "income-certificate" in [s["slug"] for s in found]
    assert client.get("/api/v1/services?q=%25").json["total"] == 0
    assert client.get("/api/v1/services?department=MUN").json["total"] == 2


def test_service_detail(client):
    s = client.get("/api/v1/services/income-certificate").json["service"]
    assert s["fee_amount"] is None and s["policy"]["version"] == 1
    assert client.get("/api/v1/services/nope").status_code == 404


def test_health_ready_and_swagger(client):
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/v1/ready").status_code == 200
    paths = client.get("/api/docs/apispec.json").json["paths"]
    assert "/api/v1/auth/login" in paths
