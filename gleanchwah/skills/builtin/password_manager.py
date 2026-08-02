"""password_manager - Encrypted credential storage"""

skill_meta = {
    "name": "password_manager",
    "description": "Encrypted credential storage using Fernet",
    "category": "security",
    "version": "1.0.0",
}

import json  # noqa: E402
import os  # noqa: E402
from pathlib import Path  # noqa: E402

from gleanchwah.security.vault import SecureVault  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "list")  # get/set/delete/list
    key_name = args.get("key", "")
    value = args.get("value", "")
    vault_path = Path(context.get("data_dir", "~/.gleanchwah")) / ".vault" / "credentials.enc"
    vault_path.parent.mkdir(parents=True, exist_ok=True)
    master_key = os.environ.get("GLEANCHWAH_VAULT_KEY", "change-me-in-production-32chr!")
    if len(master_key) < 16:
        return "Error: GLEANCHWAH_VAULT_KEY must be at least 16 characters"
    vault = SecureVault(passphrase=master_key)
    try:
        if action == "get":
            if not vault_path.exists():
                return "Vault empty"
            data = json.loads(vault.decrypt(vault_path.read_text()))
            return data.get(key_name, f"Key '{key_name}' not found")
        elif action == "set":
            data = json.loads(vault.decrypt(vault_path.read_text())) if vault_path.exists() else {}
            data[key_name] = value
            vault_path.write_text(vault.encrypt(json.dumps(data)))
            return f"✅ Stored '{key_name}'"
        elif action == "delete":
            if not vault_path.exists():
                return "Vault empty"
            data = json.loads(vault.decrypt(vault_path.read_text()))
            data.pop(key_name, None)
            vault_path.write_text(vault.encrypt(json.dumps(data)))
            return f"✅ Deleted '{key_name}'"
        else:
            if not vault_path.exists():
                return "Vault empty"
            data = json.loads(vault.decrypt(vault_path.read_text()))
            return f"Keys: {', '.join(data.keys())}" if data else "Vault empty"
    except Exception as e:
        return f"Vault error: {e}"
