## MODIFIED Requirements

### Requirement: Live camera view with translated overlay
The Android app SHALL show a live camera preview with the translated text of any detected source-language text overlaid at that text's on-screen position, together with a label naming the source language of that translation.

#### Scenario: Text detected and translated
- **WHEN** a person points the camera at text in a configured source language
- **THEN** the app shows the translated text overlaid at the position of the source text, with a label naming the source language

#### Scenario: Japanese text is found on the phone
- **WHEN** a person points the camera at Japanese text
- **THEN** the app finds the text region and sends it to the backend, as it does for Malayalam text

#### Scenario: Overlay stays while refresh is pending
- **WHEN** a new recognition/translation cycle has not yet completed since the last one
- **THEN** the app continues showing the last translated overlay instead of showing a blank or error state

### Requirement: Graceful handling of recognition failure
The app SHALL keep the last successfully translated overlay visible when a recognition or translation request fails or times out. The one failure that also shows a message is the backend's answer that the language could not be detected.

#### Scenario: Backend call times out
- **WHEN** the backend proxy returns an error or does not respond within the expected time
- **THEN** the app keeps displaying the previous successful overlay rather than an error message

#### Scenario: Language could not be detected
- **WHEN** the backend answers that the language could not be detected
- **THEN** the app keeps displaying the previous successful overlay and also shows the message described by the `detect-mode-picker` capability
