"""Regexes and masking rules for OpenStack Nova logs."""
import re

# <src_file> <date> <time> <pid> <LEVEL> <component> [<context>] <message>
LINE_RE = re.compile(
    r"^(?P<source_file>\S+)\s+"
    r"(?P<date>\d{4}-\d{2}-\d{2})\s+(?P<time>\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+"
    r"(?P<pid>\d+)\s+(?P<level>[A-Z]+)\s+(?P<component>\S+)\s+"
    r"\[(?P<context>[^\]]*)\]\s?(?P<message>.*)$"
)
CTX_RE = re.compile(r"^req-(?P<req_id>[0-9a-f-]{36})(?:\s+(?P<user_id>\S+)\s+(?P<tenant_id>\S+))?")
SRC_RE = re.compile(r"^(?P<service>nova-[a-z]+)\.log(?:\.(?P<rot>\d+))?")

UUID_RE = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
INSTANCE_RE = re.compile(r"\[instance: (?P<instance_id>" + UUID_RE + r")\]\s*")
HTTP_RE = re.compile(
    r'^(?P<client_ip>[\d.,\s]+?)\s+"(?P<method>[A-Z]+)\s+(?P<path>\S+)\s+(?P<proto>HTTP/[\d.]+)"\s+'
    r"status:\s*(?P<status>\d+)\s+len:\s*(?P<resp_len>\d+)\s+time:\s*(?P<resp_time>[\d.]+)"
)
SPAWN_RE = re.compile(r"Took (?P<v>[\d.]+) seconds to spawn")
DEALLOC_RE = re.compile(r"Took (?P<v>[\d.]+) seconds to deallocate network")
DESTROY_RE = re.compile(r"Took (?P<v>[\d.]+) seconds to destroy the instance")
BUILD_RE = re.compile(r"Took (?P<v>[\d.]+) seconds to build instance")

# Ordered masking rules for template extraction (specific -> generic)
MASKS = [
    (re.compile(UUID_RE), "<UUID>"),
    (re.compile(r"\b[0-9a-f]{32}\b"), "<HEX32>"),
    (re.compile(r"\b[0-9a-f]{40}\b"), "<SHA1>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<IP>"),
    (re.compile(r"(?<![\w<])/(?:[\w.\-]+/?)+"), "<PATH>"),
    (re.compile(r"\bcp-\d+\.[\w.\-]+"), "<HOST>"),
    (re.compile(r"-?\b\d+(?:\.\d+)?\b"), "<NUM>"),
]
