# Home Screen

## Context
Project: CrySec
Description: A credential encryption application for securely storing and managing sensitive credentials
Tech Stack: Kotlin, Jetpack Compose, Android Keystore, AES-256 Encryption, Room DB, MVVM
Phase: phase_03 — Main home screen. Screens: UnlockScreen (master password entry, biometric button, vault locked state), GroupListScreen (list of credential groups, FAB to add group, long-press to delete), CredentialListScreen (credentials within a group, masked values by default, tap to reveal with auto-remasking after 30s), AddCredentialSheet (bottom sheet: label, username, password fields, generate password option). FLAG_SECURE on all screens showing decrypted data. Auto-lock after 5 min inactivity — clear KEK from memory. Clipboard copy triggers 30s auto-clear. Biometric prompt for unlock via Android Keystore path.


## Dependencies Completed
- Data Layer (phase_02): COMPLETED

## UI Details
- Style: Material 3 dark, deep navy and teal accent, security-focused minimal UI, monospace font for credential values
- Primary: #6200EE
- Background: #121212
- Surface: #1E1E1E
- Accent: #03DAC6
- On Primary: #FFFFFF
- On Background: #FFFFFF
- On Surface: #E0E0E0
- Typography: Title 24sp Bold, Body 16sp Regular, Caption 12sp

## Features
1. Home Screen layout with proper Material Design components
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
- Home Screen composable / XML layout
- ViewModel with state management
- Navigation entry and arguments
- Agent confirmation: "phase_03 code complete"
