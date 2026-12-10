## Why

The app reads only Malayalam today, and the person must pick the source language before pointing the camera at anything. A traveller or reader who does not know what script they are looking at cannot use the app at all. The person wants the app to work out the language itself, starting with Japanese and Malayalam.

Sarvam, the only provider the backend calls today, reads and translates Indian languages only. Japanese therefore needs a second provider.

## What Changes

- The frame translation endpoint (`POST /v1/frames/translate`) accepts a request with no source language. The backend then detects the source among the configured detectable languages before it reads the text.
- The frame answer names the source language the backend used: the detected one, or the one the app sent.
- When no detectable language matches, the endpoint answers with its own error code, and no translation provider is called.
- The languages configuration gains a new provider kind, not Sarvam, that reads and translates Japanese. Japanese (`ja-JP`) is added to the shipped languages file with that provider.
- Each source language in the languages configuration says whether it may be detected. The languages list the app fetches carries that flag.
- The app's language picker offers "Detect" as the source and selects it on a fresh install. The configured source languages stay below it as manual choices.
- The overlay shows a label naming the language the backend used.
- When the backend answers that it could not detect the language, the overlay says so and offers to open the picker.

## Capabilities

### New Capabilities

- `source-language-detection`: the backend detects the source language of a frame when the app sends none, and reports a frame it cannot place.
- `detect-mode-picker`: the app defaults to detection, shows the language used, and invites a manual pick when detection fails.

### Modified Capabilities

These capabilities were written by the camera translate overlay epic (`openspec/changes/2-camera-translate-overlay/`). That change is deployed but not archived yet, so `openspec/specs/` is still empty; the deltas below are written against its specs and apply once it is archived.

- `translate-proxy-service`: the frame translation endpoint no longer requires a source language, and its answer names the source language used.
- `language-configuration`: a source language may use a non-Sarvam provider kind, and carries a detectable flag.
- `camera-translate-capture`: the overlay names the language used, and a failed detection is the one failure that shows a message instead of only keeping the last overlay.

## Impact

- **Repository:** genai-jerry/mirror only. No other repository is affected.
- **Backend:** the frames route, the upload reader, the languages module and its shipped configuration, and a new module in the providers package. A detection step runs before recognition when no source is sent.
- **App:** the language picker, the stored language choice, the frame request, the overlay and its strings.
- **App, on-device text finder:** the app finds text regions on the phone with ML Kit's Latin recognizer. Whether it finds Japanese text well enough is unverified; the design (G2) must answer this, and may add ML Kit's Japanese model, which makes the app larger.
- **API:** `source_language` on the frame request becomes optional. The answer gains a field naming the source language used. Requests that send a source keep working as they do today. The languages list gains a per-source detectable flag; an older app ignores it.
- **Deployment:** the new provider needs its own account and API key, set in the backend's environment through `app.settings`, like the Sarvam key. The operator must create it before Japanese works on staging.
- **Rate and cost:** the recognition allowance today counts Sarvam calls only. The design says how the new provider's calls are limited, and what detection adds per frame.

## Non-goals

- Detecting or shipping languages other than Japanese and Malayalam at launch. More languages come by configuration later.
- Removing the manual source choice from the picker.
- Changing the target language choice. It stays manual, and English is the only target at launch.
- Translating Japanese into anything but English at launch.
- Mixed-language frames: one frame is treated as one language.
- Detection on the phone. Detection runs in the backend.

## Data and privacy

- Camera crops of Japanese text go to a new third party: the new provider. Depending on the design, crops sent with "Detect" may also go there before the backend knows their language. The provider and its data terms are named in the design for approval at G2.
- Camera images are still never written to disk. They live in request memory and are discarded with the response.
- The new provider's API key must appear in no log line and no response body, the same rule as the Sarvam key.
- No stored data changes. The translation cache keeps holding text and no image.

## Attachments

None: the issue has no images.

## Interpretations taken

1. "Any language" means any language an operator configures as detectable; the first two shipped are Japanese and Malayalam.
2. The design picks the provider that reads and translates Japanese, and you approve that choice at design approval (G2).
3. The design also decides how detection works: the new provider may detect the language itself, or the backend may run a separate script check first.
4. The manual source choice stays in the picker as a fallback, with "Detect" listed first.
5. "Detect" is selected on a fresh install. A person who already chose a source language keeps that choice after the update.
6. When the app sends a source language, the backend trusts it and skips detection.
7. The overlay label names the language used in every answer, whether detected or chosen by the person.
8. The target language still comes from the person, and is English at launch.
9. When detection fails, the backend answers with its own error code, and the app shows a short message with a way to open the picker.
10. When detection fails, the app keeps the last translated overlay on screen beside that message.
11. A frame with no text in it is not a detection failure: the answer is empty, as it is today, and the app shows no message.
12. A frame is treated as one language; a frame mixing two scripts is detected as whichever the design's detector picks.
13. A source language marked not detectable can still be chosen manually in the picker.
