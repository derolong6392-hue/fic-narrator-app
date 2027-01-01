import { origin } from "@origin/ci";

origin({
  on: { pull_request: true, push: { branches: ["main"] } },
  jobs: {
    "server-tests": {
      inputs: ["server/**", "origin.ci.ts"],
      timeout: "15m",
      steps: [
        "mkdir -p /tmp/tools && cd /tmp/tools && wget -q https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz && tar -xf ffmpeg-release-amd64-static.tar.xz && echo \"$(echo /tmp/tools/ffmpeg-*-amd64-static)\" >> \"$ORIGIN_CI_PATH\"",
        "python3 -m venv /tmp/fic-venv",
        "/tmp/fic-venv/bin/pip install -q fastapi 'uvicorn[standard]' python-multipart httpx beautifulsoup4 lxml FanFicFare cloudscraper qrcode pillow soundfile numpy pytest",
        { run: "/tmp/fic-venv/bin/python -m pytest -q", workingDirectory: "server" },
      ],
    },
    "windows-installer": {
      inputs: ["README.md", "server/**", "windows/**", "origin.ci.ts"],
      timeout: "40m",
      platform: { cpu: 2, memory: "8Gi", disk: "40Gi" },
      outputs: ["dist/FicNarrator-Setup.exe"],
      steps: [
        "sudo dpkg --add-architecture i386 && sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq wine wine32:i386 nsis gcc-mingw-w64-x86-64 unzip",
        "bash windows/build_installer.sh",
      ],
    },
    "android-apk": {
      inputs: ["android/**", "origin.ci.ts"],
      timeout: "30m",
      platform: { cpu: 2, memory: "8Gi", disk: "40Gi" },
      outputs: ["android/app/build/outputs/apk/debug/app-debug.apk"],
      steps: [
        "mkdir -p /tmp/jdk /tmp/android-sdk/cmdline-tools",
        "wget -q https://api.adoptium.net/v3/binary/latest/17/ga/linux/x64/jdk/hotspot/normal/eclipse -O /tmp/jdk17.tar.gz && tar -xzf /tmp/jdk17.tar.gz -C /tmp/jdk && echo \"JAVA_HOME=$(echo /tmp/jdk/jdk-17*)\" >> \"$ORIGIN_CI_ENV\" && echo \"$(echo /tmp/jdk/jdk-17*)/bin\" >> \"$ORIGIN_CI_PATH\"",
        "wget -q https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip -O /tmp/cmdtools.zip && unzip -q /tmp/cmdtools.zip -d /tmp/android-sdk/cmdline-tools && mv /tmp/android-sdk/cmdline-tools/cmdline-tools /tmp/android-sdk/cmdline-tools/latest",
        "yes | /tmp/android-sdk/cmdline-tools/latest/bin/sdkmanager --sdk_root=/tmp/android-sdk --licenses >/tmp/sdk-licenses.log",
        "/tmp/android-sdk/cmdline-tools/latest/bin/sdkmanager --sdk_root=/tmp/android-sdk 'platform-tools' 'platforms;android-35' 'build-tools;35.0.0'",
        "printf 'sdk.dir=/tmp/android-sdk\\n' > android/local.properties",
        "chmod +x android/gradlew",
        { run: "./gradlew assembleDebug --no-daemon", workingDirectory: "android" },
        "ls -la android/app/build/outputs/apk/debug/app-debug.apk && sha256sum android/app/build/outputs/apk/debug/app-debug.apk",
      ],
    },
  },
});
