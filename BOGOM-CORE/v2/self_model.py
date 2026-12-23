"""Read-only self-description assembled from CORE and ADAPT evidence."""

# Local device presence is not equivalent to a usable CORE provider.
_DEVICE_EVIDENCE = {
    "vision.observe": ("camera_nodes", "camera_entries"),
    "audio.capture": ("audio_capture_nodes", "audio_input_entries"),
    "audio.playback": ("audio_playback_nodes", "audio_output_entries"),
}
_CHANNEL_CAPABILITY = {
    "vision": "vision.observe", "audio_input": "audio.capture",
    "audio_output": "audio.playback", "motion": "motion.actuate",
}


def describe(runtime, inventory=None):
    """Describe this invocation; never open a device, mint rights or dispatch."""
    inventory = inventory or {}
    registered = runtime["capabilities"]
    linux = inventory.get("visible_candidates") or {}
    mac = inventory.get("macos_metadata") or {}
    channels = inventory.get("launcher_channels", ())
    rows = {}
    for cap in sorted(set(registered) | set(_DEVICE_EVIDENCE)):
        source = None
        count = None
        if cap in _DEVICE_EVIDENCE:
            linux_key, mac_key = _DEVICE_EVIDENCE[cap]
            if inventory.get("platform") == "Linux":
                count, source = linux.get(linux_key), "linux_device_nodes"
            elif inventory.get("platform") == "Darwin":
                count, source = mac.get(mac_key), "macos_hardware_metadata"
        if count is None:
            source = None
        matching = [c for c in channels if _CHANNEL_CAPABILITY.get(c["kind"]) == cap]
        resolved = registered.get(cap, {}).get("available")
        rows[cap] = {
            "provider": {True: "resolved", False: "not_resolved", None: "not_checked"}[resolved],
            "hardware_hint": "unknown" if count is None else "observed" if count else "none_observed",
            "hardware_count": count,
            "hardware_source": source,
            "attachment_confirmed": any(c["attachment_confirmed"] for c in matching),
            "existing_read_reported": any(c["existing_read"] for c in matching),
            "operation_verified": False,
        }
    return {
        "schema": "bogom.core.self-model/v1",
        "scope": "current_status_invocation",
        "running": True,
        "core_version": runtime["core_version"],
        "identity": runtime["identity"],
        "mode": runtime["mode"],
        "missing_required": list(runtime["missing_required"]),
        "capabilities": rows,
        "grants_created": False,
    }
