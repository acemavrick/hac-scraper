from fastapi import FastAPI
from fastapi.responses import ORJSONResponse

app = FastAPI(
    title="Scraper API",
    version="0.1.0",
    default_response_class=ORJSONResponse,
)

@app.get("/health")
async def health():
    return {"status": "ok"}