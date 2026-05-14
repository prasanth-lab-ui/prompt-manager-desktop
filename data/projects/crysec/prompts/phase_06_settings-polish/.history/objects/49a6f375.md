# Settings & Polish

## Context
Project: CrySec
Description: A credential encryption application for securely storing and managing sensitive credentials
Tech Stack: Kotlin, Jetpack Compose, Android Keystore, AES-256 Encryption, Room DB, MVVM
Phase: phase_06 — Settings screen, final polish, and accessibility. Settings screen: change master password (re-derive KEK, re-wrap all DEKs with new KEK — key rotation), toggle biometric unlock (enroll/revoke Android Keystore KEK copy), auto-lock timeout selector (1/5/15 min), clipboard clear timeout (15/30/60s), export vault, import vault, app version + build info. Security hardening pass: verify FLAG_SECURE on all screens, confirm android:allowBackup=false in manifest, run through all edge cases (wrong password, empty vault export, import into populated vault). Add a panic wipe option: destroys all Room DB data and clears Keystore entry. Polish: loading states on all async crypto ops, error snackbars, smooth transitions, empty states for no groups/no credentials.


## Dependencies Completed
- Export (phase_04): COMPLETED
- Import (phase_05): COMPLETED

## UI Details
- Style: Material 3 dark, deep navy and teal accent, security-focused minimal UI
- Primary: #6200EE
- Background: #121212
- Surface: #1E1E1E
- Accent: #03DAC6
- On Primary: #FFFFFF
- On Background: #FFFFFF
- On Surface: #E0E0E0
- Typography: Title 24sp Bold, Body 16sp Regular, Caption 12sp

## Features
1. Settings & Polish layout with proper Material Design components
2. Loading state with shimmer or progress indicator
3. Empty state with descriptive message and action button
4. Error state with retry option
5. Proper navigation integration
6. Responsive to different screen sizes

## Logic
- ViewModel exposes UI state via StateFlow
- Single source of truth for screen data
- Handle configuration changes gracefully
- Debounce user input where applicable

## Constraints
- Minimum touch target: 48dp
- All strings in strings.xml
- Support both light and dark theme
- Accessible: content descriptions on all icons

## Expected Output
- Settings & Polish composable / XML layout
- ViewModel with state management
- Navigation entry and arguments
- Agent confirmation: "phase_06 code complete"
