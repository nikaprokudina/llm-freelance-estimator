def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_metrics_exposed(client):
    r = client.get("/metrics")
    assert r.status_code == 200
    body = r.content.decode("utf-8", errors="replace")
    # instrumentator + prometheus_client default registry
    assert len(body) > 50
    assert "http" in body or "python" in body or "process_" in body or "presale_" in body
