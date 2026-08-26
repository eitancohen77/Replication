# Database Replication Demo

A hands-on demonstration of database replication concepts, built alongside personal notes on
single-leader (master-slave), multi-leader (master-master), and asynchronous replication.
Companion project to `availability-failover-project` (active-passive/active-active failover)
and `consistency-patterns-project` (strong vs eventual consistency).

Everything here is built with FastAPI + httpx, using a snowboarding rider dataset
(user, height, snowboard, favorite_mountain, skill) as the working example.

## Part 1: Master-Slave (Read Scalability)

![alt text](/images/master-slave-diagram.png)

**Files:** `MasterDB.py`, `server.py`, `replica_manager.py`, `sample_requests.py`, `seed_data.py`, `client.py`

A single database vs. a master + 3 replica nodes, comparing wall-clock time to handle
90 reads + 10 writes.

- `MasterDB.py` — the database itself. A `RiderInventory` class wrapped in FastAPI routes
  (`/write`, `/read`, `/read_all`), seeded on startup from `seed_data.py`. Uses an
  `asyncio.Lock` plus a small artificial delay to simulate real, serialized DB work — without
  it, requests overlap so much on localhost that no speedup would be visible.
- `replica_manager.py` — asks how many replica nodes you want, then launches each as its own
  real OS subprocess (`subprocess.Popen` with `sys.executable`, not a bare `"python"` string, so
  each replica actually uses the venv with FastAPI/httpx installed). Writes the chosen ports to
  `replicas.json`.
- `server.py` — the routing layer. Loads `replicas.json` at startup and round-robins `/read` and
  `/read_all` across replicas via `itertools.cycle`. Writes go to the master only. Also contains
  `run_load_test()`, triggered with `--load-test`, which fires `sample_requests.py`'s 100
  requests (90 reads / 10 writes) against a single DB and then against the replica pool.
- `client.py` — an interactive terminal client (`terminal_listener()`) for manually issuing
  read/write/read_all commands against `server.py`.

**Run:**
```bash
python MasterDB.py --port 9000
python replica_manager.py   # enter 3
python server.py --port 8000 --db-port 9000 --load-test
```

**Result:** single database ~11.19s vs. master + 3 replicas ~3.31s — a **3.38x speedup**,
because 90 reads that would otherwise queue behind one lock get spread across three independent
locks running in parallel.

## Part 2: Master-Master (Geographic Replication)

**Files:** `MasterDB.py` (extended), `geo_sample_requests.py`, `geo_requests_baseline.py`, `test_master_master.py`

Simulates two users — one in New York, one in Tokyo — and compares a single NY-only database
against two geographically distributed masters that each serve their local region, reconciled
asynchronously.

`MasterDB.py` was extended with:
- `--location` — tags a running instance as e.g. `new_york` or `tokyo`.
- `geo_delay()` — adds a simulated network delay (`GEO_LATENCY`) whenever the calling client's
  `client_location` differs from the server's own `LOCATION`, mimicking a real cross-region
  network round trip.
- `write_log` / `/replication_pull` — every write on a master gets a sequence number.
  Replicas *and* peer masters pull anything they haven't seen yet every `SYNC_INTERVAL` seconds
  and apply it locally. This is real pull-based **asynchronous replication**: a replica/peer can
  lag by up to `SYNC_INTERVAL` seconds, matching the tradeoff described in the project notes.
- `--peer-port` — when set, a master also runs a `sync_loop` against another master, letting two
  masters converge on each other's writes without either one blocking on the other.

`geo_sample_requests.py` and `geo_requests_baseline.py` are both fixed 18-request lists
(same users/order) against the permanent NY(9000)/Tokyo(9100) setup — the baseline list keeps
`client_location` always matching its target (no geo delay possible), while the sample list
includes real cross-region entries.

`test_master_master.py` runs `geo_sample_requests.py`'s requests against two topologies:
- **Setup A (NY-only):** every request, regardless of origin, is forced to hit the NY master.
- **Setup B (master-master):** each request is routed to whichever master is closest to it
  (`client_location == "tokyo"` → Tokyo master, otherwise → NY master).

**Run:**
```bash
python MasterDB.py --port 9000 --role master --location new_york --peer-port 9100
python MasterDB.py --port 9100 --role master --location tokyo --peer-port 9000
python test_master_master.py
```

**Result:** NY-only ~7.5s vs. geo-routed master-master ~2.97s — a **2.52x speedup** — because
Tokyo-origin requests no longer pay the simulated cross-region network cost once Tokyo has its
own local master.

## Setup

```bash
python -m venv myenv
myenv\Scripts\activate        # Windows
source myenv/bin/activate     # macOS/Linux
pip install -r requirements.txt
```

## What this demonstrates

- **Master-slave** shows why read-heavy systems scale horizontally: spreading reads across
  replicas turns serialized queueing into real parallel work.
- **Master-master** shows why geography matters independent of raw throughput: a single leader
  can't escape the physical cost of distance, no matter how fast it is internally. Distributing
  leaders regionally trades perfect real-time consistency (solved here with asynchronous,
  interval-based reconciliation) for fast local access everywhere.