from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from enum import Enum
import httpx
import argparse
import uvicorn

DB_URL = None
localHost = None
app = FastAPI()

class SkillLevel(str, Enum):
    beginner = "beginner"
    intermediate = "intermediate"
    amateur = "amateur"
    pro = "pro"

class Rider(BaseModel):
    height: float
    snowboard: str
    favorite_mountain: str
    skill: SkillLevel

@app.post("/write")
async def write_rider(user: str, rider: Rider):
    async with httpx.AsyncClient() as client:
        res = await client.post(
            f"{DB_URL}/write",
            params={"user" : user},
            json = rider.model_dump(),
        )
    if res.status_code != 200:
        raise HTTPException(status_code=res.status_code, detail=res.json())
    return res.json()

@app.get("/read_all")
async def read_all_riders():
    async with httpx.AsyncClient() as client:
        res = await client.get(f"{DB_URL}/read_all")
    return res.json()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--db_port", type=int, required=True, default =9000)
    args = parser.parse_args()

    DB_URL = f"http://localhost:{args.db_port}"
    uvicorn.run(app, host="localhost", port=args.port)