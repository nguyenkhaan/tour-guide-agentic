import uvicorn

from src.app import app

__all__ = ["app"]

if __name__ == "__main__":
    uvicorn.run("src.app:app", port=4000)
