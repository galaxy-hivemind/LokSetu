# HackFusion 4 synthetic data pack

Downloaded from https://hackfusion.in/problem-statement.

| File | Rows | Purpose |
|---|---|---|
| `grievance_category_master.csv` | 30 | Source of truth: routing, SLA days, `sensitive` / `identity_hiding` flags, auto-resolution eligibility |
| `mock_grievance_history.csv` | 800 | RAG corpus and historical resolution times |
| `department_directory.csv` | 20 | Departments, 16-taluka jurisdiction, mock webhook IDs |

**All records are synthetic.** They are not official government records, and the organisers will not use them in final judging (that uses fresh, unseen scenarios). The email addresses and webhook IDs are non-operational placeholders: never contact them.

Joins: `history.category_id → master.category_id`, `history.department_id → directory.department_id`, `master.responsible_department_id → directory.department_id`. The files start with a UTF-8 byte-order mark.


## Map boundaries

`frontend/public/data/nanded-talukas.geojson` holds the 16 taluka outlines used by the supervisor map. They come from OpenStreetMap (tehsil relations `10340187` to `10340202`), © OpenStreetMap contributors, licensed under the [Open Database Licence 1.0](https://www.openstreetmap.org/copyright). They were fetched once through Nominatim and simplified (Douglas-Peucker, about 150 m) for display; OpenStreetMap spells Mahur "Mahoor". This is a display aid, not an official survey. Keep the attribution when you reuse or redistribute the file.

## LokSetu's added categories

The provided Category Master has no row for some everyday village problems, so the classifier used to force them into the nearest one (a power cut at home was filed as "streetlight not working"). `backend/app/data/category_additions.csv` adds seven rows in the same format and with the same policy flags: household power outage, low voltage / transformer failure, electricity bill or meter dispute, hand pump / borewell, stray animals, mosquito breeding, and "problem not covered by any listed category". Their ids start with `X`, the files here are untouched, and the API adds them on every start.

The classifier also says whether a category really names the problem. When it only nearly fits, the case goes to an officer, and the citizen hears their own words read back, not the nearest label.
