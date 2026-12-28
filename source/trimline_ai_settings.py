"""Provider preferences and Windows-encrypted credentials; keys never leave this backend."""
import base64
import os
import re
from pathlib import Path
from uuid import uuid4
import msfs_tweaker as sim


def describe():
    prefs = sim.load_prefs()
    key, storage = sim.load_api_key()
    return {"provider": prefs["ai_provider"], "base_url": prefs["ai_base_url"], "model": prefs["ai_model"],
            "has_key": bool(key), "storage": storage, "ready": connection()["ready"],
            "label": sim.AI_PROVIDERS[prefs["ai_provider"]]["label"],
            "providers": [{"id": name, **value} for name, value in sim.AI_PROVIDERS.items()]}


def connection():
    """What an AI request needs. Models on this PC work without a key."""
    prefs = sim.load_prefs()
    provider, base_url = prefs["ai_provider"], prefs["ai_base_url"]
    key = "" if provider == "ollama" else sim.load_api_key()[0]
    local = sim.is_local_url(base_url or sim.AI_PROVIDERS[provider]["base_url"])
    return {"ready": bool(key) or local,
            "options": {"provider": provider, "base_url": base_url, "model": prefs["ai_model"], "key": key}}


def save(provider, base_url="", model="", key=""):
    if provider not in sim.AI_PROVIDERS or any(not isinstance(value, str) for value in (base_url, model, key)):
        raise ValueError("Choose an AI provider and valid settings.")
    base_url, model, key = base_url.strip(), model.strip(), key.strip()
    if len(base_url) > 500 or (base_url and not sim.valid_base_url(base_url)):
        raise ValueError("Use an HTTPS address, or HTTP localhost for a model on this PC.")
    if len(model) > 100 or re.search(r"[\r\n\x00]", model):
        raise ValueError("Use a model name up to 100 characters.")
    if key:
        if len(key) > 400 or re.search(r"\s", key):
            raise ValueError("Enter an API key without spaces, up to 400 characters.")
        if not sim.dpapi_available():
            raise ValueError("Windows could not encrypt the key. Your existing key has been kept.")
        # Encrypt before replacing anything, so encryption failure keeps the saved key.
        blob = b"SKYTUNE-DPAPI1\n" + base64.b64encode(sim._dpapi(key.encode("utf-8"), True))
        folder = Path(sim.config_dir())
        staged = folder / (".api-key-" + uuid4().hex + ".tmp")
        try:
            staged.write_bytes(blob)
            os.replace(staged, folder / sim.KEY_DPAPI)
        finally:
            staged.unlink(missing_ok=True)
        (folder / sim.KEY_PLAIN).unlink(missing_ok=True)
    prefs = sim.load_prefs()
    prefs.update(ai_provider=provider, ai_base_url=base_url, ai_model=model)
    sim.save_prefs(prefs)
    return describe()


def remove_key():
    sim.remove_api_key()
    return describe()
