> **Portfolio review — 28 December 2026:** The review forecasts bytes and inodes separately and evaluates alternate launch schedules. A synthetic job runs out of inodes before bytes, which demonstrates why disk capacity alone is an inadequate gate; 200 cases were compared with a stepwise reference. Implementation review: [#1](https://github.com/YukiShinobi/f1-20261226-21-cfd-scratch-capacity/pull/1). GitHub Actions passed for the reviewed heads at the time of this documentation update. Review changes are not part of the default branch until integrated.

# CFD scratch capacity planner

This project models scratch bytes and inode pressure from clustered CFD solver writes and cleanup schedules. It is designed for offline capacity rehearsals with synthetic or locally supplied schedules.
