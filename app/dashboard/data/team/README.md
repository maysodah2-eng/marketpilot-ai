# Team drop-folder (ملفات الفريق)

Put your teammates' output files here, in a folder named after the project id
(the id is shown on **Project setup → Projects**, e.g. `demo-furniture-amman`):

```
data/team/demo-furniture-amman/
    agents_status.json
    content_suggestions.json
    items.csv
    performance.csv
```

All files are optional. The app reads a file when it is newer than the last
sync — when the project is opened, or when you press **Sync team files**.

## agents_status.json
```json
[
  {"agent": "Marketing Agent", "role": "Creates posts", "status": "Running",
   "last_run": "2026-12-03T10:15:00", "last_task": "Wrote 3 posts", "tasks_done": 12}
]
```
`status` is one of: `Running`, `Idle`, `Error`, `Offline`.

## content_suggestions.json
```json
[
  {"id": 101, "type": "Post", "agent": "Marketing Agent", "channel": "Instagram",
   "text": "نص المنشور هنا"}
]
```
New ids are added as `Pending`. Ids that already exist are left alone, so
your approvals are never overwritten. `type`: Post, Reel, Story, Reply,
Review reply, Ad copy, Other.

## items.csv
Columns: `name, category, price, attribute, availability`
(`product`, `price_jod`, `material`, `size` are also understood).

## performance.csv
Columns: `date, channel, reels_views, posts_views, stories_views, interactions,
followers_gained, followers_lost, total_followers` — `views` is calculated if
missing, and `total_followers` may be left empty.
