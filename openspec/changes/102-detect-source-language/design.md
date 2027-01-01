# Design — detect the source language

Epic: genai-jerry/mirror#102. One repository: genai-jerry/mirror (backend and
app). Home branch: `factory/epic-102`. This design extends the camera
translate overlay design (`openspec/changes/2-camera-translate-overlay/design.md`,
"the overlay design" below); its decisions D1–D10 still hold, and references
to them say so ("overlay design D6").

## Decisions

### D1 — Google Cloud reads and translates Japanese: Cloud Vision reads the text, Cloud Translation translates it

Why: Sarvam reads and translates Indian languages only. Google Cloud Vision
reads Japanese (and every other script the app may meet) in one synchronous
call that also returns where the text sits, and Cloud Translation turns
Japanese into English. Both run on one Google Cloud project with one API key,
so the operator creates one account and sets one secret.

- The new provider kinds are `google_vision` (reading) and `google_translate`
  (translation), shipped as the provider entries `google-vision` and
  `google-translate`.
- The key is `GOOGLE_CLOUD_API_KEY` in the backend's environment, read
  through `app.settings` like `SARVAM_API_KEY`. It is sent in the
  `X-Goog-Api-Key` header, never in a URL, so it cannot appear in a logged
  address. It appears in no log line and no response body.
- **Data terms for approval at G2.** Camera crops of Japanese text, and every
  crop sent with "Detect" (D2), go to Google Cloud. Google's Cloud Vision
  and Cloud Translation terms apply to the operator's project; Google
  documents that content sent to these APIs is not used to train its models
  and that Vision images are processed in memory, not stored. The operator
  confirms those terms when creating the project; the backend keeps its own
  rule unchanged: the image is never written to disk.
- Cost, as Google prices these today: Vision text reading about USD 1.50 per
  1,000 frames after a free 1,000 a month; Translation about USD 20 per
  million characters. A sign is a few dozen characters.
- Rejected: Azure AI Vision Read with Azure Translator (same shape, but a
  second vendor the estate has no other use for, and two keys); AWS Textract
  (reads Latin scripts only, so no Japanese); ML Kit's Japanese model on the
  phone for reading (the spec keeps reading in the backend, overlay design
  D4).

### D2 — With "Detect", Google Cloud Vision reads the frame first, and the backend names the language from the characters it read

Why: Sarvam's reader needs to be told the language before it reads, so it
cannot detect one. Vision reads any script without being told. Counting the
characters by script is exact for the languages we ship: Malayalam has its own
script, and Japanese is the only shipped language written in kana and kanji.
A sign written only in kanji (東京駅) is placed as Japanese, which Vision's
own language guess would often call Chinese.

- The languages file gains a `detection` object naming the reader used for
  detection: `{"recognition_provider": "google-vision"}`. It must name an
  entry whose kind can read without a language (`google_vision` only).
- The detector considers **only** the source languages marked
  `detectable: true`. For each it knows the scripts from a table in code
  (`ja` → Hiragana, Katakana, Han; `ml` → Malayalam). A detectable language
  missing from that table is placed by Vision's own language guess instead,
  when Vision's guess matches its code's language part (`ko-KR` → `ko`). So
  a new language can be added by configuration alone; adding it to the table
  makes it sturdier.
- The rule: count the letters Vision read (digits, punctuation and spaces do
  not count). The detectable language whose scripts cover the most letters
  wins, if it covers at least 60% of them. Otherwise the frame could not be
  placed. A Japanese sign with "JR" in Latin letters is still Japanese. A
  Korean sign is placed nowhere, because no shipped language is written in
  Hangul.
- Consequence for privacy: a Malayalam frame sent with "Detect" also goes to
  Google. A frame sent with a source of Malayalam goes to Sarvam only, as
  today.
- Rejected: asking the app to guess (detection on the phone is a non-goal);
  sending every frame to Sarvam in turn with each language (Sarvam reads
  Indian languages only, and one call per candidate is slow and costly).

### D3 — A Malayalam frame sent with "Detect" is read again by Sarvam, because the configuration says Sarvam reads Malayalam

Why: the configuration is the one answer to "who reads this language"
(overlay design D6). Keeping that true means an operator's mapping is obeyed
whether the person chose the language or the backend detected it.

- When the detected language's recognition provider is the same entry as the
  detection reader (Japanese → `google-vision`), Vision's reading is used
  as-is and there is no second call.
- When it is a different entry (Malayalam → `sarvam-parse`), that entry reads
  the frame again, in the detected language.
- What detection adds per frame: a Japanese frame costs one Vision call and
  one translation, the same as a frame sent with a source of Japanese. A
  Malayalam frame with "Detect" costs one Vision call more than today, and
  takes about one more second.

### D4 — Google's reading calls have their own per-minute allowance in the budget file, beside Sarvam's

Why: the two providers have separate limits and separate bills, so one must
not spend the other's allowance. The allowance code already takes its limit's
name as a parameter (`app.budget.RateBudget`), so the second allowance is one
more factory function, not a second queue.

- `budget.json` gains `google_vision_per_minute` (shipped at 60, the same as
  Sarvam's). Left out of an override file, it defaults to 60.
- Every recognition provider kind names the allowance it draws on: Sarvam's
  reader draws on `recognition_per_minute`, Google's on
  `google_vision_per_minute`. A detection call draws on Google's. The second
  reading of D3 draws on Sarvam's.
- Translation calls are not limited, for Google as for Sarvam today.

### D5 — A frame the backend cannot place is answered with status 422 and the code `language_not_detected`

Why: it is a well-formed request the backend understood but could not
serve, which is what 422 means, and it is distinct from every code the app
already treats as "keep the last overlay and say nothing". The app decides by
the code, not the status.

### D6 — A source language is detectable only when the languages file says `"detectable": true`

Why: detection sends frames to a new third party (D2), so it is switched on
language by language and never by accident. A languages file written before
this change, such as an override already stored on a backend, detects nothing
until an operator adds the flag.

- The shipped file marks Japanese and Malayalam detectable.
- A file that marks any language detectable must carry a `detection` reader
  (D2), or the admin endpoint refuses it.
- A language marked not detectable can still be sent as the source.

### D7 — On the phone, "Detect" is stored as the source choice; a fresh install starts on "Detect" and an earlier choice is kept

Why: the person's earlier choice is theirs (proposal interpretation 5). Only
an install with nothing stored yet starts on "Detect".

- In code, "Detect" is a source of `null` in `LanguagePair`. On disk it is
  the value `detect` under the existing `source_language` key, so a stored
  `ml-IN` reads back as Malayalam, a stored `detect` as "Detect", and
  nothing stored as the new default, "Detect" to English.

### D8 — The phone finds Japanese text with ML Kit's Japanese model, built into the app, run beside the Latin one

Why: the Latin model finds Malayalam text today but has no Japanese
characters, so it misses Japanese signs. ML Kit's Japanese model also reads
Latin, but nobody has shown it finds Malayalam. Running both on each frame
and joining their rectangles keeps Malayalam exactly as it is.

- Dependency: `com.google.mlkit:text-recognition-japanese`, same version as
  the Latin library, in `app/gradle/libs.versions.toml`. It is bundled in the
  app, so it works offline on first launch with no Play services download.
- Cost: the app grows by roughly the size of one more ML Kit model per CPU
  architecture (a few MB). The task's PR states the measured growth of the
  debug APK.
- Each frame takes two on-device passes. The camera already drops frames the
  analyser is too busy for, so a slower phone updates the rectangles less
  often rather than falling behind.
- Rejected: the unbundled Play services model (smaller app, but it must
  download before it works); choosing one model from the chosen source (with
  "Detect" both are needed anyway).

### D9 — The overlay shows "From Japanese" in small type above the translation

Why: the label belongs to the translation it describes, so it moves, stays
and clears with it. The name is the one the languages list gives; a code the
list does not name is shown as the code.

### D10 — The could-not-detect message sits at the bottom of the camera view, with a "Choose language" button that opens the picker

Why: the overlay may still be on screen (the last good translation stays,
spec), so the message must not cover it. The bottom edge is free; the
language bar is at the top.

- Message: "Mirror could not tell which language this is." Button: "Choose
  language".
- The message goes away when a later frame is answered (with text or blank),
  and when the person chooses a language in the picker.

## API contract — app ↔ backend

Unchanged endpoints, auth and error shape are as in the overlay design. Only
the changes are listed.

### `GET /v1/languages`

Each source gains `detectable`. Targets are unchanged. An older app ignores
the new field.

```json
{
  "sources": [
    {"code": "ml-IN", "name": "Malayalam", "detectable": true},
    {"code": "ja-JP", "name": "Japanese", "detectable": true}
  ],
  "targets": [{"code": "en-IN", "name": "English"}]
}
```

### `POST /v1/frames/translate`

Multipart form: `image` (as today), `target_language` (required, as today),
`source_language` (**optional**; absent or empty means "detect").

Order of work:

1. app token (overlay design D10);
2. the upload; one `frame.received` log line;
3. languages: the target, and the source when one is sent, against
   configuration (400 `unsupported_language`, no provider call);
4. **with a source:** as today — the source's allowance, its reader, blank
   check, translation. No detection, and no `detection.*` log line.
5. **without a source:**
   1. no detectable language configured → 422 `language_not_detected`, no
      provider called at all;
   2. a slot in the detection reader's allowance (D4), then the detection
      reader reads the frame;
   3. no text read → the blank answer below, 200;
   4. the detector places the text (D2), or 422 `language_not_detected`
      with no translation call;
   5. the detected language's own reader, when it is a different entry (D3),
      after a slot in its own allowance;
   6. translation through the cache, as today.

New error:

- **422 `language_not_detected`** — no source was sent and no detectable
  language matches the frame, or none is configured. Message names the
  reason for an operator ("no source language is marked detectable", "the
  text matches none of the detectable languages").

Existing errors keep their codes. `google_vision` timeouts answer 504
`recognition_timeout`; Google failures, or a missing `GOOGLE_CLOUD_API_KEY`,
answer 502 `provider_error`, as Sarvam's do.

200 body — one new field, `source_language`, every other field unchanged:

```json
{
  "recognized_text": "東京駅はこちらです",
  "translated_text": "Tokyo Station is this way",
  "region_hint": {"x": 0.08, "y": 0.41, "width": 0.84, "height": 0.17},
  "cached": false,
  "source_language": "ja-JP"
}
```

`source_language` is the code as configuration spells it: the one sent, or
the one detected. For a blank frame sent with a source it is that source. For
a blank frame sent without one it is `null`, because no language was used;
both texts are `""` and `region_hint` is `null`, as today.

## Configuration shape

`backend/config/defaults/languages.json` after this epic:

```json
{
  "sources": [
    {"code": "ml-IN", "name": "Malayalam", "detectable": true,
     "recognition_provider": "sarvam-parse",
     "translation_provider": "sarvam-translate"},
    {"code": "ja-JP", "name": "Japanese", "detectable": true,
     "recognition_provider": "google-vision",
     "translation_provider": "google-translate"}
  ],
  "targets": [{"code": "en-IN", "name": "English"}],
  "detection": {"recognition_provider": "google-vision"},
  "providers": {
    "sarvam-parse":         {"kind": "sarvam_parse"},
    "sarvam-translate":     {"kind": "sarvam_translate", "model": "mayura:v1"},
    "sarvam-translate-alt": {"kind": "sarvam_translate", "model": "sarvam-translate:v1"},
    "google-vision":        {"kind": "google_vision"},
    "google-translate":     {"kind": "google_translate"}
  }
}
```

Rules `app.languages.parse_language_config` enforces (the admin endpoint
refuses a file that breaks one, with 400 naming the problem):

- every provider's `kind` is one the backend knows (the kind registry below);
- a source's `recognition_provider` names a reading kind and its
  `translation_provider` a translating kind;
- `detectable` is `true` or `false` when present; absent means `false` (D6);
- `detection.recognition_provider`, when present, names an entry whose kind
  reads without a language; a file with any detectable source must have one.

**The kind registry** — `app/providers/__init__.py`, one table, the only
place that lists kinds:

| Kind | Role | Allowance it draws on | Reads without a language |
|---|---|---|---|
| `sarvam_parse` | reading | `recognition_per_minute` | no |
| `sarvam_translate` | translation | — | — |
| `google_vision` | reading | `google_vision_per_minute` | yes |
| `google_translate` | translation | — | — |

Each row also names the client class that serves it; `app.recognition` and
`app.translation` build clients from this table instead of naming Sarvam.

`backend/config/defaults/budget.json` gains `"google_vision_per_minute": 60`.
The admin budget endpoint accepts it as an optional whole number of at least 1.

Environment: `GOOGLE_CLOUD_API_KEY` (secret, optional to start the service;
without it Japanese and "Detect" answer 502 `provider_error`).

## Contract with Google Cloud (backend side only)

- **Reading** — `POST https://vision.googleapis.com/v1/images:annotate`,
  header `X-Goog-Api-Key`, JSON
  `{"requests": [{"image": {"content": "<base64 crop>"},
  "features": [{"type": "TEXT_DETECTION"}],
  "imageContext": {"languageHints": ["ja"]}}]}`. `languageHints` carries the
  language part of the source code when a source is known, and is left out
  for detection. Synchronous. The answer's `responses[0]` carries
  `textAnnotations[0].description` (the whole text), `textAnnotations[0].locale`
  (Vision's language guess, used by D2's fallback) and
  `fullTextAnnotation.pages[].blocks[].boundingBox.vertices` (pixels of the
  uploaded image). An empty `responses[0]` means no text: the blank frame. A
  `responses[0].error` is a `provider_error`. Timeout: 8 seconds, overridable
  by the entry's `timeout_seconds`.
- **Translation** — `POST https://translation.googleapis.com/language/translate/v2`,
  header `X-Goog-Api-Key`, JSON
  `{"q": "<text>", "source": "ja", "target": "en", "format": "text"}`. The
  answer carries `data.translations[0].translatedText`. Language codes are
  the language part of the configured BCP-47 code (`ja-JP` → `ja`,
  `en-IN` → `en`). Input is cut at 5,000 characters with one warning line, as
  Sarvam's client does at its cap. Timeout: 10 seconds.

Both clients are tested with respx only; no test calls Google.

## Logged events

The overlay design's events stay. New events (names are part of the
contract; the system test cases read them):

| Event | When | Carries |
|---|---|---|
| `frame.received` | a frame upload is read | `source_language` (the code, or `null` for "Detect"), `target_language`, `image_bytes` |
| `recognition.call` | a Vision call goes out (as for Sarvam today) | provider entry name, `purpose` (`detection` or `reading`) |
| `translation.call` | a Google translation goes out (as for Sarvam) | provider entry name |
| `detection.detected` | the detector placed a frame | `language` (e.g. `ja-JP`), `provider` (the reader), `letters`, `share` |
| `detection.failed` | the detector could not place a frame | `reason` (`no_detectable_language` or `no_match`), `provider` when a reader was called, `scripts` seen (e.g. `["Hangul"]`) |
| `detection.no_text` | the detection reader read nothing | `provider` |
| `google_vision.deferred` | Google's allowance holds a request | current wait depth |

No line carries image bytes, recognised text, or a key.

## Task 1 — Detectable flag and provider kinds in the languages configuration (#104)

Depends on nothing.

- `backend/app/providers/__init__.py`: the kind registry (table above) with
  the two Sarvam rows only. A row names its role, its allowance field, and
  whether it reads without a language. The client class column arrives with
  Task 3.
- `backend/app/languages.py`: `Provider.kind` checked against the registry
  in `_parse_providers` ("provider mystery-ocr has kind no_such_kind, which
  this backend does not know"). `_parse_sources` checks roles (a reading
  entry for `recognition_provider`, a translating one for
  `translation_provider`) and reads `detectable` (boolean, default `false`;
  a non-boolean is refused). `SourceLanguage` gains `detectable: bool`.
  `LanguageConfig` gains `detectable_sources()`. `picker_payload()` adds
  `detectable` to each source.
- `backend/config/defaults/languages.json`: Malayalam gains
  `"detectable": true`. No Japanese yet.
- The admin endpoint needs no change: it already refuses whatever
  `parse_language_config` refuses, and stores nothing then.
- Tests: `test_languages.py` (unknown kind refused, wrong role refused,
  flag defaults to false, flag in the payload), `test_admin.py` (the DS-3
  shape refused and the configuration in force unchanged). Update the tests
  that assert the exact payload.

## Task 2 — Japanese provider client (#105)

Depends on the detectable flag task.

- `backend/app/settings.py`: `google_api_key` from `GOOGLE_CLOUD_API_KEY`.
- Move `Region`, `TextBlock`, `Recognition` and `region_hint` out of
  `sarvam_parse.py` into `backend/app/providers/recognition_result.py`, so
  both readers return one type. `sarvam_parse.py` imports them from there and
  re-exports them, so existing imports still work. `Recognition.job_id`
  becomes optional (Vision has no job); `Recognition` gains `locale: str | None`.
- `backend/app/providers/google_vision.py`: `GoogleVisionClient`, shaped like
  `SarvamParseClient`: `from_provider_entry(name, entry, settings)`,
  `recognize(image, *, language: str | None, ...)`. `language=None` sends no
  `languageHints`. Builds `TextBlock`s from the blocks' vertices and the
  region hint with the shared `region_hint`. Logs `recognition.call` with
  the entry name. Errors as in the Google contract above; the key only in
  the header.
- `backend/app/providers/google_translate.py`: `GoogleTranslateClient`,
  shaped like `SarvamTranslateClient` (`from_provider`, `translate(...)`),
  logging `translation.call`.
- Nothing calls either client yet.
- Tests: `test_google_vision.py`, `test_google_translate.py` with respx:
  success, blank answer, provider error, timeout, missing key, and the key
  absent from every captured log line.

## Task 3 — Recognition and translation choose the provider by its kind, and Japanese is shipped (#106)

Depends on the Japanese provider client task.

- Registry: add the two Google rows, and fill the client class column for
  all four.
- `backend/app/recognition.py`: `recognition_client_for(source, settings)`
  builds the client the entry's kind names, from the registry, and returns it
  with the name of the allowance it draws on. Add
  `recognition_client_for_entry(provider, settings)` for Task 4's detection
  reader. A `RecognitionClient` Protocol (`recognize(...) -> Recognition`)
  replaces the `SarvamParseClient` return type.
- `backend/app/translation.py`: `_client_for` builds from the registry, with
  a `TranslationClient` Protocol.
- `backend/app/budget.py`: add `google_vision_budget(settings)` (field
  `google_vision_per_minute`, default 60, event `google_vision.deferred`).
  `app.main.create_app` holds the allowances in
  `app.state.budgets: dict[str, RateBudget]` keyed by field name;
  `budget_for(request, field)` returns one. Keep
  `app.state.recognition_budget` pointing at the Sarvam one, which existing
  tests use.
- `backend/app/routes/frames.py`: take the slot from the allowance the
  source's reader names, instead of always Sarvam's.
- `backend/app/routes/admin.py`: accept `google_vision_per_minute` as an
  optional count.
- `backend/config/defaults/languages.json`: add Japanese and the two Google
  entries, as in the configuration shape (without `detection`, which is
  Task 4's). Japanese is `"detectable": true`. Until Task 4 ships,
  detectable languages are not used for anything.
- `backend/config/defaults/budget.json`: add `google_vision_per_minute: 60`.
- Deployment: `deploy/compose.yaml` passes `GOOGLE_CLOUD_API_KEY:
  ${GOOGLE_CLOUD_API_KEY:-}` (optional, like `APP_TOKEN`).
  `.github/workflows/backend-deploy.yml` passes the secret of the same name
  through, and includes it in the one-line check. `docs/deployment.md` and
  `README.md` list it in their tables.
- Tests: a Japanese frame with a source of `ja-JP` goes to Vision and Google
  translation; a Malayalam one still goes to Sarvam; an operator remapping
  Malayalam translation to `google-translate` is obeyed on the next request;
  the cache keys differ per entry; a Japanese frame draws on Google's
  allowance, not Sarvam's.

## Task 4 — Source language detector (#107)

Depends on the detectable flag task and the provider-choice task.

- `backend/app/languages.py`: parse the top-level `detection` object into
  `LanguageConfig.detection_provider: Provider | None`, with the rules in the
  configuration shape (reads without a language; required when any source is
  detectable).
- `backend/config/defaults/languages.json`: add
  `"detection": {"recognition_provider": "google-vision"}`.
- `backend/app/detection.py` (new): `detect_source(recognition, config) ->
  Detection` — a pure function, no calls. It returns either the
  `SourceLanguage` detected or a failure with its reason. It holds the
  script table (`ja`: Hiragana, Katakana, Han; `ml`: Malayalam) and the
  rule of D2 (most letters, at least 60%, Vision's `locale` fallback for a
  language with no table entry). Scripts come from Unicode ranges:
  Hiragana U+3040–309F, Katakana U+30A0–30FF and U+31F0–31FF, Han
  U+4E00–9FFF and U+3400–4DBF, Malayalam U+0D00–0D7F, Hangul U+AC00–D7AF and
  U+1100–11FF (named only so the failure line can say what it saw). Letters
  are `str.isalpha()` characters.
- Also `async def detect_frame(upload, config, settings, budgets) ->
  DetectedFrame`: refuses with `language_not_detected` before any call when
  no source is detectable, takes the detection reader's slot, reads with
  `language=None`, and returns the blank result, the detected language with
  its recognition, or the failure. It writes exactly one of
  `detection.detected`, `detection.failed`, `detection.no_text`.
- `backend/app/errors.py` needs nothing; the 422 is an `ApiError` raised in
  `detection.py` via one helper, `language_not_detected(reason)`.
- Nothing calls `detect_frame` yet.
- Tests: `test_detection.py` — Japanese kana, kanji-only, Japanese with Latin
  letters, Malayalam, Hangul (fails), a language not detectable never
  returned, none detectable (no call made; respx asserts zero routes hit),
  blank, exactly one log line each with no text or key in it.

## Task 5 — Frame translation endpoint detects a missing source and names the language used (#108)

Depends on the detector task.

- `backend/app/uploads.py`: `source_language` becomes optional
  (`FrameUpload.source_language: str | None`). An absent or empty field is
  `None`. `target_language` stays required.
- `backend/app/routes/frames.py`: log `frame.received`; then the order of
  work in the API contract. With a source: unchanged, plus
  `source_language` in the answer. Without: `detect_frame`, then D3's second
  reading when the detected language's reader is a different entry (reuse
  the recognition when it is the same entry), then translation. `_answer`
  gains `source_language`.
- `require_configured_pair` is split at the call site: the target is always
  checked, the source only when sent.
- Tests in `test_frames.py`: every scenario in the failure-mode table below
  that names this task, with respx; an answer to a request with a source
  still has all four old fields, unchanged; no translation route hit on a
  `language_not_detected`.

## Task 6 — Frame request with no source and the language used in the answer (#109)

Depends on the frame translation endpoint task.

- `Languages.kt`: `LanguagePair.source` becomes `String?`; `null` means
  "Detect". `LanguagePair.Default` stays Malayalam to English in this task.
- `LanguageChoiceStore.kt`: writes `detect` for a `null` source, and reads
  `detect` back as `null` (D7). Nothing stored still gives
  `LanguagePair.Default`.
- `BackendFrameTranslator.kt`: leaves out the `source_language` part when the
  source is `null`. On a non-200 it reads the error body's `code`; for
  `language_not_detected` it throws `LanguageNotDetected` (new, a subclass
  of `IOException` in `FrameTranslator.kt`), so every existing catch of an
  `IOException` is unchanged. `parseFrameTranslation` reads the optional
  `source_language` into `FrameTranslation.sourceLanguage: String?` (missing
  or null → null, so an older backend still works).
- `ui/LanguagePickerSheet.kt` `LanguageBar`: compiles against the nullable
  source, naming it with the new `languages_detect` string ("Detect"). Nothing
  can select `null` yet.
- Tests: `BackendFrameTranslatorTest` (no source part sent; the new field
  read; 422 with the code throws `LanguageNotDetected`; a 422 without it and
  a 429 throw a plain `IOException`), `LanguageChoiceStoreTest` (round trip of
  `detect`, an old stored `ml-IN` still read).

## Task 7 — Detect as the default source in the picker (#110)

Depends on the frame request task.

- `Languages.kt`: `LanguagePair.Default` becomes source `null`, target
  `en-IN` (D7). `LanguageOption` gains `detectable: Boolean = false`, read by
  `parseCatalogue` from the optional `detectable` field.
- `ui/LanguagePickerSheet.kt`: under "Translate from", a "Detect" row first
  (tag `LanguagePickerTags.DETECT = "picker.source.detect"`), chosen when the
  source is `null`, then the configured sources as today. Choosing it calls
  `onChoose(pair.copy(source = null))`. The empty-list notice stays as it is.
  `LanguageBar` shows "Detect → English".
- `strings.xml`: `languages_detect` (from Task 6) is reused.
- Tests: `LanguagePickerSheetTest` (Detect first and chosen on a fresh
  state; choosing a language then Detect), `LanguageSelectionTest` (fresh
  install starts on Detect; a stored `ml-IN` kept), `MainActivityTest`
  (Detect survives recreating the activity), `BackendLanguageCatalogueTest`
  (flag parsed, missing flag is false).

## Task 8 — Overlay label naming the language used (#111)

Depends on the frame request task.

- `TranslatedOverlayState.kt`: `TranslatedOverlay` gains
  `sourceLanguage: String?`, taken from the translation in `show`, kept
  through `reanchor`, cleared with the overlay on a blank wall.
- `ui/TranslatedOverlay.kt`: `TranslatedOverlayLayer(overlay, languageName:
  (String) -> String, ...)` draws, inside the same backing, a small line
  above the translation with `overlay_source_label` ("From %1$s") — tag
  `TranslatedOverlayTags.LABEL = "overlay.label"`. No code, no label.
- `ui/MainScreen.kt`: passes `languages.catalogue::nameOf`.
- Tests: `TranslatedOverlayStateTest` (label kept through reanchor and
  failure, cleared on blank), `TranslatedOverlayTest` (label shows the name,
  an unknown code shows the code).

## Task 9 — Could-not-detect message with a way to open the picker (#112)

Depends on the frame request task and the Detect-in-the-picker task.

- `TranslatedOverlayState.kt`: `notDetected: Boolean` state. A new
  `failed(failure: Throwable)` sets it only for `LanguageNotDetected`;
  `show` (any answer, blank or not) clears it; `dismissNotDetected()` clears
  it. The overlay itself is untouched by `failed`.
- `ui/CameraPreview.kt`: a new `onFailed: (Throwable) -> Unit` parameter,
  passed as the refresh loop's `onCycleFailed` (still logging, as today).
- `ui/MainScreen.kt`: a `notDetected: Boolean` and `onChooseLanguage`
  parameter. When true, a bar at the bottom of the camera view (tag
  `MainScreenTags.NOT_DETECTED`) shows `not_detected_message` and a button
  `not_detected_choose` that opens the picker.
- `MainActivity.kt`: wires `overlay::failed`, and clears the message when
  the person chooses a language.
- `strings.xml`: `not_detected_message` ("Mirror could not tell which
  language this is."), `not_detected_choose` ("Choose language").
- Tests: `TranslatedOverlayStateTest` (only `LanguageNotDetected` sets the
  flag; a timeout does not; next answer clears it; overlay kept),
  `MainScreenTest` (message and button shown; the button opens the picker).

## Task 10 — The phone finds Japanese text (#113)

Depends on nothing.

- `app/gradle/libs.versions.toml`: `mlkit-text-recognition-japanese`, same
  version reference as the Latin library. `app/app/build.gradle.kts`:
  `implementation(libs.mlkit.text.recognition.japanese)`.
- `CameraTextAnalyzer.kt`: `openRecognizers: () -> List<TextRecognizer>`
  (the Latin and the Japanese recognizer) replaces `openRecognizer`. Each
  frame goes through both, one after the other; the rectangles of both are
  joined and handed to the tracker once, after both finish. A failure of one
  counts as no text from that one. The image is closed once, after both.
  `close()` closes both. What the recognizers read is still thrown away.
- Tests: `CameraTextAnalyzerTest` with two fake recognizers (rectangles
  joined; one failing still passes the other's; tracker told once per
  frame).
- The PR body states the debug APK size before and after.

## Task 11 — Test data loader (#115)

Depends on the detectable flag task and the provider-choice task.

- `backend/scripts/test_data.py`:
  - What a set loads into is decided by its records, not its number:
    records with `source_languages` are a languages set, records with a
    budget field are a budget set, and anything else is tester-side. This
    epic's DS-3 is a languages file the backend must refuse, so the
    `CONFIG_OF_SET` number table (which maps DS-3 to the budget) must go.
    The overlay epic's data still loads the same way.
  - `LANGUAGE_FIELDS` gains `detectable`; `languages_payload` writes each
    source's `detectable` (missing from the record: `false`).
  - `PROVIDER_ENTRIES` gains `("recognition", "japanese") → "google-vision"`
    and `("translation", "japanese") → "google-translate"`.
    `EXTRA_LANGUAGE_NAMES` needs no Japanese: the shipped file names it.
  - The payload copies the shipped `detection` object when the shipped file
    has one (it will from the detector task on). So sets with detectable
    languages are accepted, and `none-detectable` is too.
- Environment the cases run in (`run_on: epic`): the tester runs the backend
  from `factory/epic-102` with `SARVAM_API_KEY`, `GOOGLE_CLOUD_API_KEY` and
  `ADMIN_TOKEN` set (`uv run --project backend uvicorn app.main:app` or the
  Docker image), and installs the `systemTest` app flavour built with
  `-Pmirror.systemTestBackendUrl=<that backend>`. The loader reaches it with
  `BACKEND_URL` and `ADMIN_TOKEN`, as today.
- `unload` is unchanged: removing every override restores the shipped file.
  Repeating `load` writes the same whole file, so it is idempotent.
- Tests: `test_test_data.py` — every DS-2 record of this epic becomes a file
  `parse_language_config` accepts; DS-3 and DS-4 are refused as tester-side;
  the overlay epic's data directory still loads.

## Failure modes, per spec scenario

| Scenario | What happens | Task |
|---|---|---|
| Japanese sign without a source | Vision reads, kana/kanji → `ja-JP`, Vision's reading reused, Google translation; `source_language: "ja-JP"` | 5 |
| Malayalam sign without a source | Vision reads, Malayalam script → `ml-IN`, Sarvam reads again (D3), Sarvam translation | 5 |
| Only detectable languages are considered | A language marked not detectable is left out of the count; Japanese text then matches nothing → 422 | 4 |
| Source given by the person | No detection line; the source's reader; `source_language` is the source sent | 5 |
| Source given that is not detectable | Served as today: the flag matters only to detection | 5 |
| Unreadable script | Vision reads Hangul, no match → 422 `language_not_detected`, `detection.failed` with `scripts: ["Hangul"]`, no translation call | 4, 5 |
| No detectable language configured | 422 before any call; `detection.failed` `reason: no_detectable_language` | 4, 5 |
| A frame with no text | Vision reads nothing → 200 blank, `source_language: null`, no message on the phone | 5, 9 |
| Operator reads a detection | One `detection.detected` line with `language: ja-JP` | 4 |
| Google key missing | 502 `provider_error` for Japanese and for "Detect"; Malayalam with a source still works | 2, 3 |
| Google slow or down | 504 or 502; the phone keeps the last overlay and shows no message | 2, 9 |
| Google's allowance spent | 429 `budget_exhausted`, as for Sarvam; Sarvam's allowance untouched | 3 |
| Picker payload lists detectability | `detectable` on each source | 1 |
| Unknown provider kind refused | 400 from the admin endpoint; override not written | 1 |
| Japanese is shipped / added by configuration | Shipped file, or the admin endpoint, read on the next request | 3, 4 |
| Provider changed for a language | Kind registry builds the client per request | 3 |
| Older app keeps working | Source sent; every old field unchanged; an extra field it ignores | 5 |
| Fresh install / earlier choice kept / Detect survives a restart | D7 | 6, 7 |
| Japanese detected / person overrides | Label from the answer's `source_language` | 8 |
| Detection fails / message clears | D10 | 9 |
| Backend call times out | No message, overlay and label kept | 8, 9 |
| Japanese text is found on the phone | Two on-device models, rectangles joined (D8) | 10 |
| Mixed-script frame | Whichever detectable language has the most letters, if at least 60% | 4 |

## Rollout order and rollback

- Tasks merge onto `factory/epic-102` in the order of `tasks.md`; each leaves
  the branch releasable. Until the endpoint task, nothing a client can send
  behaves differently, apart from the new `detectable` field in the
  languages list.
- The app tasks need the endpoint task on the backend they talk to. An app
  from this epic against an older backend: a "Detect" request is refused
  with 400 `invalid_request` and the overlay stays empty, with no message.
  So the backend goes to staging before, or with, the app, which the single
  integration merge of this epic guarantees.
- Before gate GS: the operator creates the Google Cloud project, enables
  Cloud Vision and Cloud Translation, creates an API key limited to those two
  APIs, and stores it as the `GOOGLE_CLOUD_API_KEY` secret of the `staging`
  environment. Without it, the backend still deploys, but Japanese and
  "Detect" answer 502.
- An override languages file already on staging has no `detectable` flags,
  so detection is off there until it is removed or updated (D6). The data
  loader's `load` removes overrides first.
- Rollback: switch detection off with no release by storing a languages file
  with no detectable source. Remove Japanese the same way. A full rollback is
  reverting the epic's integration merge; the stored `detect` choice on a
  phone then reads as an unknown source code, which the old app sends and
  the old backend refuses with 400 until the person picks a language. That
  is acceptable for a rollback, and the reason the backend half must not be
  rolled back alone while the new app is in use.

## Open questions

- Vision's reading of Malayalam is used only to place the frame (D3), so its
  quality does not reach the person. If it turns out too poor to place
  Malayalam reliably, the fix is a script table change, not a design change.
- Vision's latency on a small crop is expected to be about one second; the
  first system test run on the epic branch measures it. The 8-second
  timeout is configuration.
