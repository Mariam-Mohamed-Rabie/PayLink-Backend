
from fastapi import FastAPI

from app.modules.payments.routers.payment_router import router as payment_router

app = FastAPI(title="PayLink API")

app.include_router(payment_router)


@app.get("/")
def read_root():
    return {"message": "PayLink API is running"}
