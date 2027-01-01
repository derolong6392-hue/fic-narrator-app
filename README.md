# Fic Narrator

Personal Windows program plus an Android player. On the PC you paste an AO3 link or the fic text, add a voice clip you have permission to use, preview that voice, generate chapters, play them, and save MP3s. The same program also serves the Android app over Wi-Fi or Tailscale.

Voice cloning and narration run on the PC. The phone is optional.

## What you need

- Windows PC with an NVIDIA RTX 4060 (8 GB VRAM is enough)
- Samsung Galaxy S24 or another Android 8+ phone, only if you want to listen away from the PC
- Phone and PC on the same Wi-Fi, or both on Tailscale

Only clone a voice when you have that person's permission.

## Voice model

The server uses **IndexTTS-2**. Speed was not a selection criterion. Distilled, turbo, nano, and reduced-step variants were excluded.

The choice is for English fanfiction read in a cloned voice: natural delivery, speaker similarity, steady volume and prosody across a long chapter, and words that are not clipped or slurred. This machine has no GPU, so the ranking below uses the published English evaluations and listener notes, not a new listening test on the RTX 4060.

| Model | English clone evidence | RTX 4060 8 GB | Decision |
| --- | --- | --- | --- |
| IndexTTS-2 | SeedTTS-en speaker similarity 0.860, WER 1.521. LibriSpeech SMOS 4.44, PMOS 4.12, QMOS 4.29. Beat F5-TTS, CosyVoice2, MaskGCT, and SparkTTS on those English clone scores. A July 2026 FLEURS clone check also gave it the highest English speaker cosine in that set (0.738). Listener notes describe a close clone that keeps the reference prosody and can carry emotion. | FP16 peak about 5.4–6.4 GB. FP32 peaks about 8.3 GB and spills past the card. | Chosen |
| IndexTTS-2.5 | Same family, faster, and easier to fit. SeedTTS-en is slightly weaker than IndexTTS-2: similarity 0.855, WER 1.889. | Fits more comfortably, including BF16. | Not chosen. The speed gain does not help, and English clone scores are lower. |
| Chatterbox original | Clean and consistent, with few cutoffs. Listener notes call the clone close but flat, "an unexpressive human." Turbo and Nano are distilled. | About 5–7 GB. | Not chosen. Consistency is strong, expressiveness is not. |
| F5-TTS | Strong timbre, more neutral reading, and it needs the reference transcript. SeedTTS-en similarity 0.803, WER 1.937, both behind IndexTTS-2. LibriSpeech WER 8.044. | About 2–3 GB. | Not chosen. |
| XTTS-v2 | Fits easily and needs no transcript. Clone similarity and clarity trail the newer models, and it can skip or repeat a phrase. | About 2–4 GB. | Kept only as an optional backend. |
| CosyVoice2 | SeedTTS-en similarity 0.794, WER 3.277. | About 4–8 GB. | Not chosen. |
| CosyVoice 3 0.5B | Higher speaker similarity on one CV3 English table, but listener notes say longer paragraphs can turn into half-words and the delivery can sound bland. | About 5 GB. | Not chosen for long chapters. |
| Fish Speech / OpenAudio | Open S1-mini is a small distilled model. S2 Pro is the full model. | S2 Pro is about 10–15 GB at full precision. FP8 is a quantized fallback. | Does not fit at full quality. |
| Higgs Audio v2 | Expressive, but listener notes mention clipped endings and artifacts. Official guidance asks for 24 GB. | About 14–20 GB for cloning. | Does not fit without offload or quantization. |
| Higgs Audio v3 | A July 2026 English clone check measured speaker cosine 0.472, well below IndexTTS-2. | About 8–10 GB, tight or over on this card. | Not chosen. |
| VoxCPM2 | Later 2B model that fits some 8 GB setups. The same FLEURS check measured English speaker cosine 0.547, against 0.738 for IndexTTS-2. | About 5–8 GB. | Not chosen. English clone similarity was weaker in the check that included both. |
| ZipVoice distilled | Fast. | Small. | Not used. A listening test found mushed words, volume jumps, and clipped endings. |

IndexTTS-2 runs with the quality path, not a fast path:

- Full precision is not used, because FP32 does not stay inside 8 GB. FP16 is the official lower-VRAM mode, and the IndexTTS notes describe the quality loss as very small.
- No INT8, FP8, or other quantization.
- Diffusion stays at the model's 25 steps, with classifier-free guidance 0.7. Those values are fixed in the IndexTTS-2 inference code.
- Sampling stays at the official defaults: temperature 0.8, top-p 0.8, top-k 30, 3 beams, repetition penalty 10.
- DeepSpeed, flash-attention acceleration, and `torch.compile` stay off.
- The separate Qwen text-emotion model stays unloaded so the clone model remains in VRAM. Emotion and pacing follow the reference clip, and the same clip is reused for every chunk so the speaker conditioning does not drift.
- 64 GB of system RAM is enough for the normal loader. The low-memory loader patches are unnecessary here.

Long-chapter safeguards:

- Text is split at sentence or clause boundaries, and a chunk stays short enough for IndexTTS-2's segment limit.
- Contractions are expanded and hyphens between words become spaces, because IndexTTS-2 can otherwise say "don T" or garble the word after a hyphen.
- The pinned IndexTTS revision fades a clipped tail instead of leaving a click.
- If a clip comes back far shorter than the sentence, that passage is split and generated again.
- Each chunk is faded, padded, and loudness-matched before the chapter is joined.

The engine is selected with `FIC_NARRATOR_TTS`. The default is `indextts`. `xtts` remains available if Coqui XTTS is installed separately. Tests use `mock`.

IndexTTS-2 weights use the bilibili Model Use License. Personal use is allowed. IndexTTS itself needs Python 3.11.

Use **Preview voice** to hear two sentences before a long chapter. On this RTX 4060, IndexTTS-2 is slower than real time. That is expected.

## Download the PC program

You do not need git, Python, or a separate ffmpeg install. Download `FicNarrator-Setup.exe` from the [latest GitHub release](https://github.com/derolong6392-hue/fic-narrator-app/releases/latest) and double-click it.

The public home for Fic Narrator is [derolong6392-hue/fic-narrator-app](https://github.com/derolong6392-hue/fic-narrator-app). Each release publishes the Windows installer, the Android APK, and `latest.json`, which the Update buttons read.

## Install the PC program

1. Download `FicNarrator-Setup.exe`.
2. Double-click it and finish the installer. It adds a desktop shortcut, a Start menu shortcut, and an uninstaller.
3. Open **Fic Narrator**. The first launch checks the NVIDIA GPU and driver, then downloads CUDA PyTorch and the IndexTTS-2 model. A progress screen stays open until that finishes. If the GPU or driver is missing or too old, the window says so.

The installer includes its own Python runtime and ffmpeg. The program opens in its own window. Closing the window leaves a tray icon so the phone can still reach the library. **Start with Windows** is optional, in the app window. Pairing details stay on the main screen and in the tray menu, including during first-run setup. **Update** checks `https://github.com/derolong6392-hue/fic-narrator-app/releases/latest/download/latest.json` for a newer version, downloads it, verifies the SHA-256, installs it, and restarts. User data in `%LOCALAPPDATA%\FicNarrator` stays in place. The log file is `%LOCALAPPDATA%\FicNarrator\fic-narrator.log`. **Copy diagnostics** copies a short report you can paste when something fails.

If a reinstall says a file is locked, quit Fic Narrator from the tray icon, or end `FicNarrator.exe` and `pythonw.exe` in Task Manager, then run the installer again. The 1.1.2 installer closes those programs itself and rewrites the program files.

The installer asks once for permission to let the phone reach Fic Narrator through Windows Firewall on Private networks. Accept that prompt. If the phone cannot connect, open **Phone pairing** and tap **Test connection**. The PC lists every address it has and says if the firewall or a Public network profile is blocking the phone. **Repair connection** adds the firewall rule again.

On the phone, **Find PC** looks for the Windows program on the same Wi-Fi and fills in the server URL. Tap the PC, then tap **Allow** on the PC. The QR code and token stay on the PC main screen if the search does not find it. The phone app can be opened before pairing; **Connect to PC** stays on the banner until the phone is paired. **Copy diagnostics** includes the real HTTP status or error from the PC.

On the PC you can:

- paste an AO3 link, or paste text / import an EPUB, HTML, or text file if a site blocks the download
- upload or record a voice clip, then preview two sentences
- before a full generation, hear the first sentences of that fic in the chosen voice, then approve it or try another take
- pick a chapter, generate it, watch progress, play parts as they finish, and save an MP3

Data, voices, and cached audio live in `%LOCALAPPDATA%\FicNarrator`. Uninstalling the program leaves that library in place.

### Listen away from home with Tailscale

1. Install Tailscale on the PC and the phone and sign in to the same account.
2. Open Fic Narrator. It listens on the local network, so the Tailscale address works.
3. On the PC, run `tailscale ip -4` and note the `100.x.y.z` address.
4. In the Android app, pair with `http://100.x.y.z:8787` and the token from **Phone pairing**.

Do not forward port 8787 on the home router. Tailscale keeps the server off the public internet.

## Install the Android app

The PC program works on its own. The Android app can do the same work: paste or share a link, add a voice, hear the opening preview, approve it, follow generation, and listen.

The installable debug APK is `FicNarrator.apk` on the [latest GitHub release](https://github.com/derolong6392-hue/fic-narrator-app/releases/latest), and also `android/app/build/outputs/apk/debug/app-debug.apk` after a local or CI build. The Android **Update** button downloads that APK from the same `latest.json` feed and opens the system installer.

1. Copy the APK to the phone.
2. Open it and allow installs from that source if Android asks.
3. Open Fic Narrator, accept the voice-permission note, and tap the PC it finds. You can also scan the QR code or type the server URL and token. **Test connection** says what is wrong if the phone cannot reach the PC.

You can also share a link, or a saved HTML/EPUB/text file, from the phone into Fic Narrator.

To rebuild the APK:

```bash
cd android
./gradlew assembleDebug
```

The file is `android/app/build/outputs/apk/debug/app-debug.apk`. It is signed with the Android debug key, which is enough to sideload.

Origin CI runs `server-tests` and `android-apk` on pull requests and on pushes to `main`. The APK job writes `android/app/build/outputs/apk/debug/app-debug.apk` as a job output and prints its SHA-256 in the job log.

## Using the Android app

- **Add**: paste a link, paste text, or import a saved file.
- **Voices**: record or upload 10–15 seconds of clear speech, name the voice, and preview a sample.
- **Library**: open a fic, hear the opening preview, approve it or try another take, narrate one chapter or the whole work, and watch part-by-part progress. The phone notifies you when generation finishes.
- **Player**: background playback with the screen off, lock-screen controls, speed, chapter skip, auto-continue to the next chapter, resume, sleep timer including the end of the chapter, and offline chapter download.

## How fetching works

The server asks FanFicFare for the story and keeps chapter titles and body text. For AO3 it also tries the official download and the full-work page (`view_full_work=true&view_adult=true`). AO3 sometimes answers with HTTP 429; the server retries with backoff.

FanFiction.net, FictionPress, Royal Road, and SpaceBattles often answer automated requests with HTTP 403. When that happens the program shows a clear error and you can paste the text or import a file you saved.

## Development checks

```bash
cd server
python -m pytest -q
```

Tests use a mock voice engine, so they do not download IndexTTS-2. A live run is:

```bash
# after the program is running
python server/scripts/e2e_cpu.py --token TOKEN --voice path\to\clip.wav
```

Set `FIC_NARRATOR_OPEN_BROWSER=0` to start the server without opening a browser.

## Limitations

- Voice cloning needs this PC program. The phone does not run the model.
- IndexTTS-2 on the RTX 4060 is slower than real time. CPU narration is much slower again. Use the GPU for real listening.
- A clone follows the reference clip. Noisy rooms, music, and clips shorter than about 6 seconds of speech give weaker results. IndexTTS-2 uses the first 15 seconds.
- Unusual names can still be mispronounced. Preview the voice, and regenerate a chapter if a line is wrong.
- FanFiction.net and some other sites can refuse automated fetches.
- AO3 may rate-limit datacenter or VPN addresses.
- Generated audio is cached per fic, chapter, and voice. Changing the voice generates a new set.
- The debug APK is for sideloading. It is not a Play Store release.
- IndexTTS-2 weights are under the bilibili Model Use License. Personal use is allowed.
