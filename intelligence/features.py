"""Feature engineering: per-window and per-instance features."""
import numpy as np
import pandas as pd


def window_features(df: pd.DataFrame, window: str = "1min") -> pd.DataFrame:
    d = df.set_index("timestamp").sort_index()
    g = d.resample(window)
    f = pd.DataFrame({
        "n_lines": g.size(),
        "n_warning": g["level"].apply(lambda s: (s != "INFO").sum()),
        "n_instances": g["instance_id"].nunique(),
        "n_pids": g["pid"].nunique(),
        "n_req_ids": g["req_id"].nunique(),
    })
    h = d[d.is_http].resample(window)
    f["n_http"] = h.size()
    f["n_http_4xx"] = h["status"].apply(lambda s: ((s >= 400) & (s < 500)).sum())
    f["n_http_5xx"] = h["status"].apply(lambda s: (s >= 500).sum())
    f["http_err_rate"] = (f["n_http_4xx"] + f["n_http_5xx"]) / f["n_http"].replace(0, np.nan)
    f["resp_time_mean"] = h["resp_time"].mean()
    f["resp_time_p95"] = h["resp_time"].quantile(0.95)
    f["resp_time_max"] = h["resp_time"].max()
    f["resp_len_mean"] = h["resp_len"].mean()
    f["spawn_s_mean"] = d.resample(window)["spawn_s"].mean()

    # template-count vector (event-count matrix, per window) for ML
    top = df.template_id.value_counts().index[:30]
    tc = (d[d.template_id.isin(top)]
          .groupby([pd.Grouper(freq=window), "template_id"]).size()
          .unstack(fill_value=0).reindex(f.index, fill_value=0))
    tc.columns = [f"tpl_{c}" for c in tc.columns]
    # event-type counts
    et = (d.groupby([pd.Grouper(freq=window), "event_type"]).size()
          .unstack(fill_value=0).reindex(f.index, fill_value=0))
    et.columns = [f"ev_{c}" for c in et.columns]
    f = f.join(et).join(tc)

    # level of entropy of event distribution (diversity)
    ev = et.values.astype(float)
    pr = ev / np.where(ev.sum(1, keepdims=True) == 0, 1, ev.sum(1, keepdims=True))
    with np.errstate(divide="ignore", invalid="ignore"):
        f["event_entropy"] = -np.nansum(np.where(pr > 0, pr * np.log2(pr), 0), axis=1)

    # temporal / rolling features
    f["hour"] = f.index.hour
    f["minute_of_day"] = f.index.hour * 60 + f.index.minute
    f["n_lines_roll3"] = f["n_lines"].rolling(3, min_periods=1).mean()
    f["n_lines_diff"] = f["n_lines"].diff().fillna(0)
    sd = f["n_lines"].std(ddof=0)
    f["n_lines_z"] = (f["n_lines"] - f["n_lines"].mean()) / sd if sd > 0 else 0.0
    return f.reset_index().rename(columns={"timestamp": "window_start"})


LIFECYCLE_ORDER = ["claim_attempt", "claim_success", "creating_image", "vm_started", "spawned_ok",
                   "spawn_done", "vm_paused", "vm_resumed", "vm_stopped", "terminate",
                   "destroyed_ok", "delete_files", "took_destroy", "took_dealloc"]


def instance_features(df: pd.DataFrame) -> pd.DataFrame:
    d = df[df.instance_id.notna()].sort_values(["timestamp", "line_no"])
    rows = []
    for iid, g in d.groupby("instance_id"):
        ev = set(g.event_type)
        t0, t1 = g.timestamp.min(), g.timestamp.max()
        first = lambda e: g.loc[g.event_type == e, "timestamp"].min()  # noqa: E731
        row = {
            "instance_id": iid,
            "n_events": len(g),
            "first_seen": t0, "last_seen": t1,
            "duration_s": (t1 - t0).total_seconds(),
            "n_distinct_events": g.event_type.nunique(),
            "n_warnings": int((g.level != "INFO").sum()),
            "n_req_ids": g.req_id.nunique(),
            "spawn_s": g.spawn_s.max(),
            "dealloc_s": g.dealloc_s.max(),
            "destroy_s": g.destroy_s.max(),
            "build_s": g.build_s.max(),
            "has_start": "vm_started" in ev or "spawned_ok" in ev,
            "has_terminate": "terminate" in ev or "destroyed_ok" in ev,
            "has_cleanup": "delete_files" in ev,
            "sequence": ">".join(g.event_type.tolist()),
        }
        s, e = first("vm_started"), first("terminate")
        row["uptime_s"] = (e - s).total_seconds() if pd.notna(s) and pd.notna(e) else np.nan
        row["complete_lifecycle"] = bool(row["has_start"] and row["has_terminate"] and row["has_cleanup"])
        rows.append(row)
    return pd.DataFrame(rows)

