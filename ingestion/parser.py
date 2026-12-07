"""Parse raw Nova log lines into a structured DataFrame."""
from pathlib import Path

import pandas as pd

from ingestion.normalizer import classify_event, make_template, url_norm
from ingestion.patterns import (BUILD_RE, CTX_RE, DEALLOC_RE, DESTROY_RE, HTTP_RE, INSTANCE_RE,
                                LINE_RE, SPAWN_RE, SRC_RE)


def parse_file(path: Path) -> pd.DataFrame:
    rows, bad, i = [], [], 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for i, line in enumerate(fh, 1):
            line = line.rstrip("\n")
            if not line.strip():
                continue
            m = LINE_RE.match(line)
            if not m:
                bad.append((i, line))
                continue
            d = m.groupdict()
            d["line_no"] = i
            rows.append(d)
    df = pd.DataFrame(rows)
    df.attrs["unparsed"] = bad
    df.attrs["total_lines"] = i

    # timestamp
    df["timestamp"] = pd.to_datetime(df["date"] + " " + df["time"], errors="coerce")

    # source file -> service / rotation
    src = df["source_file"].str.extract(SRC_RE)
    df["service"] = src["service"]
    df["rotation"] = pd.to_numeric(src["rot"], errors="coerce")

    # context -> req_id / user / tenant (context '-' means no request)
    ctx = df["context"].str.extract(CTX_RE)
    df["req_id"] = ctx["req_id"]
    df["user_id"] = ctx["user_id"].where(ctx["user_id"] != "-")
    df["tenant_id"] = ctx["tenant_id"].where(ctx["tenant_id"] != "-")

    # instance id
    inst = df["message"].str.extract(INSTANCE_RE)
    df["instance_id"] = inst["instance_id"]
    df["body"] = df["message"].str.replace(INSTANCE_RE, "", regex=True)

    # HTTP fields
    http = df["body"].str.extract(HTTP_RE)
    for c in ("method", "path", "proto"):
        df[c] = http[c]
    df["client_ip"] = http["client_ip"].str.strip()
    df["status"] = pd.to_numeric(http["status"], errors="coerce")
    df["resp_len"] = pd.to_numeric(http["resp_len"], errors="coerce")
    df["resp_time"] = pd.to_numeric(http["resp_time"], errors="coerce")
    df["is_http"] = http["method"].notna()
    # normalized path (ids masked) and API resource
    df["path_norm"] = df["path"].map(lambda p: url_norm(p) if isinstance(p, str) else None)

    # numeric payloads
    for name, rx in (("spawn_s", SPAWN_RE), ("dealloc_s", DEALLOC_RE),
                     ("destroy_s", DESTROY_RE), ("build_s", BUILD_RE)):
        df[name] = pd.to_numeric(df["body"].str.extract(rx)["v"], errors="coerce")

    # normalization
    df["template"] = df["body"].map(make_template)
    # HTTP lines: template = METHOD normalized-URL status (keeps endpoint + outcome, drops ids/timings)
    hm = df["is_http"]
    df.loc[hm, "template"] = (df.loc[hm, "method"] + " " + df.loc[hm, "path_norm"] + " "
                              + df.loc[hm, "status"].astype(int).astype(str))
    df.loc[df.body.str.startswith("Running instance usage audit"), "template"] = \
        "Running instance usage audit for host <HOST> from <TS> to <TS>. <NUM> instances."
    df["template_id"] = pd.factorize(df["template"])[0]
    df["event_type"] = [classify_event(c, b) for c, b in zip(df["component"], df["body"])]
    df["is_error"] = df["level"].isin(["WARNING", "ERROR", "CRITICAL"]) | (df["status"] >= 400)
    df["is_server_error"] = df["status"] >= 500

    cols = ["line_no", "source_file", "service", "rotation", "timestamp", "pid", "level",
            "component", "req_id", "user_id", "tenant_id", "instance_id", "event_type",
            "is_http", "method", "path", "path_norm", "client_ip", "status", "resp_len",
            "resp_time", "spawn_s", "dealloc_s", "destroy_s", "build_s", "template_id",
            "template", "is_error", "is_server_error", "message"]
    out = df[cols].copy()
    out["pid"] = out["pid"].astype(int)
    out.attrs.update(df.attrs)
    return out

