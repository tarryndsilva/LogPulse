import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.normalizer import make_template, url_norm  # noqa: E402
from ingestion.parser import parse_file  # noqa: E402
from ingestion.validator import validate  # noqa: E402
from intelligence.features import instance_features, window_features  # noqa: E402

API = ('nova-api.log.1.2017-05-16_13:53:08 2017-05-16 00:00:00.008 25746 INFO '
       'nova.osapi_compute.wsgi.server [req-38101a0b-2096-447d-96ea-a692162415ae '
       '113d3a99c3da401fbd62cc2caa5b96d2 54fadb412c4e40cdbaed9335e4c35a9e - - -] '
       '10.11.10.1 "GET /v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/detail HTTP/1.1" '
       'status: 200 len: 1893 time: 0.2477829\n')
CMP = ('nova-compute.log.1.2017-05-16_13:55:31 2017-05-16 00:00:10.302 2931 INFO '
       'nova.virt.libvirt.driver [-] [instance: b9000564-fe1a-409b-b8cc-1e88b294cd1d] '
       'Instance spawned successfully.\n')


def _log(tmp_path):
    p = tmp_path / "t.log"
    p.write_text(API + CMP + "garbage line\n")
    return p


def test_parse_http_and_instance(tmp_path):
    df = parse_file(_log(tmp_path))
    assert len(df) == 2 and len(df.attrs["unparsed"]) == 1
    h = df[df.is_http].iloc[0]
    assert h.status == 200 and h.resp_len == 1893 and h.method == "GET"
    assert df[df.instance_id.notna()].iloc[0].instance_id == "b9000564-fe1a-409b-b8cc-1e88b294cd1d"


def test_templates():
    assert url_norm("/v2/54fadb412c4e40cdbaed9335e4c35a9e/servers/detail") == "/v2/<TENANT>/servers/detail"
    assert make_template("Took 19.37 seconds to spawn") == "Took <NUM> seconds to spawn"


def test_features_and_validation(tmp_path):
    df = parse_file(_log(tmp_path)).sort_values(["timestamp", "line_no"])
    inst = instance_features(df)
    assert len(inst) == 1
    assert len(window_features(df, "1min")) >= 1
    rep = validate(df, inst)
    assert rep["summary"]["failed_errors"] == 0 or rep["summary"]["parse_rate"] < 1
