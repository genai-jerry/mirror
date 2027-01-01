## Purpose

Lets a person use the camera without knowing the language in front of them, while keeping a manual choice as a fallback and showing what was detected.

## ADDED Requirements

### Requirement: Detect is the default source
The language picker SHALL offer "Detect" as a source choice, listed first, and SHALL select it by default when no source has been chosen before.

#### Scenario: Fresh install
- **WHEN** a person opens the picker for the first time on a fresh install
- **THEN** the source shows "Detect" and the configured source languages are listed below it as manual choices

#### Scenario: Earlier choice kept after the update
- **WHEN** a person who had chosen Malayalam before this change opens the updated app
- **THEN** the source is still Malayalam and "Detect" is offered in the picker

#### Scenario: Detect chosen
- **WHEN** "Detect" is the selected source and a frame is sent
- **THEN** the request carries only the target language

#### Scenario: Detect survives a restart
- **WHEN** a person chooses "Detect", closes the app and opens it again
- **THEN** the source is still "Detect"

### Requirement: Language used is shown
The overlay SHALL show a label naming the source language of each translation, as the backend reports it.

#### Scenario: Japanese detected
- **WHEN** a translation arrives for a frame sent with "Detect" and the backend detected Japanese
- **THEN** the overlay shows the translation and a label naming Japanese

### Requirement: Manual correction after a wrong guess
The picker SHALL let the person choose a source language manually and SHALL send that source on later frames.

#### Scenario: Person overrides detection
- **WHEN** the person picks Malayalam after a wrong detection
- **THEN** later frames carry Malayalam as the source and the overlay label names Malayalam

### Requirement: Undetected language prompts a manual pick
The app SHALL tell the person when the language could not be detected and SHALL invite them to pick a source manually.

#### Scenario: Detection fails
- **WHEN** the backend answers that the language could not be detected
- **THEN** the overlay shows a short message saying so and offers to open the picker
- **AND** the last translated overlay, if any, stays on screen

#### Scenario: Message clears on the next success
- **WHEN** a later frame is translated after a failed detection
- **THEN** the message is gone and the new translation is shown
