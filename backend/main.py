from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from api import router as api_router

app = FastAPI(title="PASGLLM Backend", version="0.1.0")
RESPONSE_TIME_HEADER = "X-Response-Time"

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[RESPONSE_TIME_HEADER],
)


@app.middleware("http")
async def add_response_time(request: Request, call_next):
    start = perf_counter()
    response = await call_next(request)
    elapsed_ms = round((perf_counter() - start) * 1000)
    minutes, remaining_ms = divmod(elapsed_ms, 60_000)
    response.headers[RESPONSE_TIME_HEADER] = f"{minutes} min {remaining_ms / 1000:06.3f} s"
    return response


app.include_router(api_router)
