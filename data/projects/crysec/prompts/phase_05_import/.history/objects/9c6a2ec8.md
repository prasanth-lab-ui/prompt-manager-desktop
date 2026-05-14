# Import

## Context
Project: CrySec
Description: A credential encryption application for securely storing and managing sensitive credentials
Tech Stack: Kotlin, Jetpack Compose, Android Keystore, AES-256 Encryption, Room DB, MVVM
Phase: phase_05 — Import feature implementation. Import flow: user selects .crykey file via SAF → app reads and parses JSON container → verifies HMAC-SHA256 signature → prompts for master password → derives KEK from salt in file + entered password → decrypts and unwraps each group's DEK → merges into local DB (conflict strategy: skip duplicates by groupId, show count of imported vs skipped) → shows ImportResultScreen with summary. Error handling: wrong password → clear error, no crash. Corrupted file → show specific error. Version mismatch → warn but attempt import. Never trust file contents without HMAC verification first.


## Dependencies Completed
- Export (phase_04): COMPLETED

## UI Details
- Style: Material 3 dark, deep navy and teal accent
- Follow established design system from earlier phases
- Primary: #6200EE
- Accent: #03DAC6

## Features
1. Core Import functionality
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
- Agent confirmation: "phase_05 code complete"
