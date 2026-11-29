"""One short-lived Linux worker per request. The parent enforces a wall-clock deadline."""

import os
import resource
import sys

from .deskew import DESKEW_VERSION
from .parser import MAX_BYTES
from .pipeline import extract

if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (900 << 20, 900 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (22, 22))
    os.environ["OMP_THREAD_LIMIT"] = "1"
    try:
        result = extract(
            sys.stdin.buffer.read(MAX_BYTES + 1),
            sys.argv[1],
            sys.argv[2],
            deskew=os.getenv("AI_OCR_PREPROCESSING") == DESKEW_VERSION,
        )
        sys.stdout.write(result.model_dump_json())
    except Exception:  # noqa: BLE001 - redact document and provider errors at process boundary
        sys.exit(2)
