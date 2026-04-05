from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import products, stores

app = FastAPI(title="Sal-Kal Price Comparison API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(products.router, prefix="/api/products", tags=["products"])
app.include_router(stores.router, prefix="/api/stores", tags=["stores"])


@app.get("/health")
def health():
    return {"status": "ok"}
