from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from enum import Enum
import httpx
import argparse
import uvicorn
from seed_data import RIDERS
import asyncio
import itertools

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
        return self.riders.get(user)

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
DELAY = 0.15
read_lock = asyncio.Lock()

ROLE = None
MASTER_URL = None
SYNC_INTERVAL = 5
LOCATION = None
PEER_URL = None
GEO_LATENCY = 0.5

write_log = []
seq_counter = itertools.count(1)

@app.post("/write")
async def write_rider(user: str, rider: Rider, client_location: str | None = None):
    await geo_delay(client_location)
    async with read_lock:
        await asyncio.sleep(DELAY)
        inventory.write_rider(user, rider.height, rider.snowboard, rider.favorite_mountain, rider.skill)
        # A write log that the replicas will use every x interval time.
        if ROLE == "master":
            write_log.append({
                "seq": next(seq_counter),
                "user": user,
                "data": rider.model_dump(),
            })
    return {"status": "ok", "user": user}

@app.get('/read')
async def read_rider(user: str, client_location: str | None = None):
    await geo_delay(client_location)
    async with read_lock:
        await asyncio.sleep(DELAY)
        rider = inventory.get_rider(user)
    if rider is None:
        raise HTTPException(status_code=404, detail=f"No rider with user '{user}'")
    return {"user": user, **rider}

@app.get("/read_all")
async def read_all_riders(client_location: str | None = None):
    await geo_delay(client_location)
    async with read_lock:
        await asyncio.sleep(DELAY)
        riders = inventory.get_all_riders()
    return {"count": len(riders), "riders": riders}

@app.get("/replication/pull")
async def replication_pull(after: int = 0):
    """
    A function that is called by the replicas. Returns every write logged after sequence number
    'after' so a replica can cathc up to wherever it left off
    """
    entries = [entry for entry in write_log if entry["seq"] > after]
    latest_seq = write_log[-1]["seq"] if write_log else after
    return {"entries": entries, "latest_seq": latest_seq}

async def geo_delay(client_location: str | None):
    if client_location and LOCATION and client_location != LOCATION:
        await asyncio.sleep(GEO_LATENCY)

async def replica_sync_loop():
    """
    Runs only when ROLE == "replica". Every SYNC_INTERVAL seconds, pulls
    any writes the replica hasn't seen yet from the master's write_log
    and applies them locally -- this IS the asynchronous replication:
    the replica can be stale for up to SYNC_INTERVAL seconds.
    """
    last_seq = 0
    async with httpx.AsyncClient(timeout=30.0) as client:
        while True:
            await asyncio.sleep(SYNC_INTERVAL)
            try:
                res = await client.get(f"{MASTER_URL}/replication/pull", params={"after": last_seq})
                payload = res.json()
                for entry in payload["entries"]:
                    async with read_lock:
                        inventory.write_rider(
                            entry["user"],
                            entry["data"]["height"],
                            entry["data"]["snowboard"],
                            entry["data"]["favorite_mountain"],
                            entry["data"]["skill"],
                        )
                if payload["entries"]:
                    print(f"[replica sync] applied {len(payload['entries'])} write(s), now at seq {payload['latest_seq']}")
                last_seq = payload["latest_seq"]
            except Exception as e:
                print(f"[replica sync] failed: {e}")

async def sync_loop(source_url: str, label: str):
    last_seq = 0
    async with httpx.AsyncClient(timeout=30.0) as client:
        while True:
            await asyncio.sleep(SYNC_INTERVAL)
            try:
                res = await client.get(f"{source_url}/replication/pull", params={"after": last_seq})
                payload = res.json()
                for entry in payload["entries"]:
                    async with read_lock:
                        inventory.write_rider(
                            entry["user"],
                            entry["data"]["height"],
                            entry["data"]["snowboard"],
                            entry["data"]["favorite_mountain"],
                            entry["data"]["skill"],
                        )
                if payload["entries"]:
                    print(f"[{label} sync] applied {len(payload['entries'])} write(s), now at seq {payload['latest_seq']}")
                    last_seq = payload["latest_seq"]
            except Exception as e:
                print(f"[{label} sync] failed: {e}")

@app.on_event("startup")
async def start_replica_sync():
    if ROLE == "replica":
        asyncio.create_task(replica_sync_loop())
    if PEER_URL:
        asyncio.create_task(sync_loop(PEER_URL, "peer"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default = 9000)
    parser.add_argument("--role", choices=["master", "replica"], default="master")
    parser.add_argument("--master-port", type=int, help="Required when --role is replica")
    parser.add_argument("--sync-interval", type=int, default=5)
    parser.add_argument("--location", type=str, default=None, help="example: new_york")
    parser.add_argument("--peer-port", type=int, help="Another master's port, for master-master sync")
    args = parser.parse_args()

    ROLE = args.role
    LOCATION = args.location
    if ROLE == "replica":
        if not args.master_port:
            parser.error("--master-port is required when --role replica")
        MASTER_URL = f"http://localhost:{args.master_port}"

    if args.peer_port:
        PEER_URL = f"http://localhost:{args.peer_port}"

    print(f"Master Database starting as {ROLE} on port {args.port}" 
          + (f", location={LOCATION}" if LOCATION else "")
          + (f", syncing from {MASTER_URL}" if MASTER_URL else "")
          + (f", peer-syncing with {PEER_URL}" if PEER_URL else "")
        )
        
    uvicorn.run(app, host="localhost", port=args.port)
