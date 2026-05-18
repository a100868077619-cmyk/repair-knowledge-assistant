from __future__ import annotations

import argparse
import json
import mimetypes
import uuid
from pathlib import Path
from urllib.request import Request, urlopen


def upload_file(api_url: str, file_path: Path) -> dict:
    boundary = f"----repair-{uuid.uuid4().hex}"
    content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    file_bytes = file_path.read_bytes()
    body = b"".join(
        [
            f"--{boundary}\r\n".encode("utf-8"),
            (
                f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
                f"Content-Type: {content_type}\r\n\r\n"
            ).encode("utf-8"),
            file_bytes,
            f"\r\n--{boundary}--\r\n".encode("utf-8"),
        ]
    )
    request = Request(
        f"{api_url.rstrip('/')}/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload a file through local api-query /upload.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--api-url", default="http://127.0.0.1:8080")
    args = parser.parse_args()

    print(json.dumps(upload_file(args.api_url, args.file), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

