import uvicorn

if __name__ == "__main__":
    uvicorn.run("api:app", port=5301, reload=False)
