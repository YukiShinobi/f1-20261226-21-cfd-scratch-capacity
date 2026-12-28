> **Portfolio review — 28 December 2026:** The review forecasts bytes and inodes separately and evaluates alternate launch schedules. A synthetic job runs out of inodes before bytes, which demonstrates why disk capacity alone is an inadequate gate; 200 cases were compared with a stepwise reference. Implementation review: [#1](https://github.com/YukiShinobi/f1-20261226-21-cfd-scratch-capacity/pull/1). GitHub Actions passed for the reviewed heads at the time of this documentation update. Review changes are not part of the default branch until integrated.

# CFD scratch capacity planner

A solver queue can exhaust the available file count before its byte allocation looks tight. This offline planner gives the cluster operator separate headroom figures for bytes and inodes, with the jobs contributing during each pressure interval.

## Reproduce a synthetic queue

```sh
python scratch.py synthetic-weekend.json
python -m unittest -v
```

The original schedule returns exit 1 and prints JSON. It first breaches the inode limit from 20 to 40 seconds. Both limits are exceeded from 40 to 45 seconds, peaking at 1,150,000 bytes and 1,001 inodes. Moving the solver start to 45 seconds lets the mesh cleanup and solver allocation settle at the same timestamp. The recalculated peak is exactly 900,000 bytes, within the reserved ceiling. A candidate at 70 seconds cannot be assessed because its events extend past the forecast horizon.

## Data contract

Use Python 3.10 or later and integer units throughout. Configure total capacity, optional reserve and background usage separately for bytes and inodes. A job lists signed changes relative to its scheduled start. Include writes, file creation and cleanup as net changes at each timestamp. Cleanup cannot release more than the same job produced. Usage must exceed capacity minus reserve to count as pressure. Intervals are start-inclusive and end-exclusive. Simultaneous events are applied together. Outputs without a cleanup event remain allocated through the horizon.

Optional launch options list times already allowed by the scheduler for one job. Each candidate is checked across the full modeled queue. A pre-existing breach can prevent any candidate from qualifying. The launch advice covers scratch capacity only. Compute slots, I/O throughput, job dependencies, quotas and transient peaks within an event timestamp are outside this model.

The related [CFD checkpoint planner](https://github.com/YukiShinobi/f1-20261221-02-cfd-checkpoint-planner) estimates restart trade-offs. Its selected checkpoint times can be represented here as writes and cleanup events if byte and file counts are measured.

All included inputs are synthetic. This planner was developed with AI assistance. It operates on a supplied schedule and makes no changes to a cluster.
