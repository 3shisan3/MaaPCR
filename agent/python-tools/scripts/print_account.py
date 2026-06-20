#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from maapcr_tools.config import load_account


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("account_json")
    args = parser.parse_args()
    account = load_account(args.account_json)
    print(f"account_id={account.account_id} name={account.name} server={account.server}")


if __name__ == "__main__":
    main()
