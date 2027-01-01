# Tasks — detect the source language

Epic: genai-jerry/mirror#102. One task is one pull request, ordered so every
merge onto the epic branch leaves it releasable. The backend comes first
because it owns the contract the app consumes: the languages configuration
learns the detectable flag and the new provider kind, the Japanese provider
is built and wired in, the detector is built, and only then does the frame
translation endpoint accept a request with no source language. The app
follows in the same order: first it can send a frame with no source and read
the language used from the answer, then the picker offers "Detect", then the
overlay shows the label and the could-not-detect message. The one task that
depends on nothing else is making the phone find Japanese text on screen.

The design (gate G2) chooses the Japanese provider, decides whether that
provider detects the language itself or the backend runs a separate script
check first, and decides how the phone's text finder learns Japanese. The
tasks below say what each pull request must make true, not how.

Sub-issue numbers live in each task's section below.

## Dependency order

```mermaid
graph TD
  A[the detectable flag and the provider kinds in the languages configuration] --> B[the Japanese provider client]
  B --> C[recognition and translation choose the provider by its kind, and Japanese is shipped]
  A --> D[the source language detector]
  C --> D
  D --> E[the frame translation endpoint detects a missing source and names the language used]
  E --> F[the frame request with no source and the language used in the answer]
  F --> G[Detect as the default source in the picker]
  F --> H[the overlay label naming the language used]
  F --> I[the could-not-detect message with a way to open the picker]
  G --> I
  J[the phone finds Japanese text]
```

## Task 1 — Detectable flag and provider kinds in the languages configuration

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #104
- Depends on: nothing
- Serves scenarios:
  - language-configuration / Picker payload lists detectability
  - language-configuration / Unknown provider kind refused
  - language-configuration / Adding a new source language (the flag rides along)
  - language-configuration / Provider changed for a language (unchanged, carried through)
  - source-language-detection / Only detectable languages are considered (the configuration half)

The languages configuration gains a per-source flag saying whether that
language may be detected, and the languages list the app fetches carries it
for each source language. The configuration names the provider kinds the
backend knows, so a languages file naming a kind it does not know is refused
by the admin endpoint and the configuration in force does not change. The
shipped file keeps Malayalam as it is today, marked detectable. Existing
requests, the Sarvam providers and the admin endpoint behave as they do
today.

## Task 2 — Japanese provider client

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #105
- Depends on: Task 1 (the detectable flag and the provider kinds in the
  languages configuration)
- Serves scenarios:
  - source-language-detection / Japanese sign without a source (the reading and translating half)
  - language-configuration / Japanese added by configuration (the provider half)

A new module in the providers package, of the kind the design chooses, that
reads Japanese text from a cropped image and translates it into English. Its
account key comes from the environment through the backend's settings, like
the Sarvam key, and appears in no log line and no response body. Its calls
are logged under the provider entry's name, like Sarvam's. Every test fakes
the provider's HTTP calls; none reaches it for real. Nothing calls the new
module yet; the next task wires it in.

## Task 3 — Recognition and translation choose the provider by its kind, and Japanese is shipped

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #106
- Depends on: Task 2 (the Japanese provider client)
- Serves scenarios:
  - language-configuration / Japanese is shipped
  - language-configuration / Japanese added by configuration (end to end, with a source sent)
  - language-configuration / Provider changed for a language (a source may move to the new kind)
  - translate-proxy-service / Successful translation request (for Japanese, with a source sent)

The recognition and translation steps pick the client for a source language
from the kind of the provider entry the configuration maps it to, so an
operator who maps a language to the new kind is served by it on the next
request with no restart. The new provider's calls are limited the way the
design says, beside the recognition allowance that counts Sarvam calls today.
Japanese (`ja-JP`) is added to the shipped languages file with the new
provider, marked detectable, so a frame sent with a source of Japanese is
read and translated to English. The translation cache keys stay distinct per
provider entry, as today.

## Task 4 — Source language detector

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #107
- Depends on: Task 1 (the detectable flag and the provider kinds in the
  languages configuration), Task 3 (recognition and translation choose the
  provider by its kind, and Japanese is shipped)
- Serves scenarios:
  - source-language-detection / Only detectable languages are considered
  - source-language-detection / No detectable language configured (the detector refuses before any call)
  - source-language-detection / Unreadable script (the detector reports the failure)
  - source-language-detection / Operator reads a detection

A backend module that, given one cropped frame, names the source language
among the languages the configuration marks detectable, or reports that it
could not. It never answers with a language detection is switched off for.
When no language is detectable it reports the failure without calling any
provider. Each detection writes one log line naming the detected language or
the failure, with no image data and no key in it. How it detects is the
design's decision. Nothing calls the detector yet; the frame translation
endpoint does in the next task.

## Task 5 — Frame translation endpoint detects a missing source and names the language used

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #108
- Depends on: Task 4 (the source language detector)
- Serves scenarios:
  - source-language-detection / Japanese sign without a source
  - source-language-detection / Malayalam sign without a source
  - source-language-detection / Source given by the person
  - source-language-detection / Source given that is not detectable
  - source-language-detection / Unreadable script (end to end: the error, and no translation call)
  - source-language-detection / No detectable language configured (end to end)
  - source-language-detection / A frame with no text is not a failure
  - translate-proxy-service / Successful translation request (the answer names the source sent)
  - translate-proxy-service / Request without a source language
  - translate-proxy-service / Older app keeps working
  - language-configuration / Japanese added by configuration (end to end, with no source sent)

The frame translation endpoint accepts a request with no source language.
When one is sent, the backend trusts it, skips detection and works as today.
When none is sent, the backend detects the source before reading the text.
The answer gains a field naming the source language used, detected or sent,
and keeps every field an older app reads today. When the detector cannot
place the frame, the endpoint answers with its own error code and no
translation provider is called. A frame with no text in it is answered with
the empty answer of today, never with the could-not-detect error. The image
stays in request memory and is discarded with the response.

## Task 6 — Frame request with no source and the language used in the answer

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #109
- Depends on: Task 5 (the frame translation endpoint detects a missing
  source and names the language used)
- Serves scenarios:
  - detect-mode-picker / Detect chosen (the request half)
  - detect-mode-picker / Person overrides detection (the request half)
  - translate-proxy-service / Request without a source language (the app side)

The app's language choice may have no source language. When it has none,
the frame request carries only the target language; when it has one, the
request carries both, as today. The app reads the language used from the
frame answer and keeps it with the translation. The app tells the
could-not-detect error apart from every other failure by its code, and
hands that difference on; what the screen does with it is a later task. No
screen changes in this task: the picker still offers the languages it
offers today, and nothing on screen selects an empty source yet.

## Task 7 — Detect as the default source in the picker

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #110
- Depends on: Task 6 (the frame request with no source and the language
  used in the answer)
- Serves scenarios:
  - detect-mode-picker / Fresh install
  - detect-mode-picker / Earlier choice kept after the update
  - detect-mode-picker / Detect chosen (end to end)
  - detect-mode-picker / Detect survives a restart
  - detect-mode-picker / Person overrides detection (the picker half)
  - language-configuration / Adding a new source language (the app side, unchanged)

The picker lists "Detect" first among the source choices, with the
configured source languages below it as manual choices, and shows it as
chosen when it is. A fresh install starts with "Detect" as the source. A
person who chose a source language before this change keeps that choice
after the update. Choosing "Detect" is kept on disk like any other choice,
so it survives closing the app. The picker reads each source language's
detectable flag from the languages list, so a later design can use it; a
language not marked detectable is still offered as a manual choice. The
language bar above the camera names "Detect" when it is the source.

## Task 8 — Overlay label naming the language used

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #111
- Depends on: Task 6 (the frame request with no source and the language
  used in the answer)
- Serves scenarios:
  - detect-mode-picker / Japanese detected
  - detect-mode-picker / Person overrides detection (the label half)
  - camera-translate-capture / Text detected and translated
  - camera-translate-capture / Overlay stays while refresh is pending (unchanged, with the label)
  - camera-translate-capture / Backend call times out (unchanged, with the label)

The overlay shows, beside each translation, a label naming the source
language the backend reports for it, whether detected or chosen by the
person. The name comes from the languages list the picker already holds; a
code the list does not name is shown as the code. The label moves with the
overlay, stays with it while a refresh is pending or a call fails, and
clears with it on a blank frame.

## Task 9 — Could-not-detect message with a way to open the picker

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #112
- Depends on: Task 6 (the frame request with no source and the language
  used in the answer), Task 7 (Detect as the default source in the picker)
- Serves scenarios:
  - detect-mode-picker / Detection fails
  - detect-mode-picker / Message clears on the next success
  - camera-translate-capture / Language could not be detected
  - camera-translate-capture / Backend call times out (every other failure still shows no message)

When the backend answers that the language could not be detected, the
camera screen shows a short message saying so, with a way to open the
picker so the person can choose the source by hand. The last translated
overlay, if any, stays on screen beside the message. The message goes away
when a later frame is translated. Every other failure, a timeout, a refused
language or a spent allowance, keeps showing no message, as today. The
message and its button are strings in the app's strings file.

## Task 10 — The phone finds Japanese text

- [x] Status: done
- Repo: genai-jerry/mirror
- Sub-issue: #113
- Depends on: nothing
- Serves scenarios:
  - camera-translate-capture / Japanese text is found on the phone

The on-device text finder finds the region of Japanese text in the camera
view as well as it finds Malayalam text today, so a Japanese sign is cropped
and sent to the backend. How it learns Japanese, and what that does to the
app's size, is the design's decision; this task carries it out. What the
finder reads is still thrown away: only its rectangles are used. The finder
keeps finding Malayalam text as it does today.

## Task 11 — Test data loader (#115)

- [x] Status: implemented
- Repo: genai-jerry/mirror
- Sub-issue: #115
- Depends on: Task 1 (the detectable flag and the provider kinds in the languages configuration), Task 3 (recognition and translation choose the provider by its kind, and Japanese is shipped)
- Serves scenarios: none (system test support)

Make `backend/scripts/test_data.py` load this epic's data sets (DS-2 language configuration sets, with the detectable flag and the Japanese provider) into a running backend and remove them again, idempotently. DS-1, DS-3 and DS-4 are tester-side. Exempt from the ~10-task cap.

## Scenario coverage

Every scenario in `specs/` maps to at least one task:

| Capability | Scenario | Covered by |
|---|---|---|
| source-language-detection | Japanese sign without a source | the frame translation endpoint detects a missing source (with the Japanese provider client and the detector) |
| source-language-detection | Malayalam sign without a source | the frame translation endpoint detects a missing source |
| source-language-detection | Only detectable languages are considered | the source language detector; the detectable flag in the languages configuration |
| source-language-detection | Source given by the person | the frame translation endpoint detects a missing source |
| source-language-detection | Source given that is not detectable | the frame translation endpoint detects a missing source |
| source-language-detection | Unreadable script | the source language detector; the frame translation endpoint detects a missing source |
| source-language-detection | No detectable language configured | the source language detector; the frame translation endpoint detects a missing source |
| source-language-detection | A frame with no text is not a failure | the frame translation endpoint detects a missing source |
| source-language-detection | Operator reads a detection | the source language detector |
| detect-mode-picker | Fresh install | Detect as the default source in the picker |
| detect-mode-picker | Earlier choice kept after the update | Detect as the default source in the picker |
| detect-mode-picker | Detect chosen | the frame request with no source; Detect as the default source in the picker |
| detect-mode-picker | Detect survives a restart | Detect as the default source in the picker |
| detect-mode-picker | Japanese detected | the overlay label naming the language used |
| detect-mode-picker | Person overrides detection | Detect as the default source in the picker; the frame request with no source; the overlay label naming the language used |
| detect-mode-picker | Detection fails | the could-not-detect message with a way to open the picker |
| detect-mode-picker | Message clears on the next success | the could-not-detect message with a way to open the picker |
| language-configuration | Adding a new source language | the detectable flag and the provider kinds in the languages configuration; Detect as the default source in the picker |
| language-configuration | Picker payload lists detectability | the detectable flag and the provider kinds in the languages configuration |
| language-configuration | Japanese is shipped | recognition and translation choose the provider by its kind, and Japanese is shipped |
| language-configuration | Provider changed for a language | the detectable flag and the provider kinds in the languages configuration; recognition and translation choose the provider by its kind |
| language-configuration | Japanese added by configuration | the Japanese provider client; recognition and translation choose the provider by its kind; the frame translation endpoint detects a missing source |
| language-configuration | Unknown provider kind refused | the detectable flag and the provider kinds in the languages configuration |
| translate-proxy-service | Successful translation request | recognition and translation choose the provider by its kind; the frame translation endpoint detects a missing source |
| translate-proxy-service | Request without a source language | the frame translation endpoint detects a missing source; the frame request with no source |
| translate-proxy-service | Older app keeps working | the frame translation endpoint detects a missing source |
| camera-translate-capture | Text detected and translated | the overlay label naming the language used |
| camera-translate-capture | Japanese text is found on the phone | the phone finds Japanese text |
| camera-translate-capture | Overlay stays while refresh is pending | the overlay label naming the language used |
| camera-translate-capture | Backend call times out | the overlay label naming the language used; the could-not-detect message with a way to open the picker |
| camera-translate-capture | Language could not be detected | the could-not-detect message with a way to open the picker |
