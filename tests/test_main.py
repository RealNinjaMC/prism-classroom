import prism.__main__ as cli


def test_main_parses_flags(monkeypatch, tmp_path, engines, capsys):
    seen = {}
    monkeypatch.setenv("PRISM_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cli, "lan_addresses", lambda: ["192.168.1.20"])

    def fake_build(settings, summaries_enabled):
        seen["settings"], seen["summaries"] = settings, summaries_enabled
        return engines

    monkeypatch.setattr(cli, "build_engines", fake_build)
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **kw: seen.update(kw))

    assert cli.main(["--port", "9001", "--asr-model", "base.en", "--no-summary"]) == 0

    assert seen["port"] == 9001
    assert seen["settings"].asr_model == "base.en"
    assert seen["summaries"] is False
    banner = capsys.readouterr().out
    assert "http://localhost:9001" in banner
    assert "http://192.168.1.20:9001/s" in banner
