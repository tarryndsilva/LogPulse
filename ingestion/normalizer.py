"""Template extraction / normalization and event classification."""
import re

from ingestion.patterns import MASKS, UUID_RE


def url_norm(path: str) -> str:
    """Normalize an API URL: mask ids, keep the endpoint shape, drop query values."""
    base, _, query = path.partition("?")
    base = re.sub(UUID_RE, "<UUID>", base)
    base = re.sub(r"\b[0-9a-f]{32}\b", "<TENANT>", base)
    base = re.sub(r"\b\d+\b", "<NUM>", base)
    if query:
        keys = sorted({kv.split("=")[0] for kv in query.split("&")})
        base += "?" + "&".join(keys)
    return base


def make_template(msg: str) -> str:
    for rx, tok in MASKS:
        msg = rx.sub(tok, msg)
    return re.sub(r"\s+", " ", msg).strip()


def classify_event(comp: str, msg: str) -> str:
    """Coarse semantic event type from the (instance-stripped) message."""
    m = msg
    rules = [
        ("http_request", comp.endswith("wsgi.server")),
        ("vm_started", "VM Started" in m),
        ("vm_stopped", "VM Stopped" in m),
        ("vm_paused", "VM Paused" in m),
        ("vm_resumed", "VM Resumed" in m),
        ("spawn_done", "Took" in m and "to spawn the instance" in m),
        ("spawned_ok", "Instance spawned successfully" in m),
        ("destroyed_ok", "Instance destroyed successfully" in m),
        ("took_build", "seconds to build instance" in m),
        ("took_destroy", "seconds to destroy the instance" in m),
        ("took_dealloc", "seconds to deallocate network" in m),
        ("creating_image", "Creating image" in m),
        ("delete_files", "Deleting instance files" in m or "Deletion of" in m),
        ("terminate", "Terminating instance" in m),
        ("claim_attempt", "Attempting claim" in m),
        ("claim_success", "Claim successful" in m),
        ("claim_resource", comp.endswith("claims")),
        ("external_event", "server_external_events" in comp),
        ("sync_power_state", "sync_power_state" in m or "synchronizing instance power states" in m),
        ("imagecache", comp.endswith("imagecache")),
        ("resource_audit", comp.endswith("resource_tracker")),
        ("scheduler_sync", comp.endswith("host_manager")),
        ("api_wsgi", comp.endswith("openstack.wsgi")),
        ("usage_audit", "instance usage audit" in m),
    ]
    for name, cond in rules:
        if cond:
            return name
    return "other"

