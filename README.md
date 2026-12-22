<p align="center">
  <img src="docs/images/icon.svg" alt="" width="80">
</p>

<p align="center">
  <img src="docs/images/header.svg" alt="HA-nnounce" width="280">
</p>

<p align="center">
  <strong>Record your voice from your phone or browser,<br>
  and play it locally on your Home Assistant speakers.</strong>
</p>

<p align="center">
  <a href="https://github.com/fabioscarparo/ha-nnounce/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/fabioscarparo/ha-nnounce?label=Release&color=5CC300"></a>
  <a href="https://github.com/fabioscarparo/ha-nnounce/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/fabioscarparo/ha-nnounce/ci.yml?branch=main&label=CI"></a>
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=fabioscarparo&repository=ha-nnounce&category=integration"><img alt="HACS Default" src="https://img.shields.io/badge/HACS-Default-41BDF5?logo=homeassistantcommunitystore&logoColor=fff"></a>
  <a href="https://www.home-assistant.io/"><img alt="Home Assistant 2026.11+" src="https://img.shields.io/badge/Home_Assistant-2026.11%2B-18BCF2?logo=homeassistant&logoColor=fff"></a>
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/License-MIT-333"></a>
</p>

HA-nnounce turns Home Assistant `media_player` entities into a local, whole-home announcement system. Audio is recorded on your device, processed locally by Home Assistant, and delivered directly to speakers via `media-source://hannounce/...` with no cloud services involved (the only exception is the optional Alexa support, off by default: see [Amazon Alexa / Echo](#supported-speakers)).

**Choose the speakers, hold the microphone button, talk, and release to send.**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/wall-dark.svg">
  <img alt="HA-nnounce announcement cards on a Home Assistant dashboard, showing voice recording, text-to-speech mode, compact 11-speaker area selector, custom chime options with preview, quiet hours cap and skip modes, listen before sending, minimal layout, and colored room cards" src="docs/images/wall-light.svg">
</picture>

## Features

- **UI:** Dedicated sidebar panel and `custom:hannounce-card` (no dashboard resource to add, visual editor, separated area shortcuts & compact speaker dialog for large homes, voice or text-to-speech mode, quiet hours indicators, chime preview, EN/IT/DE/FR/ES/NL/RO, light/dark themes).
- **Audio pipeline:** Local `ffmpeg` processing with optional voice enhancement (microphone DSP, high-pass filter, silence trimming) and EBU R128 loudness normalization, synthesized or custom audio chimes, and MP3 encoding.
- **Playback control:** Dedicated announcement volume (where supported) or temporary volume/mute override with automatic restoration, optional best-effort playback resume for direct streams/URLs on non-announce speakers, plus configurable quiet hours (volume cap or speaker skip).
- **Text-to-speech mode:** Uses Home Assistant's configured TTS engine (Piper, PicoTTS, HA Cloud, Google Translate...) with optional default voice / `tts_options` support, routing generated audio through HA-nnounce's chime, volume, and quiet hours pipeline.
- **Native Home Assistant entities:** Exposes `notify.ha_nnounce` (standard `notify.send_message` target with optional title), `switch.ha_nnounce_quiet_hours` (persistent manual Do Not Disturb toggle), and `binary_sensor.ha_nnounce_quiet_hours_active` (live quiet status with active reason).
- **Two-way audio intercom (Labs):** Exposes speakers as WebRTC intercom cameras via `aiortc` for Home Assistant's native *Start talking* UI (translated in all 7 supported languages).
- **Optional Amazon Alexa / Echo support (experimental):** Opt-in delivery to Echo devices via `alexa_devices` or HACS `alexa_media` using on-demand 48 kbps / 24 kHz SSML `<audio>` (requires an external HTTPS URL).
- **Automations & history:** `hannounce.announce` (voice file, URL, TTS text, or standalone chime) and `hannounce.replay` actions with native Home Assistant targets (entities, areas, floors, devices, labels), `repeat` (1-5), `wait: true`, `tts_options`, and quiet hours override (`force`), `hannounce_announced` event, diagnostics download, and 1-hour retention in the Media panel.

## Architecture

```text
Browser / App (MediaRecorder) ──► POST /api/hannounce/announce
Card / Action (TTS text)      ──► HA TTS engine ──► Same pipeline
                                           │
                                           ▼
                                  ffmpeg (optional enhancement, EBU R128,
                                          synthesized/custom chime, MP3)
                                           │
                                           ▼
                                  Quiet hours check (cap volume or skip)
                                  media_player.volume_set / play_media
                                  (media-source://hannounce/<id>.mp3)
                                           │
                                           ▼
                                  Speaker fetches signed local URL
                                           │
                                           ▼
                                  Wait for finish ──► Restore volume & mute

iOS / Start talking (Labs) ──► WebRTC (aiortc camera) ──► Same pipeline on stop
```

## Supported speakers

Works with any Home Assistant `media_player` integration capable of playing audio from a local URL (no brand-specific code).

| Integration | Behavior |
|---|---|
| **Sonos, Music Assistant, Squeezebox, Bang & Olufsen** | Native announcement mode: ducks music, plays at the speaker's announcement volume, resumes playback. |
| **ESPHome (incl. Voice PE)** | Native announcement mode: ducks music and resumes playback. |
| **Google Cast (Home, Nest, Chromecast, groups)** | Local Cast playback as standard audio (no Google cloud/SDK required). Optional best-effort resume for direct streams, URLs, and media sources; app sessions like Spotify do not resume. |
| **DLNA/UPnP, HEOS, Bluesound, LinkPlay, WiiM, MusicCast, SoundTouch, OpenHome, MPD, VLC, Kodi, Apple TV, forked-daapd, Fully Kiosk, UniFi Protect, Roku, Dune HD, Panasonic Viera** | Plays as a standard audio track (optional best-effort resume for direct streams/URLs/media sources). |
| **Amazon Alexa / Echo (`alexa_devices` & HACS `alexa_media`)** | **Optional (off by default, experimental):** sends SSML `<audio>` with an on-demand CBR 48 kbps / 24 kHz MP3 (max 240s) served over Home Assistant's external HTTPS URL. |
| **Custom integrations (e.g. Browser Mod)** | Receives a signed audio URL (add manually in integration options). |

**Google Home:** speakers work through Home Assistant's Google Cast integration. Google Assistant broadcast only accepts text, so it cannot play a recording.

**Amazon Alexa / Echo:** Echo devices cannot fetch local LAN URLs; Amazon's servers fetch the signed MP3 directly, so enabling Alexa support requires a valid external HTTPS URL (Home Assistant Cloud / Nabu Casa or a public HTTPS domain). Messages to Echo devices therefore leave your local network. An Echo with Do Not Disturb on stays silent, and Amazon reports no error.

**Not supported:** Players that cannot play arbitrary audio URLs (e.g., Spotify, or Alexa without an external HTTPS URL).  
*Note: Tested on HA 2026.11.1 with simulated players; not every listed hardware integration has been verified on physical devices.*

## Requirements & Installation

**Requirements:**
- Home Assistant **2026.11+** with `ffmpeg` (included in HA OS and official containers).
- A local URL reachable by speakers configured in **Settings > System > Network** (e.g., `http://192.168.1.10:8123`). Self-signed HTTPS certificates are not supported.

### HACS / Marketplace (recommended)

HA-nnounce is in HACS's default store, with no custom repository to add:

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=fabioscarparo&repository=ha-nnounce&category=integration)

1. Open the repository in HACS with the button above, or search directly for **HA-nnounce** in **HACS** or **Home Assistant Marketplace**.
2. Download **HA-nnounce** and restart Home Assistant.

*(Fallback: add this repo URL under HACS > Menu > **Custom repositories** as an **Integration**, or copy `custom_components/hannounce` to `config/custom_components/` and restart.)*

### Setup

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=hannounce)

Add **HA-nnounce** with the button above, or from **Settings > Devices & services > Add integration**.

## Configuration

| Option | Default | Description |
|---|---|---|
| Speakers | All supported | Filter available speakers or manually add custom integrations (TVs excluded by default). |
| Set volume / Message volume | On / 60% | Temporarily sets volume (and unmutes muted speakers) and restores them after playback (preserves manual changes made mid-playback). |
| Use speaker announcement volume | On | Uses native announcement volume on Sonos, Music Assistant, Squeezebox, and B&O. |
| Resume playback (best effort) | Off | On non-announce speakers (Google Cast, DLNA...), tries to resume directly playable `http(s)://` streams and `media-source://` tracks after restoring volume (seeks back when supported). |
| Chime | Ding dong | Pre-message chime: `None`, `Ding dong`, `Soft`, `3 tones`, or `Custom`. |
| Custom chime file path | Empty | Optional local audio file (inside `allowlist_external_dirs`) to enable the `Custom` chime option and preview. |
| Even out loudness | On | EBU R128 loudness normalization. |
| Voice enhancement | On | Applies microphone noise suppression, echo cancellation, auto gain, high-pass filter, and silence trimming. Turn off for raw, unprocessed audio. |
| Longest message | 60s | Auto-stop limit for recordings and the intercom. Texts, files, and URLs play whole, up to 5 minutes. |
| Text-to-speech engine | Default HA TTS | Optional `tts.*` entity for text announcements (leave empty to use Home Assistant's default engine). |
| Text-to-speech voice | Empty | Optional default voice name passed in TTS options (for example `ElsaNeural` on Home Assistant Cloud or a Piper voice). |
| Quiet hours | Off (`22:00`-`07:00`) | Limit announcement volume (default `25%`) or skip selected speakers during the schedule, while an optional `input_boolean`/`binary_sensor` is `on`, or whenever `switch.ha_nnounce_quiet_hours` is `on`. |
| Sidebar panel | On | Adds the Announcements panel to the sidebar. |
| Intercom cameras (Labs) | Off | Creates WebRTC intercom cameras (installs `aiortc` on first use). |
| Amazon Alexa / Echo support (experimental) | Off | Enables Echo speakers via `alexa_devices` (`notify.send_message`) or `alexa_media` (`notify.alexa_media`) using SSML `<audio>`. Requires an external HTTPS URL. |

## Usage

### Card & Panel

Hold the mic button to talk and release to send (or tap to start/stop, `Esc` to cancel). When a TTS engine is configured in Home Assistant, tap the keyboard icon in the header to switch to **Text mode** with an auto-growing text box (also opens automatically over HTTP when no browser microphone is available). Area shortcuts appear in their own strip above the speakers; with 7+ speakers (or `speaker_style: compact`), individual speakers open in an area-grouped searchable dialog (bottom sheet on mobile). Per-device preferences (selected speakers, chime, voice/text mode, keep each speaker's volume, listen before sending) are stored locally. The options dialog lets you preview built-in or custom chimes and send an audio file.

```yaml
type: custom:hannounce-card
title: Kitchen               # Optional (shows speaker state if matching single entity)
icon: mdi:bullhorn-outline   # Optional
color: deep-orange           # Optional (default: primary)
entities:                    # Optional
  - media_player.kitchen
speaker_style: auto          # auto (chips <= 6, dialog 7+) | chips | compact
show_volume: true
show_settings: true
review: false                # Listen before sending
```

### Intercom (Labs Two-Way Audio)

1. Enable **Intercom cameras** in HA-nnounce options (creates one camera per speaker + *Intercom All speakers*).
2. Enable **Two-way audio** under **Settings > System > Labs > Camera**.
3. Open an intercom camera and use **Start talking / Stop talking** (handled directly via `aiortc`, no `go2rtc` needed).

### Microphone Access & HTTPS

Browser recording requires a secure context:

| Environment | Support |
|---|---|
| Browser over HTTPS (or `localhost`) | Full support (card, panel, intercom). |
| Browser over HTTP | No direct microphone recording (Text mode / TTS opens automatically when configured; audio file upload still works). |
| iOS app 2026.10.3+ over HTTP | Supported with intercom enabled (untested on physical iPhone). |
| Android app over HTTP | Not yet supported; HTTPS required. |

## Automations, Entities & Events

### Entities

- **`notify.ha_nnounce`:** Standard Home Assistant `notify` entity (`notify.send_message`, supports optional `title`). Speaks notifications on all configured speakers through HA-nnounce's TTS, chime, volume, and quiet hours pipeline, compatible with Alarmo, Frigate, and standard notification blueprints.
- **`switch.ha_nnounce_quiet_hours`:** Manual Quiet Hours (Do Not Disturb) switch, persisted across restarts. Turning it on immediately enforces the configured quiet mode (`cap_volume` or `skip`) even when the schedule is off or outside its window.
- **`binary_sensor.ha_nnounce_quiet_hours_active`:** Live status of quiet hours (`on` / `off`), with attributes `mode`, `volume`, `speakers`, and `reason` (`manual`, `entity`, `schedule`, or `null`).

### `hannounce.announce`

Send a text message (via HA's TTS engine), a local file (must be in `allowlist_external_dirs`), a URL, or a standalone chime (`chime` with no audio source). Supports native Home Assistant targets (`entity_id`, `area_id`, `floor_id`, `device_id`, `label_id`), `tts_options` (e.g. `voice`), `repeat` (`1`-`5`), `volume` (`0`-`100`, or `keep` for each speaker's own volume), `wait: true` (wait until every speaker finishes and restores volume), and `force: true` to bypass quiet hours:

```yaml
action: hannounce.announce
target:
  area_id: kitchen
data:
  message: Dinner is ready!
  tts_options:
    voice: ElsaNeural
  volume: 50
  chime: custom
  repeat: 2
  wait: true
  force: false
```

Chime-only alert (no speech or file needed):

```yaml
action: hannounce.announce
target:
  entity_id: media_player.kitchen
data:
  chime: three_tone
```

With `wait: true` the response also lists the speakers that could not play the message in `failed`, and the action fails when no speaker could. Without it, problems with a speaker are only written to the log.

### `hannounce.replay`

Replay the last announcement (omit `target` to reuse the original speakers; supports `volume`, `repeat`, `wait`, and `force`):

```yaml
action: hannounce.replay
target:
  entity_id: media_player.bedroom
data:
  repeat: 1
  wait: true
```

### Event: `hannounce_announced`

Fired on every announcement with payload: `id`, `targets`, `duration` (seconds, incl. chime), `source` (`upload` | `tts` | `intercom` | `service` | `notify`), and `user_id` (empty for intercom and notify).

## Technical Notes & Limitations

- **Synchronization:** Selecting multiple individual speakers starts playback roughly simultaneously but is not synced. Use native speaker groups (Google Home, Sonos, or HA `media_player` groups) for synchronized audio.
- **Speaker groups and "all speakers":** When a message goes to every speaker (`notify.ha_nnounce`, actions without a target or with `entity_id: all`, *All* in the card, the *All speakers* intercom), groups are left out as long as single speakers exist, so no speaker gets the message twice. The same applies to an area or label that holds both a group and its members. To play on a group, choose it by name.
- **Retention & Privacy:** Audio is processed by Home Assistant and served to speakers on your local network. With Alexa support on, Echo messages are the exception: Amazon's servers download them from your external HTTPS URL through a signed link. Files and signed URLs expire and are auto-deleted after **1 hour**, or as soon as Home Assistant stops, and are excluded from HA backups.
- **Diagnostics:** Download diagnostics from **Settings > Devices & services > HA-nnounce > ⋮ > Download diagnostics** when reporting issues (no URLs, tokens, user IDs, or audio are included).

## Development & License

See [tools/README.md](tools/README.md).

- **Backend tests:** `pip install -r requirements_test.txt && pytest` (73 tests via `pytest-homeassistant`).
- **Frontend tests:** `node --test tools/tests/*.test.mjs`.

Released under the [MIT License](LICENSE).