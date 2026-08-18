from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from enum import Enum
import httpx
import argparse
import uvicorn
from seed_data import RIDERS
import asyncio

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

class RiderInventory:
    def __init__(self):
        self.riders: dict[str, dict] = {}

    def write_rider(self, user, height, snowboard, favorite_mountain, skill):
        self.riders[user] = {
            "height": height,
            "snowboard": snowboard,
            "favorite_mountain": favorite_mountain,
            "skill": skill,
        }

    def get_rider(self, user: str):
        return self.riders[user]

    def get_all_riders(self):
        return self.riders

    def seed(self, data: dict):
        for user, rider in data.items():
            self.write_rider(
                user,
                rider["height"],
                rider["snowboard"],
                rider["favorite_mountain"],
                rider["skill"]
            )


app = FastAPI()
inventory = RiderInventory()
inventory.seed(RIDERS)
DELAY = 0.1
read_lock = asyncio.Lock()

@app.post("/write")
async def write_rider(user: str, rider: Rider):
    async with read_lock:
        await asyncio.sleep(DELAY)
        inventory.write_rider(user, rider.height, rider.snowboard, rider.favorite_mountain, rider.skill)
    return {"status": "ok", "user": user}

@app.get('/read')
async def read_rider(user: str):
    async with read_lock:
        await asyncio.sleep(DELAY)
        rider = inventory.get_rider(user)
    if rider is None:
        raise HTTPException(status_code=404, detail=f"No rider with user '{user}'")
    return {"user": user, **rider}

@app.get("/read_all")
async def read_all_riders():
    async with read_lock:
        await asyncio.sleep(DELAY)
        riders = inventory.get_all_riders()
    return {"count": len(riders), "riders": riders}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default = 9000)
    args = parser.parse_args()
    uvicorn.run(app, host="localhost", port=args.port)
