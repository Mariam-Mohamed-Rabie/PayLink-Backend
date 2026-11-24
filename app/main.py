from fastapi import FastAPI

app = FastAPI(title="PayLink API")


@app.get("/")
def read_root():
    return {"message": "PayLink API is running"}
