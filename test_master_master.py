import httpx
import asyncio
import time
from geo_sample_requests import REQUESTS

NY_MASTER = "http://localhost:9000"
TOKYO_MASTER = "http://localhost:9100"


async def fire_read(client: httpx.AsyncClient, base_url: str, req: dict):
    return await client.get(
        f"{base_url}/read",
        params={"user": req["user"], "client_location": req["client_location"]},
    )


async def run_ny_only(client: httpx.AsyncClient):
    """
    Setup A: master-slave in NY only. Every client, regardless of where
    they're calling from, has no choice but to hit the NY master.
    """
    start = time.perf_counter()
    for req in REQUESTS:
        await fire_read(client, NY_MASTER, req)
    return time.perf_counter() - start


async def run_master_master(client: httpx.AsyncClient):
    """
    Setup B: master-master. Each client is routed to whichever master is
    closest to them -- tokyo clients hit the tokyo master, ny clients hit
    the ny master.
    """
    start = time.perf_counter()
    for req in REQUESTS:
        target = TOKYO_MASTER if req["client_location"] == "tokyo" else NY_MASTER
        await fire_read(client, target, req)
    return time.perf_counter() - start


async def main():
    async with httpx.AsyncClient(timeout=30.0) as client:
        ny_only_elapsed = await run_ny_only(client)
        master_master_elapsed = await run_master_master(client)

    tokyo_count = sum(1 for r in REQUESTS if r["client_location"] == "tokyo")
    ny_count = len(REQUESTS) - tokyo_count

    print(f"\n--- Topology comparison: {len(REQUESTS)} client requests ({tokyo_count} Tokyo, {ny_count} NY) ---")
    print(f"Setup A - NY-only (master-slave):        {ny_only_elapsed:.2f}s")
    print(f"Setup B - master-master (geo-routed):    {master_master_elapsed:.2f}s")
    print(f"Improvement: {ny_only_elapsed / master_master_elapsed:.2f}x faster with master-master")


if __name__ == "__main__":
    asyncio.run(main())