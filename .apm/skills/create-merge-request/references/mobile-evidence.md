# Mobile evidence (Android + iOS)

Everything goes to `$TMPDIR/mr/evidence/`. Never commit it. Name files `<side>-<platform>[-<variant>].png`, for example `before-android.png`, `after-ios-eu.png`.

| Platform | Build                      | App id                    |
| -------- | -------------------------- | ------------------------- |
| Android  | `./gradlew :androidApp:installDebug` | `eus.ctb.barikmobile.dev` |
| iOS      | scheme `Barik Dev`         | `eus.ctb.bariknfc.dev`    |

## 1. Prepare the devices

```bash
maestro-runner devices          # what is connected
maestro-runner doctor           # missing tools
```

- Use the same emulator/simulator for both sides. Write its model and OS version in the evidence header line.
- Use a test account (`.maestro/.env`) and a test card. Never capture a real customer's data.
- Clean status bar, so the two sides differ only by the change:

```bash
# Android (demo mode)
adb shell settings put global sysui_demo_allowed 1
adb shell am broadcast -a com.android.systemui.demo -e command enter
adb shell am broadcast -a com.android.systemui.demo -e command clock -e hhmm 0941
adb shell am broadcast -a com.android.systemui.demo -e command battery -e level 100 -e plugged false
adb shell am broadcast -a com.android.systemui.demo -e command network -e wifi show -e level 4
# … capture … then: adb shell am broadcast -a com.android.systemui.demo -e command exit

# iOS
xcrun simctl status_bar booted override --time 9:41 --batteryState charged --batteryLevel 100 --cellularBars 4
# … capture … then: xcrun simctl status_bar booted clear
```

- Variants, only when the change affects them:
  - Dark theme: `adb shell cmd uimode night yes` · `xcrun simctl ui booted appearance dark`
  - Font scale: `adb shell settings put system font_scale 1.3` · `xcrun simctl ui booted content_size extra-extra-large`
  - Language: change it in the app (Options → Languages), so the same build covers `eu`, `es`, `en`.

## 2. Build the "before" side

Capture **before first**: if the branch adds a Room migration, the old build cannot open the new database.

```bash
BASE=$(git rev-parse --short origin/development)
git worktree add "$TMPDIR/mr/base" origin/development
cp local.properties "$TMPDIR/mr/base/"                      # gitlabToken for the private Maven repo
cp .maestro/.env "$TMPDIR/mr/base/.maestro/.env" 2>/dev/null

# Android
(cd "$TMPDIR/mr/base" && ./gradlew :androidApp:installDebug)

# iOS (simulator)
xcodebuild -project "$TMPDIR/mr/base/iosApp/iosApp.xcodeproj" -scheme "Barik Dev" \
  -configuration Debug -sdk iphonesimulator -destination 'platform=iOS Simulator,name=<simulator>' \
  -derivedDataPath "$TMPDIR/mr/dd-base" build
xcrun simctl install booted "$(ls -d "$TMPDIR"/mr/dd-base/Build/Products/*-iphonesimulator/*.app | head -1)"
```

- `installDebug` over an existing install keeps the session. Use `adb uninstall eus.ctb.barikmobile.dev` only when the scenario needs a clean start.
- After both sides are captured: `git worktree remove "$TMPDIR/mr/base"`.
- For the "after" side, run the same commands from the repository root (and `$TMPDIR/mr/dd-head`).

## 3. Reach the state and capture with maestro-runner

Reuse the flows in `.maestro/` to reach the state (login, Options, About…). Write a small evidence flow in `$TMPDIR/mr/flows/` for the screen of the change. Use the same flow on both sides, so the input is identical.

```yaml
# $TMPDIR/mr/flows/evidence.yaml
appId: ${APP_ID || "eus.ctb.barikmobile.dev"}
name: MR evidence
---
- launchApp
- extendedWaitUntil:
    visible:
      id: "tab::route=Options"
    timeout: 30000
- tapOn:
    id: "tab::route=Options"
- waitForAnimationToEnd
```

```bash
# Login first if the screen needs a session
sh .maestro/run_maestro_login.sh login_success

# Android
maestro-runner --platform android test --env-file .maestro/.env --output "$TMPDIR/mr/reports" "$TMPDIR/mr/flows/evidence.yaml"
maestro-runner --platform android screenshot "$TMPDIR/mr/evidence/before-android.png"

# iOS
maestro-runner --platform ios test -e APP_ID=eus.ctb.bariknfc.dev --env-file .maestro/.env --output "$TMPDIR/mr/reports" "$TMPDIR/mr/flows/evidence.yaml"
maestro-runner --platform ios screenshot "$TMPDIR/mr/evidence/before-ios.png"
```

- Select elements by `id` (the app exposes test tags such as `Screen::OPTION`, `OptionRoute::route=AboutApp`, `top-CLOSE_BUTTON`). Find more with `maestro-runner hierarchy`.
- For a step strip, add `- takeScreenshot: step-1` lines to the flow and collect the PNGs from the report folder under `$TMPDIR/mr/reports/`.
- If a flow fails while you write it, add `--find-timeout 3000` to fail fast, or `--pause-on-failure` to inspect the screen.
- Home-screen widgets and launcher shortcuts live outside the app: reach them with `adb shell input keyevent KEYCODE_HOME` (and a long press for shortcuts) before the screenshot.
- NFC card reads cannot run on an emulator. Capture them on a physical device (`adb devices`, `maestro-runner --device <serial>`) and say so in the header line.

## 4. Crop

Crop to the changed area only when the defect is small. Use the same box on both sides:

```bash
sips -c <height> <width> --cropOffset <y> <x> in.png --out out.png      # macOS
```

Blur or crop anything that shows personal data (names, card numbers, balances) before upload.

## 5. Record a flow

Keep each video under 60 s and 10 MB. Write one sentence above it with the steps and the duration.

```bash
# Android: show taps, then record (max 180 s)
adb shell settings put system show_touches 1
adb shell screenrecord --bit-rate 4000000 /sdcard/flow.mp4      # Ctrl+C to stop
adb pull /sdcard/flow.mp4 "$TMPDIR/mr/evidence/after-android-flow.mp4"
adb shell settings put system show_touches 0

# iOS simulator
xcrun simctl io booted recordVideo --codec h264 "$TMPDIR/mr/evidence/after-ios-flow.mp4"   # Ctrl+C to stop
```

- Run the maestro flow during the recording with `--step-delay 1000`, so each step stays on screen for about 1 s.
- Convert to a GIF only if it is short and small: `ffmpeg -i in.mp4 -vf "fps=10,scale=360:-1" out.gif`.
- GitLab plays an uploaded `.mp4` inline with `![description](/uploads/…/flow.mp4)`.

## 6. Behavior without UI

Show the same input and the output of each side in code blocks:

- Unit tests: `./gradlew :composeApp:testDebugUnitTest --tests '<FQN>'`, trimmed to the result lines.
- Logs: `adb logcat -d | grep -E '<tag>'` (logwood) or the Xcode console. Remove tokens, card serials and personal data.
- gRPC / HTTP: the request and the response, trimmed to the relevant fields.
