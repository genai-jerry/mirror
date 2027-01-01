# System test plan — detect the source language

Epic: genai-jerry/mirror#102. Black-box cases a person runs against the assembled epic, from `proposal.md`, `specs/` and `tasks.md` only. Task numbers are the tasks in `tasks.md`. Data sets are in `test-data.md`.

## Scope

These cases prove, on a running backend and a real phone, what the automated suite cannot: pointing the camera at unknown Japanese and Malayalam signs and getting a translation and a label, the manual override, the could-not-detect message, and an operator changing the languages configuration with no release.

Every scenario in `specs/` is covered by a case (see Traceability). The suite is enough for two points: the cache keys staying distinct per provider entry, and the image staying only in request memory. Neither shows to a tester.

## Environment

Cases run as the epic assembles on `factory/epic-102`. The tester needs:
- the **backend** built from `factory/epic-102`, with the Sarvam key and the Japanese provider's key in its environment and `ADMIN_TOKEN` set;
- the **Android app** built from `factory/epic-102` on a physical phone with a camera, pointed at that backend;
- a **second screen** to show DS-1 text full screen, large font, good light;
- access to the backend **log**;
- DS-2 sets loaded with the command in `test-data.md`.

## Test cases

### ST-1: Japanese sign detected with no source chosen
- Covers: source-language-detection/Detection when no source is given/Japanese sign without a source; detect-mode-picker/Language used is shown/Japanese detected; translate-proxy-service/Frame translation endpoint/Request without a source language; camera-translate-capture/Live camera view with translated overlay/Text detected and translated
- Depends on: 3, 5, 6, 8, 10, 11
- Data: DS-1, DS-2
- Execution: manual, automatable
- Preconditions: load `baseline`. Fresh app install, source shows "Detect".
- Steps:
  1. Show DS-1 `japanese-station` on the second screen.
  2. Point the camera at it.
- Expected: an English overlay appears over the text, containing "Tokyo Station", with a label naming Japanese.

### ST-2: Malayalam sign detected with no source chosen
- Covers: source-language-detection/Detection when no source is given/Malayalam sign without a source
- Depends on: 5, 6, 8, 11
- Data: DS-1, DS-2
- Execution: manual, automatable
- Preconditions: load `baseline`. Source is "Detect".
- Steps:
  1. Show DS-1 `malayalam-headline`.
  2. Point the camera at it.
- Expected: an English overlay mentioning rain, with a label naming Malayalam.

### ST-3: Detect is listed first and chosen on a fresh install
- Covers: detect-mode-picker/Detect is the default source/Fresh install; language-configuration/Configurable language list/Adding a new source language
- Depends on: 7, 11
- Data: DS-2
- Execution: manual, automatable
- Preconditions: load `baseline`. Uninstall the app, then install it fresh.
- Steps:
  1. Open the app, then open the language picker.
  2. Read the source list.
  3. Load `ml-only`, reopen the picker, then load `japanese-added` and reopen it.
- Expected: "Detect" is first and selected. Japanese and Malayalam are listed below it as manual choices. Japanese is absent under `ml-only` and present under `japanese-added`, with no app update.

### ST-4: An earlier Malayalam choice survives the update
- Covers: detect-mode-picker/Detect is the default source/Earlier choice kept after the update
- Depends on: 7
- Data: none
- Execution: manual
- Preconditions: an install of the build from before this epic (the deployed staging app), with Malayalam chosen as the source.
- Steps:
  1. Update that install to the build from `factory/epic-102`, without uninstalling.
  2. Open the app and the picker.
- Expected: the source is still Malayalam. "Detect" is offered in the list.

### ST-5: Detect sends no source and survives a restart
- Covers: detect-mode-picker/Detect is the default source/Detect chosen, Detect survives a restart
- Depends on: 6, 7, 11
- Data: DS-1
- Execution: manual, automatable
- Preconditions: source set by hand to Malayalam.
- Steps:
  1. Choose "Detect" in the picker.
  2. Point the camera at DS-1 `japanese-shop` and note the request in the backend log: it names the target language and no source.
  3. Close the app fully and open it again.
- Expected: the source is still "Detect". The request carried only the target language.

### ST-6: Manual pick overrides a wrong detection
- Covers: detect-mode-picker/Manual correction after a wrong guess/Person overrides detection
- Depends on: 6, 7, 8, 11
- Data: DS-1
- Execution: manual
- Preconditions: source "Detect". Backend at `baseline`.
- Steps:
  1. Point the camera at DS-1 `japanese-station`. The label names Japanese.
  2. Open the picker and choose Malayalam.
  3. Point the camera at DS-1 `malayalam-headline`.
- Expected: later frames carry Malayalam as the source (backend log) and the label names Malayalam.

### ST-7: Could-not-detect message and recovery
- Covers: detect-mode-picker/Undetected language prompts a manual pick/Detection fails, Message clears on the next success; camera-translate-capture/Graceful handling of recognition failure/Language could not be detected; source-language-detection/Detection failure is reported/Unreadable script
- Depends on: 5, 9, 11
- Data: DS-1, DS-2
- Execution: manual
- Preconditions: load `baseline`. Source "Detect".
- Steps:
  1. Show `japanese-station`, so an overlay is on screen.
  2. Switch the screen to `unreadable-hangul`.
  3. Tap the offered way to open the picker, then close it.
  4. Switch back to `japanese-station`.
- Expected: after step 2 the previous overlay stays and a short message says the language could not be detected, with a way to open the picker. Step 3 opens the picker. After step 4 the message is gone and the new translation shows.

### ST-8: Other failures show no message
- Covers: camera-translate-capture/Graceful handling of recognition failure/Backend call times out; camera-translate-capture/Live camera view with translated overlay/Overlay stays while refresh is pending
- Depends on: 8, 9
- Data: DS-1
- Execution: manual
- Preconditions: source "Detect", an overlay with its label showing.
- Steps:
  1. Stop the backend (or switch the phone to airplane mode).
  2. Keep the camera on the sign for 15 seconds.
- Expected: the last overlay and its label stay. No could-not-detect message and no other error message appears.

### ST-9: Endpoint detects, and honours a given source
- Covers: source-language-detection/Explicit source still honoured/Source given by the person; translate-proxy-service/Frame translation endpoint/Successful translation request
- Depends on: 5, 11
- Data: DS-2, DS-4
- Execution: manual, automatable
- Preconditions: load `baseline`.
- Steps:
  1. Send DS-4 `no-source-japanese`, then `no-source-malayalam`.
  2. Send DS-4 `source-malayalam`.
- Expected: step 1 answers name ja-JP and ml-IN as the source language used, with the recognised text and a translation. Step 2 names ml-IN, and the log has no detection line for it.

### ST-10: Source given that is not detectable
- Covers: source-language-detection/Explicit source still honoured/Source given that is not detectable; source-language-detection/Detection when no source is given/Only detectable languages are considered
- Depends on: 4, 5, 11
- Data: DS-2, DS-4
- Execution: manual, automatable
- Preconditions: load `japanese-not-detectable`.
- Steps:
  1. Send a Japanese frame with source ja-JP (same fields as DS-4 `source-malayalam`, source changed).
  2. Send DS-4 `no-source-japanese`.
- Expected: step 1 is recognised and translated as Japanese. Step 2 does not answer Japanese as detected: it answers the could-not-detect error or another detectable language.

### ST-11: No detectable language configured
- Covers: source-language-detection/Detection failure is reported/No detectable language configured
- Depends on: 4, 5, 11
- Data: DS-2, DS-4
- Execution: manual, automatable
- Preconditions: load `none-detectable`.
- Steps:
  1. Send DS-4 `no-source-japanese`.
  2. Read the backend log.
- Expected: the could-not-detect error code. The log shows no call to a recognition or translation provider for the frame.

### ST-12: A blank frame is not a failure
- Covers: source-language-detection/Detection failure is reported/A frame with no text is not a failure
- Depends on: 5, 11
- Data: DS-2, DS-4
- Execution: manual, automatable
- Preconditions: load `baseline`.
- Steps:
  1. Send DS-4 `no-source-blank`.
  2. With the app on "Detect", point the camera at a blank wall.
- Expected: the endpoint returns the empty answer, not the could-not-detect error. The app shows no message.

### ST-13: Older app request keeps working
- Covers: translate-proxy-service/Frame translation endpoint/Older app keeps working
- Depends on: 5, 11
- Data: DS-4
- Execution: manual, automatable
- Preconditions: load `baseline`.
- Steps:
  1. Send DS-4 `older-app`.
  2. Install the pre-epic app build, choose Malayalam, and point it at a Malayalam sign.
- Expected: the answer carries every field the earlier app reads, and the earlier app shows its overlay as before.

### ST-14: Languages list carries detectability, Japanese shipped
- Covers: language-configuration/Configurable language list/Picker payload lists detectability, Japanese is shipped
- Depends on: 1, 3, 11
- Data: DS-2
- Execution: manual, automatable
- Preconditions: backend started with no override (run `unload` first).
- Steps:
  1. Fetch the languages list from the backend.
- Expected: sources are Japanese and Malayalam, each saying it can be detected; the target is English.

### ST-15: Unknown provider kind refused
- Covers: language-configuration/Per-language provider mapping/Unknown provider kind refused
- Depends on: 1
- Data: DS-3
- Execution: manual, automatable
- Preconditions: note the current languages list.
- Steps:
  1. Send the DS-3 `unknown-kind` file to the admin languages endpoint.
  2. Fetch the languages list again.
- Expected: the endpoint refuses the file. The languages list is unchanged.

### ST-16: Operator adds Japanese with no restart or release
- Covers: language-configuration/Per-language provider mapping/Japanese added by configuration; language-configuration/Per-language provider mapping/Provider changed for a language
- Depends on: 2, 3, 5, 11
- Data: DS-1, DS-2
- Execution: manual
- Preconditions: load `ml-only`. App on "Detect".
- Steps:
  1. Show `japanese-station`. Note the result.
  2. Load `japanese-added`. Do not restart the backend or the app.
  3. Show `japanese-station` again.
  4. Load `provider-change`, show `malayalam-headline`, and read the log.
- Expected: step 1 gives no Japanese translation. Step 3 gives the English overlay with a Japanese label. In step 4 the log names the alternate translation entry for Malayalam.

### ST-17: The detection log line
- Covers: source-language-detection/Detection is logged/Operator reads a detection
- Depends on: 4, 5, 11
- Data: DS-2, DS-4
- Execution: manual
- Preconditions: load `baseline`.
- Steps:
  1. Send DS-4 `no-source-japanese`.
  2. Read the backend log for that request.
- Expected: one line names Japanese as the detected language. It holds no image data and no API key.

### ST-18: The phone finds Japanese text, and still finds Malayalam
- Covers: camera-translate-capture/Live camera view with translated overlay/Japanese text is found on the phone
- Depends on: 10, 11
- Data: DS-1, DS-2
- Execution: manual
- Preconditions: load `baseline`. Source "Detect". Backend log open.
- Steps:
  1. Point the camera at `japanese-shop`, sitting in part of a larger scene (text off-centre).
  2. Point it at `malayalam-headline` the same way.
- Expected: the overlay sits over the text in both. The backend log shows a cropped frame received for each.

## Traceability

| Scenario | Cases |
|---|---|
| source-language-detection / Japanese sign without a source | ST-1, ST-9 |
| source-language-detection / Malayalam sign without a source | ST-2, ST-9 |
| source-language-detection / Only detectable languages are considered | ST-10 |
| source-language-detection / Source given by the person | ST-9 |
| source-language-detection / Source given that is not detectable | ST-10 |
| source-language-detection / Unreadable script | ST-7 |
| source-language-detection / No detectable language configured | ST-11 |
| source-language-detection / A frame with no text is not a failure | ST-12 |
| source-language-detection / Operator reads a detection | ST-17 |
| detect-mode-picker / Fresh install | ST-3 |
| detect-mode-picker / Earlier choice kept after the update | ST-4 |
| detect-mode-picker / Detect chosen | ST-5 |
| detect-mode-picker / Detect survives a restart | ST-5 |
| detect-mode-picker / Japanese detected | ST-1 |
| detect-mode-picker / Person overrides detection | ST-6 |
| detect-mode-picker / Detection fails | ST-7 |
| detect-mode-picker / Message clears on the next success | ST-7 |
| language-configuration / Adding a new source language | ST-3 |
| language-configuration / Picker payload lists detectability | ST-14 |
| language-configuration / Japanese is shipped | ST-14 |
| language-configuration / Provider changed for a language | ST-16 |
| language-configuration / Japanese added by configuration | ST-16 |
| language-configuration / Unknown provider kind refused | ST-15 |
| translate-proxy-service / Successful translation request | ST-9 |
| translate-proxy-service / Request without a source language | ST-1 |
| translate-proxy-service / Older app keeps working | ST-13 |
| camera-translate-capture / Text detected and translated | ST-1 |
| camera-translate-capture / Japanese text is found on the phone | ST-18 |
| camera-translate-capture / Overlay stays while refresh is pending | ST-8 |
| camera-translate-capture / Backend call times out | ST-8 |
| camera-translate-capture / Language could not be detected | ST-7 |
