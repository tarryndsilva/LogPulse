"""Dataset exploration summary."""
import pandas as pd


def explore(df: pd.DataFrame) -> str:
    L = []
    p = L.append
    p("=== DATASET EXPLORATION ===")
    p(f"Lines parsed: {len(df)}   unparsed: {len(df.attrs.get('unparsed', []))}")
    p(f"Time span: {df.timestamp.min()} -> {df.timestamp.max()}  "
      f"({(df.timestamp.max() - df.timestamp.min())})")
    p("\n-- By service --\n" + df.service.value_counts().to_string())
    p("\n-- By level --\n" + df.level.value_counts().to_string())
    p("\n-- By component --\n" + df.component.value_counts().to_string())
    p("\n-- By event_type --\n" + df.event_type.value_counts().to_string())
    p(f"\nUnique templates: {df.template_id.nunique()}  | unique instances: {df.instance_id.nunique()}"
      f"  | unique req_ids: {df.req_id.nunique()}  | unique pids: {df.pid.nunique()}")
    p("\n-- Top 10 templates --")
    p(df.template.value_counts().head(10).to_string())
    h = df[df.is_http]
    if len(h):
        p("\n-- HTTP summary --")
        p(f"requests: {len(h)}")
        p("status codes:\n" + h.status.astype(int).value_counts().to_string())
        p("methods:\n" + h.method.value_counts().to_string())
        p("top normalized paths:\n" + h.path_norm.value_counts().head(8).to_string())
        p("resp_time (s):\n" + h.resp_time.describe(percentiles=[.5, .9, .99]).round(4).to_string())
        p("resp_len (bytes):\n" + h.resp_len.describe().round(1).to_string())
    for col, label in (("spawn_s", "spawn time"), ("build_s", "build time"),
                       ("dealloc_s", "network dealloc"), ("destroy_s", "destroy time")):
        s = df[col].dropna()
        if len(s):
            p(f"\n{label} (s): n={len(s)} mean={s.mean():.2f} min={s.min():.2f} max={s.max():.2f}")
    p("\n-- Rate per minute (all lines) --")
    per_min = df.set_index("timestamp").resample("1min").size()
    p(per_min.describe().round(2).to_string())
    return "\n".join(L)

