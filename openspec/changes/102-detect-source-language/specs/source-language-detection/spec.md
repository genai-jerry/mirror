## Purpose

Lets the backend work out which language a frame is written in when the app does not say, so a person can point the camera at unknown text and still get a translation.

## ADDED Requirements

### Requirement: Detection when no source is given
The frame translation endpoint SHALL accept a request without a source language and detect the source among the configured detectable languages before recognising the text.

#### Scenario: Japanese sign without a source
- **WHEN** the app sends a frame of Japanese text with a target of English and no source language
- **THEN** the answer carries the recognised Japanese text, its English translation and a detected language of Japanese

#### Scenario: Malayalam sign without a source
- **WHEN** the app sends a frame of Malayalam text with a target of English and no source language
- **THEN** the answer carries the recognised Malayalam text, its English translation and a detected language of Malayalam

#### Scenario: Only detectable languages are considered
- **WHEN** a source language is configured with detection switched off and the app sends a frame of that language with no source language
- **THEN** the backend does not answer with that language as the detected one

### Requirement: Explicit source still honoured
The endpoint SHALL skip detection and use the source language the app sends when one is present.

#### Scenario: Source given by the person
- **WHEN** the app sends a frame with a source of Malayalam
- **THEN** the backend recognises it as Malayalam without detecting and the answer names Malayalam as the language used

#### Scenario: Source given that is not detectable
- **WHEN** the app sends a frame with a source language that is configured but not detectable
- **THEN** the backend recognises and translates it in that language as it does today

### Requirement: Detection failure is reported
The endpoint MUST answer with a distinct error when no configured detectable language matches the frame.

#### Scenario: Unreadable script
- **WHEN** the app sends a frame whose text matches none of the detectable languages and no source language
- **THEN** the backend answers with an error whose code says the language could not be detected
- **AND** no translation provider is called

#### Scenario: No detectable language configured
- **WHEN** no source language is marked detectable and the app sends a frame with no source language
- **THEN** the backend answers with the same could-not-detect error
- **AND** no recognition or translation provider is called

#### Scenario: A frame with no text is not a failure
- **WHEN** the app sends a frame with no text in it and no source language
- **THEN** the backend answers with an empty answer as it does for a blank frame today, not with the could-not-detect error

### Requirement: Detection is logged
The backend SHALL write one log line for each detection, naming the detected language or the failure, and SHALL keep images and keys out of that line.

#### Scenario: Operator reads a detection
- **WHEN** a frame with no source language is detected as Japanese
- **THEN** the backend's log has one line naming Japanese as the detected language and no image data or key
