import asyncio
import hashlib
import json
import logging
import os
import re
import threading
import time
from pathlib import Path
from uuid import uuid4
from contextlib import asynccontextmanager

import pymupdf
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from src.application import RAGApplication
from src.generation.ollama_llm import OllamaGenerationTimeout


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
rag_app = RAGApplication()
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
UPLOAD_LOCK = threading.Lock()


@asynccontextmanager
async def lifespan(app: FastAPI):
    rag_app.initialize()
    yield


app = FastAPI(
    title="RAG System API",
    description="Document Question Answering API",
    version="1.0.0",
    lifespan=lifespan
)


class QuestionRequest(BaseModel):
    question: str
    source: str | None = None


@app.get("/")
def home():
    return {
        "message": "RAG API is running"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "initialized": rag_app.initialized,
        "documents_count": rag_app.documents_count,
        "source_filtering": True,
    }


@app.get("/documents")
def list_documents():
    try:
        chunks = rag_app.vector_store.get_all_chunks()
    except Exception as error:
        logger.exception("Could not list indexed documents")
        raise HTTPException(
            status_code=503,
            detail="The document index is temporarily unavailable."
        ) from error

    documents = {}
    for chunk in chunks:
        metadata = chunk.get("metadata")
        if not isinstance(metadata, dict):
            continue

        source = metadata.get("source")
        document_path = metadata.get("document_path")
        document_id = metadata.get("document_id")
        identity = document_id or document_path or source or chunk.get("chunk_id")
        if identity is None:
            continue

        document = documents.setdefault(
            identity,
            {
                "source": source,
                "document_path": document_path,
                "chunks": 0,
                "pages": set(),
            }
        )
        document["chunks"] += 1
        page = metadata.get("page")
        if isinstance(page, int) and not isinstance(page, bool):
            document["pages"].add(page)

    result = [
        {
            "source": document["source"],
            "document_path": document["document_path"],
            "chunks": document["chunks"],
            "pages": sorted(document["pages"]),
        }
        for document in documents.values()
    ]
    result.sort(key=lambda document: (document["source"] or "").casefold())

    return {
        "documents": result,
        "chunks_loaded": len(chunks),
    }


def _safe_upload_filename(filename: str | None) -> str:
    normalized = (filename or "").replace("\\", "/")
    filename = Path(normalized).name
    filename = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", filename).strip(" .")

    if not filename or len(filename) > 180:
        raise HTTPException(
            status_code=400,
            detail="Provide a PDF with a valid filename."
        )
    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF files can be uploaded."
        )

    return filename


def _read_upload_manifest(path: Path) -> dict:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("Ignoring unreadable uploaded-document manifest")
        return {}
    return manifest if isinstance(manifest, dict) else {}


def _atomic_write(path: Path, content: bytes) -> None:
    staging_path = path.with_name(f".{uuid4().hex}.tmp")
    try:
        staging_path.write_bytes(content)
        os.replace(staging_path, path)
    finally:
        if staging_path.exists():
            staging_path.unlink()


def _ingest_uploaded_pdf(filename: str, content: bytes) -> dict:
    with UPLOAD_LOCK:
        documents_root = rag_app.ingestion_pipeline.documents_root
        upload_root = documents_root / "tmp" / "streamlit_uploads"
        destination = upload_root / filename
        document_path = destination.relative_to(documents_root).as_posix()
        manifest_path = upload_root / ".indexed-documents.json"

        try:
            upload_root.mkdir(parents=True, exist_ok=True)
            indexed_chunks = rag_app.vector_store.get_all_chunks()
        except Exception as error:
            logger.exception("Could not check the existing document index")
            raise HTTPException(
                status_code=503,
                detail="The document index is temporarily unavailable."
            ) from error

        matching_chunks = [
            chunk for chunk in indexed_chunks
            if chunk.get("metadata", {}).get("document_path") == document_path
        ]
        content_hash = hashlib.sha256(content).hexdigest()
        manifest = _read_upload_manifest(manifest_path)

        if (
            manifest.get(filename) == content_hash
            and matching_chunks
        ):
            try:
                if (
                    not destination.is_file()
                    or hashlib.sha256(destination.read_bytes()).hexdigest()
                    != content_hash
                ):
                    _atomic_write(destination, content)
            except OSError as error:
                logger.exception("Could not restore the indexed upload copy")
                raise HTTPException(
                    status_code=500,
                    detail="The indexed PDF copy could not be restored."
                ) from error

            return {
                "source": filename,
                "pages": len({
                    chunk.get("metadata", {}).get("page")
                    for chunk in matching_chunks
                    if chunk.get("metadata", {}).get("page") is not None
                }),
                "chunks": len(matching_chunks),
                "status": "Already indexed",
            }

        try:
            _atomic_write(destination, content)
        except OSError as error:
            logger.exception("Could not save uploaded PDF")
            raise HTTPException(
                status_code=500,
                detail="The uploaded PDF could not be saved."
            ) from error

        try:
            result = rag_app.ingest_pdf(str(destination))
        except (RuntimeError, ValueError) as error:
            logger.exception("PDF ingestion failed")
            raise HTTPException(
                status_code=503,
                detail=(
                    "PDF ingestion failed. Check the Ollama and Qdrant "
                    "services; the previous indexed version is retained "
                    "when replacement fails."
                )
            ) from error
        except Exception as error:
            logger.exception("Unexpected PDF ingestion failure")
            raise HTTPException(
                status_code=500,
                detail="PDF ingestion failed unexpectedly."
            ) from error

        if result.get("status") == "Success":
            manifest[filename] = content_hash
            try:
                _atomic_write(
                    manifest_path,
                    json.dumps(manifest, ensure_ascii=False).encode("utf-8")
                )
            except OSError:
                logger.warning(
                    "Could not save the upload deduplication manifest",
                    exc_info=True
                )

        return result


@app.post("/ingest")
async def ingest_pdf(file: UploadFile = File(...)):
    if not rag_app.initialized:
        raise HTTPException(
            status_code=503,
            detail="The RAG application is not initialized."
        )

    filename = _safe_upload_filename(file.filename)
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(
            status_code=400,
            detail="The uploaded PDF is empty."
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The PDF exceeds the 50 MB upload limit."
        )

    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            page_count = document.page_count
            needs_password = document.needs_pass
    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a readable PDF."
        ) from error

    if needs_password:
        raise HTTPException(
            status_code=400,
            detail="Password-protected PDFs are not supported."
        )
    if page_count == 0:
        raise HTTPException(
            status_code=400,
            detail="The uploaded PDF contains no pages."
        )

    return await run_in_threadpool(
        _ingest_uploaded_pdf,
        filename,
        content
    )


def _ask_question_result(
    request: QuestionRequest,
    progress_callback=None,
) -> dict:
    started = time.perf_counter()
    logger.info(
        "ask_request_started source=%s question_chars=%d",
        request.source or "all",
        len(request.question),
    )
    try:
        if progress_callback is None:
            if request.source is None:
                result = rag_app.ask(request.question)
            else:
                result = rag_app.ask(
                    request.question,
                    source=request.source
                )
        else:
            result = rag_app.ask(
                request.question,
                source=request.source,
                progress_callback=progress_callback,
            )
        return {
            "answer": result["answer"],
            "sources": result.get("sources", []),
            "retrieved_chunks": result.get("retrieved_chunks", []),
            "budget_estimates": result.get("budget_estimates"),
            "tuition_estimate": result.get("tuition_estimate")
        }
    except OllamaGenerationTimeout as error:
        raise HTTPException(
            status_code=504,
            detail=str(error),
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error
    except RuntimeError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error)
        ) from error
    finally:
        logger.info(
            "ask_request_complete elapsed_seconds=%.3f source=%s",
            time.perf_counter() - started,
            request.source or "all",
        )


@app.post("/ask")
def ask_question(request: QuestionRequest):
    return _ask_question_result(request)


@app.post("/ask/stream")
async def ask_question_stream(request: QuestionRequest):
    loop = asyncio.get_running_loop()
    progress_events = asyncio.Queue()

    def report_progress(stage: str) -> None:
        loop.call_soon_threadsafe(progress_events.put_nowait, stage)

    task = asyncio.create_task(
        run_in_threadpool(
            _ask_question_result,
            request,
            report_progress,
        )
    )

    async def stream_events():
        yield f"data: {json.dumps({'type': 'progress', 'stage': 'request_received'})}\n\n"

        while not task.done():
            try:
                stage = await asyncio.wait_for(
                    progress_events.get(),
                    timeout=0.25,
                )
                yield (
                    "data: "
                    + json.dumps(
                        {"type": "progress", "stage": stage},
                        ensure_ascii=False,
                    )
                    + "\n\n"
                )
            except asyncio.TimeoutError:
                continue

        while not progress_events.empty():
            stage = progress_events.get_nowait()
            yield (
                "data: "
                + json.dumps(
                    {"type": "progress", "stage": stage},
                    ensure_ascii=False,
                )
                + "\n\n"
            )

        try:
            result = task.result()
        except HTTPException as error:
            event = {
                "type": "error",
                "status_code": error.status_code,
                "detail": error.detail,
            }
        except Exception:
            logger.exception("Unexpected streamed question failure")
            event = {
                "type": "error",
                "detail": "The answer service failed unexpectedly.",
            }
        else:
            event = {"type": "result", "data": result}

        yield (
            "data: "
            + json.dumps(event, ensure_ascii=False)
            + "\n\n"
        )

    return StreamingResponse(
        stream_events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )