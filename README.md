# bag_check

A web tool for analyzing **rosbag2** recordings, plus an **automated test runner
for ROS 2 nodes** that shares the same analysis engine.

- **Parse & deserialize** rosbag2 files (sqlite3 and MCAP storage) in pure
  Python via [`rosbags`](https://gitlab.com/ternaris/rosbags) — no ROS 2
  installation needed to analyze a bag.
- **Per-topic stats**: message count, frequency, period distribution, jitter,
  bandwidth, message sizes, gaps.
- **Anomaly detection**: publishing dropouts (`gap`), out-of-order timestamps,
  sustained frequency shifts, oversized messages, topics that go stale before
  the bag ends, and NaN/Inf values inside numeric message fields.
- **Web UI** (React + FastAPI): time-series plots of any numeric field with
  anomaly overlays, a namespace topic tree, a paged message inspector, and
  filtering by topic / kind / severity / time window.
- **Test runner**: launch ROS 2 nodes, record a bag, assert on the analysis
  (frequency bounds, counts, gaps, forbidden anomalies, field ranges), and get
  console / JSON / JUnit XML reports — optionally uploaded straight into the
  web UI.

```
bag_analyzer/       core analysis library (parsing, stats, anomalies, extraction)
bag_api/            FastAPI backend
frontend/           React + Vite + Recharts UI
ros2_test_runner/   node test runner built on bag_analyzer
examples/           example test spec
tests/              pytest suite (uses a synthetic generated bag, no ROS needed)
```

## Quick start

### Backend

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
bag-check-api                   # serves http://127.0.0.1:8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173, proxies /api to :8000
```

For a single-server deployment, `npm run build` once — the backend serves
`frontend/dist/` automatically at `/`.

### Analyze a bag

Drop a bag on the upload zone (or `POST /api/bags`). Accepted inputs:

| Input | Notes |
|---|---|
| `.zip` of a bag directory | works for sqlite3 and MCAP storage |
| bare `.db3` file | `metadata.yaml` is synthesized from the SQLite schema |

Key endpoints (`/docs` has the full OpenAPI):

```
POST   /api/bags                       upload + analyze
GET    /api/bags/{id}                  full analysis (topics, stats, anomalies)
GET    /api/bags/{id}/anomalies        ?topic=&kind=&severity=&start=&end=
GET    /api/bags/{id}/fields           ?topic=       numeric field catalog
GET    /api/bags/{id}/timeseries       ?topic=&field=&start=&end=&max_points=
GET    /api/bags/{id}/messages         ?topic=&offset=&limit=&start=&end=
POST   /api/test-reports               test-runner results (shown in the UI)
```

Timestamps in the API are integer nanoseconds since epoch (bag receive time).
Time-series responses are downsampled with min/max buckets so spikes and
dropouts survive downsampling.

## Automated test runner for ROS 2 nodes

Declare a test as YAML (see [examples/talker_smoke_test.yaml](examples/talker_smoke_test.yaml)):

```yaml
name: talker smoke test
nodes:
  - name: talker
    cmd: ros2 run demo_nodes_cpp talker
settle_seconds: 2.0
record:
  topics: [/chatter]
  duration_seconds: 10.0
assertions:
  - topic: /chatter
    min_count: 8
    min_frequency_hz: 0.9
    max_frequency_hz: 1.1
    max_gap_s: 1.5
    forbid_anomalies: [gap, out_of_order, nan_value]
    fields:
      - path: data
        exists: true
```

Run it inside a sourced ROS 2 environment:

```bash
ros2-test-runner examples/talker_smoke_test.yaml
```

The runner starts the nodes, waits `settle_seconds`, records with
`ros2 bag record`, stops everything gracefully, analyzes the recording, and
evaluates every assertion. Exit code `0`/`1` reflects the verdict;
`report.json` and `junit.xml` land in `test_results/<name>_<timestamp>/`
(JUnit works out of the box with GitLab/Jenkins/GitHub test summaries).

Useful flags:

- `--bag DIR|ZIP|DB3` — skip launching/recording and assert against an
  existing recording (great for re-checking bags from CI or the field).
- `--upload http://localhost:8000` — push the recorded bag and the report to a
  running bag_check server; the report links to the interactive bag view.
- `--output-dir DIR` — control where logs, the bag, and reports go.

Assertion checks per topic: `exists`, `min_count` / `max_count`,
`min_frequency_hz` / `max_frequency_hz`, `max_gap_s`, `max_jitter_s`,
`forbid_anomalies: [...]`, and per-field `exists` / `min` / `max` (NaN samples
are excluded from range checks but can be forbidden via `nan_value`).

## Development

```bash
pytest                          # 45 tests, no ROS required (bags are synthesized)
cd frontend && npm run build    # type-check + production build
```

The test suite generates a synthetic rosbag2 file with known ground truth
(a 2 s dropout, a NaN sample, a stale topic, growing arrays) and exercises the
parser, stats, anomaly detectors, HTTP API, and the test-runner CLI end to end.
