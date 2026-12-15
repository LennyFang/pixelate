import uvicorn
import multiprocessing as mp

from fastapi import FastAPI, File, UploadFile
from pydantic import BaseModel
from pixelate.util import util
from pixelate.image_processing import image_processing
from pixelate.video_processing import video_processing
import enum

import asyncio

DEFAULT_SERVER_OUTPUT_PATH = ""
DEFAULT_SERVER_OUTPUT_FILE = "pixelate.png"
DEFAULT_SERVER_PROCESS_COUNT = 4

# TODO: This is probably a really bad way of implementing this
# but we gotta get the code working before refactoring

id_lock = asyncio.Lock()
id_count = 0

worker_lock = asyncio.Lock()
worker_processes = {}

worker_ctx_lock = mp.Lock()
worker_ctxs = {}

app = FastAPI()


class WorkerKind(enum.Enum):
    IMAGE = enum.auto()
    VIDEO = enum.auto()


class WorkerStatus(enum.Enum):
    READY = enum.auto()
    PROCESSING = enum.auto()
    FINSIHED = enum.auto()


class WorkerContext:
    def __init__(
        self,
        w_id: int,
        pixel_size: int,
        source_file: str,
        palette: str,
        kind: WorkerKind,
    ):
        self.w_id = w_id
        self.palette = palette
        self.source_file = source_file
        self.kind = kind
        self.status = WorkerStatus.READY
        self.image_metadata = (
            image_processing.ImageMetadata(source_file) if kind == WorkerKind.IMAGE else None
        )
        self.video_metadata = (
            video_processing.VideoMetadata(source_file) if kind == WorkerKind.VIDEO else None
        )
        self.ctx = util.Context(
            palette,
            DEFAULT_SERVER_OUTPUT_PATH,
            pixel_size,
            DEFAULT_SERVER_PROCESS_COUNT,
        )

        self.output_file = ""


def start_worker(
    worker_ctx_lock: mp.Lock,
    w_id: int,
    pixel_size: int,
    source_file: str,
    palette: str,
    kind: WorkerKind,
):
    # TODO: The videos and images needs to send back valid pixel sizes for the ctx init
    worker_ctx = WorkerContext(w_id, pixel_size, source_file, palette, kind)
    with worker_ctx_lock:
        worker_ctxs[w_id] = worker_ctx

    worker_ctx.status = WorkerStatus.PROCESSING

    if worker_ctx.kind == WorkerKind.IMAGE:
        worker_ctx.output_file = worker_ctx.image_metadata.process_image(ctx)
    elif worker_ctx.kind == WorkerKind.VIDEO:
        wokrer_ctx.output_file = worker_ctx.video_metadata.process_video_with_multiprocessing(ctx)

    worker_ctx.status = FINISHED


@app.get("/")
async def root():
    return


@app.post("/image")
async def start_image_job(
    pixel_size: int, source_image: UploadFile, palette: UploadFile
):
    global id_count

    job_id = 0
    async with id_lock:
        job_id = id_count
        id_count += 1

    # Write the source image to disk
    with open(source_image.filename, "wb") as img:
        data = await source_image.read()
        img.write(data)

    # Write the pallete image to disk
    with open(palette.filename, "wb") as img:
        data = await palette.read()
        img.write(data)

    # Start a new job
    worker_processes[job_id] = mp.Process(
        target=start_worker,
        args=(
            worker_ctx_lock,
            job_id,
            pixel_size,
            source_image.filename,
            palette.filename,
            WorkerKind.IMAGE,
        ),
    )
    worker_processes[job_id].start()

    return {"job_id": job_id}


@app.get("/image/{job_id}")
async def get_image_job_status(job_id: int):
    match worker_ctxs[job_id]:
        case WorkerStatus.READY:
            return {"status": "ready"}
        case WorkerStatus.PROCESSING:
            return {"status": "processing"}
        case WorkerStatus.FINISHED:
            return {"status": "finished", "url": f"/image/{job_id}/download"}


@app.get("/image/{job_id}/download")
async def download_image_job(job_id: int):
    status = WorkerStatus.READY
    output_file = ""
    with worker_ctx_lock:
        status = worker_ctxs[job_id].status
        output_file = worker_ctxs[job_id].output_file
    if status != WorkerStatus.FINISHED:
        return {"error": "this should not be here"}

    return FileReponse(path=output_file, filename="pixelated_image.png")


@app.get("/video/job")
async def start_video_job(file: UploadFile):
    job_id = 0
    async with id_lock:
        job_id = id_count
        id_count += 1

    with open(file.filename, "wb") as video:
        data = await file.read()
        video.write(data)

    w_ctx = WorkerContext(job_id, file.video_file)

    ctx = util.Context(
        args.palette_file[0],
        args.output_dir,
        None,
        args.output,
        selected_pixel_size,
        1,
        False,
        args.no_resize,
    )


@app.get("/job/{job_id}")
async def get_job_status():
    return


def main():
    uvicorn.run(app, host="127.0.0.1", port=8000)
