import subprocess
import json
import time
import os
import sys

REPLICA_REGISTRY = "replicas.json"
BASE_REPLICA_PORT = 9001
MASTER_PORT = 9000
SYNC_INTERVAL = 5


def launch_replicas():
    """
    In this demonstration, the way we are running the replicas are all going
    to be on subprocesses that way you dont have to launch 3 terminals for 3
    replica nodes. This makes it more easy to follow. This creates a new log
    folder where we can see our 3 replica servers working. 
    """
    while True:
        try:
            count = int(input("How many replica nodes do you want? ").strip())
            if count > 0:
                break
            print("Enter a number greater than 0.")
        except ValueError:
            print("Please enter a valid integer.")

    os.makedirs("logs", exist_ok=True)

    processes = []
    ports = []
    
    for i in range(count):
        port = BASE_REPLICA_PORT + i
        log_file = open(f"logs/replica_{port}.log", "w") # We use w because everytime we run this file it wipes everything in log folder and starts anew.

        proc = subprocess.Popen(
            [sys.executable, "MasterDB.py", 
             "--port", str(port),
             "--role", "replica",
             "--master-port", str(MASTER_PORT),
             "--sync-interval", str(SYNC_INTERVAL)
            ],
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )

        processes.append(proc)
        ports.append(port)
        print(f"Launched replica-{i} on port {port} (pid {proc.pid}), syncing every {SYNC_INTERVAL} seconds")

    # give uvicorn a moment to actually bind each port before anyone tries to hit it
    time.sleep(1.5)

    # we save our ports to a replicas.json file this way the server/load balancer 
    # knows which ports to access when it wants to access the replica nodes.
    with open(REPLICA_REGISTRY, "w") as f:
        json.dump({"ports": ports}, f)

    print(f"\n{count} replica(s) running. Ports saved to {REPLICA_REGISTRY}.")
    print("Press Ctrl+C to shut all replicas down.\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down replicas...")
        for proc in processes:
            proc.terminate()
        for proc in processes:
            proc.wait()
        print("All replicas stopped.")


if __name__ == "__main__":
    launch_replicas()