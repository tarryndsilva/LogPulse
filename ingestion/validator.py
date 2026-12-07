"""Data quality validation for parsed logs."""
import ipaddress
import uuid

import pandas as pd


def _valid_uuid(s):
    try:
        uuid.UUID(s)
        return True
    except Exception:
        return False


def _valid_ips(s):
    try:
        return all(ipaddress.ip_address(x.strip()) for x in s.split(","))
    except Exception:
        return False


def validate(df: pd.DataFrame, inst: pd.DataFrame) -> dict:
    checks, issues = [], []

    def add(name, passed, detail, severity="error"):
        checks.append({"check": name, "passed": bool(passed), "detail": detail, "severity": severity})

    total = df.attrs.get("total_lines", len(df))
    unparsed = len(df.attrs.get("unparsed", []))
    rate = len(df) / max(total, 1)
    add("parse_rate>=99%", rate >= 0.99, f"{len(df)}/{total} parsed ({rate:.2%}); unparsed={unparsed}")

    req = ["timestamp", "pid", "level", "component", "service", "message", "template"]
    nulls = df[req].isna().sum()
    add("required_fields_non_null", nulls.sum() == 0, nulls[nulls > 0].to_dict() or "none")

    add("timestamp_range_sane", df.timestamp.between("2000-01-01", "2030-01-01").all(),
        f"{df.timestamp.min()} -> {df.timestamp.max()}")

    dup_full = df.duplicated(subset=["source_file", "timestamp", "pid", "component", "message"]).sum()
    add("no_exact_duplicates", dup_full == 0, f"{dup_full} duplicate rows", "warning")

    # ordering: within each source file timestamps should be non-decreasing
    for sf, g in df.sort_values("line_no").groupby("source_file"):
        back = (g.timestamp.diff().dt.total_seconds() < 0).sum()
        add(f"timestamps_monotonic[{sf}]", back == 0, f"{back} backwards steps", "warning")
    # globally (cross-file interleaving)
    gback = (df.sort_values("line_no").timestamp.diff().dt.total_seconds() < 0).sum()
    add("timestamps_monotonic_global", gback == 0,
        f"{gback} backwards steps in original line order across files",
        "warning")

    known_lvl = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
    add("levels_known", df.level.isin(known_lvl).all(), df.level.unique().tolist())

    # ids
    bad_req = df.req_id.dropna().map(_valid_uuid).eq(False).sum()
    add("req_id_valid_uuid", bad_req == 0, f"{bad_req} invalid")
    bad_inst = df.instance_id.dropna().map(_valid_uuid).eq(False).sum()
    add("instance_id_valid_uuid", bad_inst == 0, f"{bad_inst} invalid")
    no_req = df.req_id.isna().sum()
    add("req_id_coverage", True, f"{no_req} lines without req_id (context '-', e.g. metadata server / spawn callbacks)", "info")

    h = df[df.is_http]
    bad_ip = h.client_ip.map(_valid_ips).eq(False).sum()
    add("client_ip_valid", bad_ip == 0, f"{bad_ip} invalid of {len(h)}")
    add("http_status_range", h.status.between(100, 599).all(), f"min={h.status.min()} max={h.status.max()}")
    add("http_resp_time_non_negative", (h.resp_time >= 0).all(),
        f"min={h.resp_time.min()} max={h.resp_time.max()}")
    add("http_resp_len_non_negative", (h.resp_len >= 0).all(), f"min={h.resp_len.min()}")
    add("http_fields_complete", h[["method", "path", "status", "resp_len", "resp_time"]].notna().all().all(),
        "all HTTP rows have method/path/status/len/time")
    # outlier detection on response time (IQR)
    q1, q3 = h.resp_time.quantile([.25, .75])
    hi = q3 + 3 * (q3 - q1)
    add("resp_time_outliers", (h.resp_time > hi).sum() == 0,
        f"{(h.resp_time > hi).sum()} requests > {hi:.3f}s (Q3+3*IQR); max={h.resp_time.max():.3f}", "info")

    # lifecycle completeness
    n_inst = len(inst)
    inc = inst[~inst.complete_lifecycle]
    add("instance_lifecycles_complete", len(inc) == 0,
        f"{len(inc)}/{n_inst} instances have incomplete lifecycle in this sample "
        "(expected for a 2k slice: instances created before/deleted after the window)", "info")
    neg = (inst.duration_s < 0).sum()
    add("instance_duration_non_negative", neg == 0, f"{neg} negative")

    # label availability
    add("anomaly_labels_present", False,
        "no ground-truth labels in this sample; supervised training/eval needs the LogHub anomaly_label.csv "
        "or labels you derive yourself", "warning")

    # skew
    top_share = df.template.value_counts(normalize=True).iloc[0]
    add("template_skew", top_share < 0.5, f"top template = {top_share:.1%} of lines (polling dominated)", "info")

    failed = [c for c in checks if not c["passed"] and c["severity"] == "error"]
    warn = [c for c in checks if not c["passed"] and c["severity"] == "warning"]
    return {"summary": {"checks": len(checks), "failed_errors": len(failed), "warnings": len(warn),
                        "parse_rate": rate},
            "checks": checks}


def render_quality(rep: dict) -> str:
    s = rep["summary"]
    out = ["=== DATA QUALITY REPORT ===",
           f"checks={s['checks']}  errors={s['failed_errors']}  warnings={s['warnings']}  "
           f"parse_rate={s['parse_rate']:.2%}", ""]
    for c in rep["checks"]:
        mark = "PASS" if c["passed"] else {"error": "FAIL", "warning": "WARN", "info": "NOTE"}[c["severity"]]
        out.append(f"[{mark}] {c['check']}: {c['detail']}")
    return "\n".join(out)

