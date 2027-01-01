## MODIFIED Requirements

### Requirement: Configurable language list
The backend SHALL expose the list of supported source and target languages from a configuration source that can be updated without changing or releasing the Android app. Each source language in that list SHALL say whether it can be detected automatically.

#### Scenario: Adding a new source language
- **WHEN** an operator adds a new source language to the backend configuration
- **THEN** the app's language picker offers that language without requiring an app update

#### Scenario: Picker payload lists detectability
- **WHEN** the app fetches the languages list
- **THEN** each source language says whether it can be detected

#### Scenario: Japanese is shipped
- **WHEN** the backend runs on its shipped configuration with no override
- **THEN** the languages list offers Japanese and Malayalam as source languages, both detectable, and English as the target

### Requirement: Per-language provider mapping
The backend SHALL select its OCR and translation provider for a given language pair from configuration rather than from a value fixed in code. A provider entry MAY be of a kind other than Sarvam, and the configuration SHALL ship one such kind that reads and translates Japanese.

#### Scenario: Provider changed for a language
- **WHEN** an operator updates the configured provider for a given source language
- **THEN** subsequent translation requests for that language use the newly configured provider

#### Scenario: Japanese added by configuration
- **WHEN** an operator adds Japanese with a provider of the new kind and marks it detectable, then replaces the configuration through the admin endpoint
- **THEN** the next frame of Japanese text is detected and translated without restarting the service or releasing the app

#### Scenario: Unknown provider kind refused
- **WHEN** an operator sends a languages file naming a provider kind the backend does not know
- **THEN** the admin endpoint refuses the file and the configuration in force does not change
