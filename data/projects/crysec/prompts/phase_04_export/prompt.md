# Export

## Context
Project: CrySec
Description: A credential encryption application for securely storing and managing sensitive credentials
Tech Stack: Kotlin, Jetpack Compose, Android Keystore, AES-256 Encryption, Room DB, MVVM
Phase: phase_04 — Export feature implementation. Export flow: user taps Export in settings → enters master password → app derives KEK → collects all groups with their encrypted DEKs + salt + argon2 params + app version → serialises into JSON container → AES-256-GCM encrypts entire container with KEK → writes file to user-chosen location via Android Storage Access Framework (SAF) → file named crysec_backup_YYYYMMDD.crykey. File format JSON schema: {version, createdAt, salt (base64), argon2Params: {memory, iterations, parallelism}, groups: [{groupId, name, encryptedDek (base64), dekIv (base64)}], signature (HMAC-SHA256 of payload)}. Do NOT export any plaintext credential data — only DEKs wrapped by KEK.


## Dependencies Completed
- Home Screen (phase_03): COMPLETED

## UI Details
- Style: Material 3 dark, deep navy and teal accent
- Follow established design system from earlier phases
- Primary: #6200EE
- Accent: #03DAC6

## Features
1. Core Export functionality
2. Error handling for all failure scenarios
3. Loading states during async operations
4. User feedback (toasts, snackbars, dialogs)
5. Integration with existing data layer

## Logic
- Business logic in use cases / interactors
- Repository handles data operations
- ViewModel coordinates UI ↔ domain

## Constraints
- All network calls on IO dispatcher
- Validate all user inputs before processing
- Handle no-internet gracefully

## Expected Output
- Feature implementation
- Unit tests for business logic
- Integration with existing screens
- Agent confirmation: "phase_04 code complete"
