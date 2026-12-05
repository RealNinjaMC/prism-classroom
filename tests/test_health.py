def test_health_reports_engines(client):
    body = client.get("/api/health").json()

    assert body["status"] == "ok"
    assert body["asr_model"] == "small.en"
    assert body["summary_mode"] == "basic"
    assert body["translation"] is False
