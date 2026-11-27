# Direct user review

When the user wants feedback submitted directly, serve the comparison page with
`scripts/review_server.py` instead of a static-only server. Do not make users
export, download or upload JSON to communicate their decisions.

```
python scripts/review_server.py --root /path/to/review-batch --port 8765
```

The service binds to 127.0.0.1. Use an existing remote port forward when needed.
`--mount /some/path` preserves a previously shared URL prefix. The root contains
an `index.html`, small preview assets, and `review-records.json`: an array of
objects with `group`, `scene`, `input_sha256`, `output_sha256`, and relative
`source_href`, `output_href`, `record_href`. Other descriptive fields are allowed.
Only batch assets and those explicitly listed original files are served. Keep
preview images small and load the current pair only. Original images are optional
detail links. Static per-case pages or comparison JPEGs help when script previews
are unavailable.

## Page integration

Read `GET /api/reviews` from the same origin. Its response includes `scenes`,
`revision`, and a session `csrf_token`. Restore saved user decisions by group,
scene and output hash. Unsubmitted browser drafts must not become user approvals.

Send `POST /api/reviews` with JSON, `Content-Type: application/json`, and
`X-Review-Token: <csrf_token>`. Payload:

```json
{
  "group": "dataset-group",
  "scene": "scene-id",
  "input_sha256": "manifest input hash",
  "output_sha256": "manifest candidate hash",
  "decision": "pass",
  "checks": {
    "room_labels": "pass",
    "geometry": "pass",
    "openings_connectivity": "pass",
    "fixtures_furniture": "pass",
    "dimensions": "pass",
    "style": "pass"
  },
  "notes": ""
}
```

Each check is `pending`, `pass`, `fail`, or `uncertain`. `dimensions` means absence
of metric annotations. Decisions are `pass`, `fail`, `uncertain`, or `save` for
partial review. Whole-scene approval explicitly sets all checks to pass; merely
opening the page or changing scenes must not do so.

Use clear approve/reject/uncertain buttons. Advance only after a successful
response containing `saved: true`; show errors and retain edits on failure.
Serialize submissions so a delayed draft cannot replace a later explicit
decision. A textarea blur autosave must not disable and swallow the following
approval click. Restore server records after refresh. Return HTTP 409 on stale
image versions rather than attaching feedback to a different image.

## Agent consumption

The server durably appends events to `user-reviews.sqlite3` and writes the current
`user-reviews.json` snapshot inside the review folder. Those files are internal
persistence, not a user export workflow. Read the snapshot or run:

```
python scripts/review_server.py --root /path/to/review-batch --status
```

Keep user decisions separate from Codex checks and candidate promotion. The
server does not change images, rewrite candidate provenance or promote training
targets. Consume the latest version-bound feedback before the next repair pass.

Saving feedback is not proof the agent has already read or acted on it. A local
webpage cannot start a new Codex conversation turn by itself. Be explicit about
that boundary: while working, inspect submitted feedback; after yielding, the
user can say the review is done, without transferring files. Never claim a
background autonomous repair loop exists when only persistence is running.
