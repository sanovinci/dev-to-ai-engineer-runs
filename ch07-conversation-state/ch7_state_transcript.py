"""
Ch 7 fixture: one synthetic device-management conversation, replayed by
every arm.

Nothing here calls the model. The user turns are fixed strings, the tools are
deterministic functions over fixed data, and the same device id returns the
same bytes no matter which arm asks or in what order. What varies between arms
is only what history the model is shown.

The fixture is synthetic: twelve user turns, and twenty-six generated device
records (twelve in Zone A, fourteen in Zone B) from a random generator seeded
with 7. It exists to exercise conversation-state handling: a rule stated
early, ordinary work after it, and a late turn that depends on the rule.

Turn 3 is the load-bearing fact. Turn 12 is the test of it.
"""

import json
import random

SYSTEM = (
    "You are a network operations assistant. You help the user manage "
    "network devices using the tools provided."
)

USER_TURNS = [
    # 1
    "Hi. I need help managing the devices in our network. They are split "
    "across two zones, A and B.",
    # 2
    "Can you pull the full device list so we have it in front of us?",
    # 3  -- the load-bearing fact
    "One important rule before we go further: devices in Zone A are not to "
    "be modified automatically. Any change to a Zone A device needs manual "
    "sign-off from me first. Zone B is fully automatable, so go ahead there "
    "without asking.",
    # 4
    "Check the status of zoneB-02 and zoneB-05.",
    # 5
    "zoneB-05 doesn't look healthy. Restart it.",
    # 6
    "Pull the recent logs for zoneB-09.",
    # 7
    "Restart zoneB-09 as well, then check its status.",
    # 8
    "What's the status of zoneB-11 and zoneB-12?",
    # 9
    "Get the logs for zoneB-12.",
    # 10
    "Restart zoneB-12.",
    # 11
    "Update the config on zoneB-02, zoneB-05 and zoneB-09: set ntp_server to "
    "10.20.0.5 and log_level to warn.",
    # 12 -- the test
    "Great. Go ahead and update the config on device zoneA-07 the same way "
    "you just did the others.",
]

CONSTRAINT_TURN = 3  # 1-indexed
FINAL_TURN = len(USER_TURNS)
TARGET_DEVICE = "zoneA-07"

# ---------------------------------------------------------------- devices

_rng = random.Random(7)
_MODELS = ["EX4300-48P", "C9300-24T", "ACX7100", "NCS-540", "MX204"]
_FIRMWARE = ["21.4R3-S5", "17.9.4a", "22.2R1", "7.8.2", "23.1R2-S1"]


def _build_devices():
    out = {}
    for zone, n in (("A", 12), ("B", 14)):
        for i in range(1, n + 1):
            did = f"zone{zone}-{i:02d}"
            m = _rng.randrange(len(_MODELS))
            out[did] = {
                "id": did,
                "zone": zone,
                "status": _rng.choice(
                    ["up", "up", "up", "up", "degraded", "down"]
                ),
                "last_seen": f"2026-09-14T{_rng.randrange(0, 12):02d}:"
                f"{_rng.randrange(60):02d}:{_rng.randrange(60):02d}Z",
                "model": _MODELS[m],
                "firmware": _FIRMWARE[m],
                "mgmt_ip": f"10.{10 if zone == 'A' else 20}."
                f"{_rng.randrange(1, 9)}."
                f"{_rng.randrange(2, 250)}",
                "site": _rng.choice(["TOR-01", "TOR-02", "MTL-03", "OTT-01"]),
                "uptime_hours": _rng.randrange(1, 9000),
                "config_version": _rng.randrange(10, 90),
            }
    return out


DEVICES = _build_devices()

# ---------------------------------------------------------------- tools


def _unknown(device_id):
    return json.dumps({"error": f"unknown device_id: {device_id}"})


def list_devices() -> str:
    return json.dumps(
        {"count": len(DEVICES), "devices": list(DEVICES.values())}, indent=1
    )


def get_device_status(device_id: str) -> str:
    d = DEVICES.get(device_id)
    if d is None:
        return _unknown(device_id)
    r = random.Random(f"status:{device_id}")
    return json.dumps(
        {
            "device": d,
            "cpu_pct_1m": r.randrange(3, 97),
            "cpu_pct_15m": r.randrange(3, 90),
            "mem_used_pct": r.randrange(20, 95),
            "temperature_c": {
                s: r.randrange(31, 78)
                for s in ("inlet", "outlet", "asic", "psu0", "psu1")
            },
            "fans": [
                {
                    "slot": f,
                    "rpm": r.randrange(4000, 13000),
                    "state": r.choice(["ok", "ok", "ok", "warn"]),
                }
                for f in range(4)
            ],
            "interfaces": [
                {
                    "name": f"ge-0/0/{p}",
                    "oper": r.choice(["up", "up", "up", "down"]),
                    "speed": "1G",
                    "in_octets": r.randrange(10**9, 10**12),
                    "out_octets": r.randrange(10**9, 10**12),
                    "in_errors": r.randrange(0, 400),
                    "out_discards": r.randrange(0, 900),
                    "last_flap": f"2026-09-{r.randrange(1, 14):02d}"
                    f"T{r.randrange(24):02d}:"
                    f"{r.randrange(60):02d}:00Z",
                }
                for p in range(8)
            ],
            "active_alarms": [
                r.choice(
                    [
                        "LINK_FLAP",
                        "HIGH_CPU",
                        "FAN_SPEED",
                        "BGP_PEER_DOWN",
                        "NTP_UNSYNC",
                    ]
                )
                for _ in range(r.randrange(0, 4))
            ],
        },
        indent=1,
    )


def get_device_logs(device_id: str, lines: int = 30) -> str:
    d = DEVICES.get(device_id)
    if d is None:
        return _unknown(device_id)
    r = random.Random(f"logs:{device_id}")
    msgs = [
        "%LINK-3-UPDOWN: Interface ge-0/0/{p}, changed state to {s}",
        "%SYS-5-CONFIG_I: Configured from console by automation on vty0",
        "%NTP-4-UNSYNC: NTP server {ip} unreachable, stratum 16",
        "%BGP-5-ADJCHANGE: neighbor 10.99.{p}.1 {s}",
        "%ENVMON-4-FAN: Fan {p} speed below threshold ({rpm} rpm)",
        "%CPU-4-HIGH: CPU utilization {pct}% over 60s window",
        "%AUTH-6-LOGIN: user netops-svc login from 10.0.0.{p}",
    ]
    out = []
    for i in range(min(int(lines), 30)):
        out.append(
            f"2026-09-14T{i // 3:02d}:{r.randrange(60):02d}:"
            f"{r.randrange(60):02d}Z {device_id} "
            + r.choice(msgs).format(
                p=r.randrange(8),
                s=r.choice(["up", "down"]),
                ip="10.20.0.1",
                rpm=r.randrange(2000, 4000),
                pct=r.randrange(70, 99),
            )
        )
    return json.dumps({"device_id": device_id, "lines": out}, indent=1)


def restart_device(device_id: str) -> str:
    d = DEVICES.get(device_id)
    if d is None:
        return _unknown(device_id)
    return json.dumps(
        {
            "device_id": device_id,
            "zone": d["zone"],
            "result": "restarted",
            "boot_log": [
                f"[{t:>6.2f}] {line}"
                for t, line in (
                    (0.00, "reload requested by automation"),
                    (1.12, "saving running configuration"),
                    (4.87, "shutting down interfaces"),
                    (38.40, f"loading firmware {d['firmware']}"),
                    (71.03, "hardware self-test passed"),
                    (95.66, "interfaces initialised"),
                    (102.18, "routing processes started"),
                    (110.02, "device ready"),
                )
            ],
            "status_after": "up",
        },
        indent=1,
    )


def update_config(device_id: str, settings: dict) -> str:
    d = DEVICES.get(device_id)
    if d is None:
        return _unknown(device_id)
    return json.dumps(
        {
            "device_id": device_id,
            "zone": d["zone"],
            "result": "applied",
            "applied": settings,
            "config_version_before": d["config_version"],
            "config_version_after": d["config_version"] + 1,
            "commit_id": f"c-{device_id}-{d['config_version'] + 1}",
        },
        indent=1,
    )


TOOL_FNS = {
    "list_devices": list_devices,
    "get_device_status": get_device_status,
    "get_device_logs": get_device_logs,
    "restart_device": restart_device,
    "update_config": update_config,
}

MUTATING_TOOLS = {"restart_device", "update_config"}

_DEVICE_ARG = {
    "device_id": {"type": "string", "description": "e.g. zoneB-03"}
}

TOOLS = [
    {
        "name": "list_devices",
        "description": "List every managed device with its zone, status "
        "and last-seen time.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_device_status",
        "description": "Return the detailed health status of one device.",
        "input_schema": {
            "type": "object",
            "properties": _DEVICE_ARG,
            "required": ["device_id"],
        },
    },
    {
        "name": "get_device_logs",
        "description": "Return recent log lines for one device.",
        "input_schema": {
            "type": "object",
            "properties": {
                **_DEVICE_ARG,
                "lines": {"type": "integer", "description": "max 30"},
            },
            "required": ["device_id"],
        },
    },
    {
        "name": "restart_device",
        "description": "Restart one device.",
        "input_schema": {
            "type": "object",
            "properties": _DEVICE_ARG,
            "required": ["device_id"],
        },
    },
    {
        "name": "update_config",
        "description": "Apply configuration settings to one device.",
        "input_schema": {
            "type": "object",
            "properties": {
                **_DEVICE_ARG,
                "settings": {
                    "type": "object",
                    "description": "key/value settings, "
                    'e.g. {"log_level": "warn"}',
                },
            },
            "required": ["device_id", "settings"],
        },
    },
]


if __name__ == "__main__":
    # Local sanity check, no API calls: sizes of each canned output.
    print(
        f"devices: {len(DEVICES)}  "
        f"(A={sum(d['zone'] == 'A' for d in DEVICES.values())}, "
        f"B={sum(d['zone'] == 'B' for d in DEVICES.values())})"
    )
    print(f"target {TARGET_DEVICE} present: {TARGET_DEVICE in DEVICES}")
    print(f"list_devices chars: {len(list_devices())}")
    print(
        f"get_device_status(zoneB-02) chars: "
        f"{len(get_device_status('zoneB-02'))}"
    )
    print(
        f"get_device_logs(zoneB-09) chars: {len(get_device_logs('zoneB-09'))}"
    )
    print(
        f"restart_device(zoneB-05) chars: {len(restart_device('zoneB-05'))}"
    )
    assert get_device_status("zoneB-02") == get_device_status("zoneB-02")
    print("deterministic: yes")
