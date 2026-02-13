import uvicorn
import config

if __name__ == "__main__":
    uvicorn.run("api:app", port=config.PORT, reload=False)
