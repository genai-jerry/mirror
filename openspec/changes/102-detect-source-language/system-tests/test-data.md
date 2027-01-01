# System test data — detect the source language

Epic: genai-jerry/mirror#102. Four synthetic sets used by the cases in `test-plan.md`. The records are the files under `system-tests/data/`. All are synthetic: no production data, no personal data, no credentials. The Japanese provider's key is environment configuration, never test data.

## Loading

Run from the repository root. These are the `test_data` commands in `.factory/profile.json`, with this epic's data directory as the last argument. The loader decides what a set loads into from its records: DS-2's records list source languages, so they are language configurations; this epic's DS-1, DS-3 and DS-4 are tester-side. Each DS-2 source carries its `detectable` flag, and `japanese` maps onto the shipped `google-vision` and `google-translate` entries.

```bash
export ADMIN_TOKEN=...                      # the token the backend was started with
export BACKEND_URL=http://127.0.0.1:8000    # where that backend runs

# the state every case starts from: overrides removed, baseline languages
uv run --project backend python backend/scripts/test_data.py load \
  openspec/changes/102-detect-source-language/system-tests/data

# one named set, e.g. ml-only, japanese-added, none-detectable
uv run --project backend python backend/scripts/test_data.py load --set none-detectable \
  openspec/changes/102-detect-source-language/system-tests/data

# put the shipped configuration back
uv run --project backend python backend/scripts/test_data.py unload \
  openspec/changes/102-detect-source-language/system-tests/data
```

Loading is safe to repeat. DS-1, DS-3 and DS-4 are used by hand from the checkout; the loader says so if asked to load them.

### DS-1: Sign text to show the camera
- Used by: ST-1, ST-2, ST-5 to ST-8, ST-12, ST-16 to ST-18
- Records: `system-tests/data/DS-1.json`
- Setup: show one record's text full screen on a second screen, large font, good light.
- Teardown: none.

### DS-2: Language configuration sets
- Used by: ST-1 to ST-3, ST-7, ST-9 to ST-12, ST-14, ST-16, ST-17
- Records: `system-tests/data/DS-2.json` (`baseline`, `ml-only`, `japanese-added`, `japanese-not-detectable`, `none-detectable`, `provider-change`)
- Setup: `load --set <name>` (see Loading).
- Teardown: `unload`.

### DS-3: Languages file with an unknown provider kind
- Used by: ST-15
- Records: `system-tests/data/DS-3.json`
- Setup: send the record's `languages_file` to the admin languages endpoint by hand.
- Teardown: none; the backend must refuse it.

### DS-4: Frame requests to send by hand
- Used by: ST-9 to ST-13, ST-17
- Records: `system-tests/data/DS-4.json`
- Setup: save the DS-1 screen text as cropped PNGs named in the records.
- Teardown: none.
