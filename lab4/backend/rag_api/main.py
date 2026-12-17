from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import auth, rag
from .db import init_db, pool


@asynccontextmanager
async def lifespan(_: FastAPI):
    pool.open()
    try:
        pool.wait()
        init_db()
        yield
    finally:
        pool.close()


app = FastAPI(title="RAG по документам", version="1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=auth.ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth.router)
app.include_router(rag.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    with pool.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}
