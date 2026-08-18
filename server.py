from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from enum import Enum
import httpx
import argparse
import uvicorn
import json
import itertools
import time
import asyncio
from sample_requests import REQUESTS

DB_URL = None
localHost = None
REPLICA_URL = []
replica_cycle = None # Our load balancer
app = FastAPI()

_client: httpx.AsyncClient | None = None

def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=30.0)
    return _client

@app.on_event("shutdown")
async def shutdown_client():
    if _client:
        await _client.aclose()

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

def load_replicas():
    """
    Load balancer that uses round robin to go through each replica node
    """
    global REPLICA_URL, replica_cycle
    try:
        with open("replicas.json") as f:
            data = json.load(f)
        for p in data["ports"]:
            REPLICA_URL.append(f"http://localhost:{p}")
    except FileNotFoundError:
        REPLICA_URL = []
    if REPLICA_URL:
        replica_cycle = itertools.cycle(REPLICA_URL) # Turns the replica into a cycle. That way we can go back to the beggining 
    else:
        replica_cycle = None

@app.post("/write")
async def write_rider(user: str, rider: Rider):
    client = get_client()
    res = await client.post(
        f"{DB_URL}/write",
        params={"user" : user},
        json = rider.model_dump(),
    )
    if res.status_code != 200:
        raise HTTPException(status_code=res.status_code, detail=res.json())
    return res.json()

@app.get('/read')
async def read_rider(user:str):
    if not replica_cycle:
        target = DB_URL
    else:
        target = next(replica_cycle)
    client = get_client()
    res = await client.get(
        f"{target}/read", params={"user": user},
    )
    return res.json()

@app.get("/read_all")
async def read_all_riders():
    if not replica_cycle:
        target = DB_URL
    else:
        target = next(replica_cycle)
    client = get_client()
    res = await client.get(f"{target}/read_all")
    return res.json()

async def run_load_test():
    """
    Fires requests (imported from sample_requests.py). 2 ways:
    1) All against a master DB 
    2) All against a round robin across replica pool 
    """
    
    # save the replica cycle because we are first checking a singular database without replicas
    global replica_cycle
    save_cycle = replica_cycle 
    replica_cycle = None 

    start = time.perf_counter()
    tasks = []
    for req in REQUESTS:
        if req["type"] == "read":
            tasks.append(read_rider(req["user"]))
        else:
            tasks.append(write_rider(req["user"], Rider(**req["data"])))
        print(f"finished {req["type"]} Request from one database system")

    await asyncio.gather(*tasks)
    single_elapsed = time.perf_counter() - start
                        
    replica_cycle = save_cycle
    if replica_cycle:
        start = time.perf_counter()
        tasks = []
        for req in REQUESTS:
            if req["type"] == "read":
                tasks.append(read_rider(req["user"]))
            else:
                tasks.append(write_rider(req["user"], Rider(**req["data"])))
            print(f"finished {req["type"]} Request from replica system")

        await asyncio.gather(*tasks)
        replica_elapsed = time.perf_counter() - start

    print(f"\n--- Load test: {len(REQUESTS)} requests ---")
    print(f"Single database (master only): {single_elapsed:.2f}s")
    if replica_elapsed is not None:
        print(f"Master-slave ({len(REPLICA_URL)} replicas): {replica_elapsed:.2f}s")
        print(f"Speedup: {single_elapsed / replica_elapsed:.2f}x")
    else:
        print("No replicas found in replicas.json — skipped replica comparison.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--db_port", type=int, required=True, default =9000)
    parser.add_argument("--load-test", action="store_true", help="Run the load test instead of starting the server")

    args = parser.parse_args()

    load_replicas()

    DB_URL = f"http://localhost:{args.db_port}"
    if args.load_test:
        asyncio.run(run_load_test())
    else:
        uvicorn.run(app, host="localhost", port=args.port)