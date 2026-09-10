# infra/ — Slicer start / attach / socket Bridge

**live** seam for coding-agent ↔ Slicer. Default sockets (from parent Bridge):
`/tmp/slicer_agent.sock`, `/tmp/slicer_agent_push.sock`.

| path | status | what |
|------|--------|------|
| `start_slicer.py` | planned | Launch Slicer with in-process bootstrap (path 1) |
| `attach.py` | planned | Connect to already-running socket (path 2 / inject-style) |
| `inject.py` | planned | Thin CLI RPC wrapper |
| `bridge/` | planned | Fork of parent `modules/Bridge` listener (bootstrap, session) |

Override cache for agent views: `SLICERSEG_CACHE` (default `../cache`).

Do not deep-import parent Bridge long-term — copy/adapt behind this seam.
