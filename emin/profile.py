"""Public facts about this configuration. No requests, wallet reads or owner text."""
import re


def snapshot(store, cfg):
    from .offline import available
    from .pay import wallet_status

    local = cfg["cea_model"] == "local"
    # Arbitrary model identifiers can contain private paths. Extract only a
    # recognized family and size, never copy free text into chat or MCP.
    model = re.fullmatch(r"(lfm[0-9](?:[.][0-9])?)-([0-9]{1,2}(?:[.][0-9])?b)(?:-uncensored)?",
                         cfg["local"]["model"], re.I | re.ASCII)
    return {
        "chat": "local" if local else "remote",
        "model": " ".join(model.groups()).upper() if local and model else None,
        "wallet_file": wallet_status(store.home) == "configured",
        "audio": ("loopback" if cfg.get("voice_url") else "whisper") if available(store,"voice") else "off",
        "controls": [k for k in ("memory","inbox","reminders","drafts","discovery") if available(store,k)],
    }
