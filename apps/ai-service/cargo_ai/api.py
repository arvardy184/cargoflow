import asyncio
import hmac
import os
import signal
import sys
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request

from .parser import MAX_BYTES, MIME
from .schema import Mode, Result

app = FastAPI(docs_url=None, redoc_url=None)
slots = asyncio.Semaphore(2)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/internal/extract", response_model=Result)
async def process(
    request: Request, authorization: Annotated[str, Header()] = "", mode: Mode = "baseline"
) -> Result:
    token = os.getenv("AI_SERVICE_TOKEN", "")
    if len(token) < 32 or not hmac.compare_digest(
        authorization.encode(), ("Bearer " + token).encode()
    ):
        raise HTTPException(401, "Invalid service credential")
    mime = request.headers.get("content-type", "")
    if mime not in MIME:
        raise HTTPException(415, "Unsupported media type")
    if slots.locked():
        raise HTTPException(503, "Extraction capacity reached")
    async with slots:
        data = bytearray()
        try:
            async with asyncio.timeout(10):
                async for chunk in request.stream():
                    if len(data) + len(chunk) > MAX_BYTES:
                        raise HTTPException(413, "File too large")
                    data.extend(chunk)
        except TimeoutError:
            raise HTTPException(408, "Upload deadline exceeded") from None
        allowed = ["PATH", "LANG", "TESSDATA_PREFIX", "SSL_CERT_FILE"]
        if mode == "baseline":
            allowed.append("AI_OCR_PREPROCESSING")
        if mode == "llm":
            allowed += ["LLM_ENDPOINT", "LLM_MODEL", "LLM_API_KEY", "HTTPS_PROXY", "NO_PROXY"]
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "cargo_ai.worker",
            mime,
            mode,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
            env={key: os.environ[key] for key in allowed if key in os.environ},
        )
        try:
            output, _ = await asyncio.wait_for(proc.communicate(bytes(data)), timeout=35)
        except TimeoutError:
            raise HTTPException(504, "Extraction deadline exceeded") from None
        finally:
            if proc.returncode is None:
                os.killpg(proc.pid, signal.SIGKILL)
                await proc.wait()
        if proc.returncode:
            raise HTTPException(422, "Unable to extract document")
        return Result.model_validate_json(output)
