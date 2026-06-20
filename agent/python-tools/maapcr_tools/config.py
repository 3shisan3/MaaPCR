from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class AccountConfig:
    account_id: str
    name: str = ""
    server: str = "CN"
    username: str = ""
    password: str = ""


def load_account(path: str | Path) -> AccountConfig:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return AccountConfig(
        account_id=data["account_id"],
        name=data.get("name", ""),
        server=data.get("server", "CN"),
        username=data.get("username", ""),
        password=data.get("password", ""),
    )
