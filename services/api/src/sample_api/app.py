from fastapi import FastAPI


app = FastAPI(title="Sample API")


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True}


@app.get("/add")
def add(a: int, b: int) -> dict:
    return {"sum": a + b}




