"""Generate the single administrator account on this computer."""
import argparse
import json
import os
from pathlib import Path
import secrets

from submissions.app import credential_digest


def write_private(path, content):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as file:
        json.dump(content, file, indent=2, ensure_ascii=False)
        file.write("\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    folder = args.directory.expanduser()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    credentials = folder / "admin-credentials.json"
    verification = folder / "auth.json"
    if verification.exists():
        if not credentials.is_file():
            parser.error("The verifier exists but the local credentials file is missing")
        print(credentials)
        return

    if credentials.exists():
        login = json.loads(credentials.read_text())
    else:
        login = {"账号": "md-" + secrets.token_hex(6), "密码": secrets.token_urlsafe(30)}
        write_private(credentials, login)
    salt = secrets.token_bytes(16)
    write_private(verification, {
        "salt": salt.hex(),
        "verifier": credential_digest(login["账号"], login["密码"], salt).hex(),
        "signing_key": secrets.token_hex(32),
    })
    print(credentials)


if __name__ == "__main__":
    main()
