## MODIFIED Requirements

### Requirement: Frame translation endpoint
The backend SHALL accept a cropped image along with a target language and an optional source language, and return the recognized source text, its translation, a region hint and the source language used. When the source language is absent, the backend SHALL detect it as the `source-language-detection` capability describes.

#### Scenario: Successful translation request
- **WHEN** the app sends a cropped image with a valid source and target language
- **THEN** the backend returns the recognized text, its translation, a region hint for that image and the source language it was sent

#### Scenario: Request without a source language
- **WHEN** the app sends a cropped image with a valid target language and no source language
- **THEN** the backend returns the recognized text, its translation, a region hint and the source language it detected

#### Scenario: Older app keeps working
- **WHEN** an app built before this change sends a cropped image with a source and target language
- **THEN** the backend answers with every field that app reads today, unchanged
