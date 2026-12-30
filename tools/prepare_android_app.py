#!/usr/bin/env python3
"""Stage the reviewed Dead Space 2 Android activity and attach it to the shared launcher."""
from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "io.github.ds2port"
JAVA = ROOT / "android/app/src/main/java" / Path(PACKAGE.replace(".", "/"))
SOURCES = {
    "ContentPacks.java": ROOT / "work/android/java/io/github/ds2port/ContentPacks.java",
    "GameFiles.java": ROOT / "work/android/java/io/github/ds2port/GameFiles.java",
    "GamePower.java": ROOT / "work/android/java/io/github/ds2port/GamePower.java",
    "MoveStick.java": ROOT / "work/android/java/io/github/ds2port/MoveStick.java",
    "PortCrypto.java": ROOT / "work/android/java/io/github/ds2port/PortCrypto.java",
    "GameActivity.java": ROOT / "work/android/java/io/github/ds2port/GameActivity.java",
    # The controls branch contains the current touch/gamepad overlay; it is
    # compatible with the nativeOverlayPad/nativeOverlaySwipe ABI in android_main.c.
    "TouchPad.java": ROOT / "work/android/controls/TouchPad.java",
}


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one source anchor, found {count}")
    return source.replace(old, new, 1)


def integrate_game_activity(source: str) -> str:
    source = replace_once(
        source,
        "package io.github.ds2port;\n",
        "package io.github.ds2port;\n\nimport io.github.ds2port.launcher.Launch;\n",
        "launcher import",
    )
    source = replace_once(
        source,
        "    private SurfaceView surfaceView;\n    private boolean started;\n",
        """    private SurfaceView surfaceView;
    private boolean started;
    private Launch launch;
    private android.widget.FrameLayout gameRoot;
    private boolean firstFrame;
    private final android.os.Handler statusHandler =
            new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable statusPoll = new Runnable() {
        @Override public void run() {
            if (!started || isFinishing()) return;
            int status = nativeStatus();
            if (status == Integer.MAX_VALUE) {
                if (!firstFrame) {
                    firstFrame = true;
                    if (launch != null && gameRoot != null) launch.firstFrame(gameRoot);
                }
            } else if (status != Integer.MIN_VALUE) {
                if (launch != null) {
                    if (firstFrame) launch.exited(status);
                    else launch.failed(uiText("Игра завершилась до первого кадра (код ", "The game exited before its first frame (code ") + status + ")");
                }
                finish();
                return;
            }
            statusHandler.postDelayed(this, 250);
        }
    };
""",
        "launcher lifecycle state",
    )
    source = replace_once(
        source,
        "    private native void nativeSurface(Surface surface);\n",
        "    private native void nativeSurface(Surface surface);\n"
        "    private native int nativeConfigure(int fps, int queryWaitUs, int precacheWaitUs, boolean benchmark);\n",
        "nativeConfigure declaration",
    )
    source = replace_once(
        source,
        "        super.onCreate(savedInstanceState);\n        guard = new GamePower(this);\n",
        "        super.onCreate(savedInstanceState);\n"
        "        launch = Launch.attach(this);\n"
        "        guard = new GamePower(this);\n",
        "attach launcher before native startup",
    )
    source = replace_once(
        source,
        """        boolean original = getIntent().getBooleanExtra(GameFiles.ORIGINAL, false);
        java.io.File source = GameFiles.find(this, original);
""",
        """        boolean original = getIntent().getBooleanExtra(GameFiles.ORIGINAL, false);
        java.io.File source = launch.folder("game");
        if (source == null || !ContentPacks.complete(source))
            source = GameFiles.find(this, original);
""",
        "resolve launcher game part",
    )
    source = replace_once(
        source,
        """        if (source == null) {
            android.widget.Toast.makeText(this, uiText("Сначала выберите папку игры с шестью DAT-файлами и каталогом movies/en.", "Select the game folder containing the six DAT files and the movies/en directory."), android.widget.Toast.LENGTH_LONG).show();
            finish();
            return;
        }
""",
        """        if (source == null) {
            launch.failed(uiText("Не найдены шесть обязательных DAT-файлов и каталог movies/en.", "The six required DAT files and movies/en folder were not found."));
            android.widget.Toast.makeText(this, uiText("Подготовьте шесть DAT-файлов и каталог movies/en.", "Prepare the six DAT files and the movies/en folder."), android.widget.Toast.LENGTH_LONG).show();
            finish();
            return;
        }
""",
        "report missing game files to launcher",
    )
    source = replace_once(
        source,
        """        } catch (java.io.IOException error) {
            android.widget.Toast.makeText(this, error.getMessage(), android.widget.Toast.LENGTH_LONG).show();
            finish();
            return;
        }
""",
        """        } catch (java.io.IOException error) {
            launch.failed(error.getMessage());
            android.widget.Toast.makeText(this, error.getMessage(), android.widget.Toast.LENGTH_LONG).show();
            finish();
            return;
        }
""",
        "report invalid game files to launcher",
    )
    source = replace_once(
        source,
        "            packs = ContentPacks.inspect(source, extra);\n",
        "            packs = ContentPacks.inspect(source, extra, \"ru\".equals(launch.language()));\n",
        "localized game data validation",
    )
    source = replace_once(
        source,
        '        Log.i(TAG, "content " + packs.describe() + " overlay=" + extra);\n',
        '        Log.i(TAG, "content " + packs.describe("ru".equals(launch.language())) + " overlay=" + extra);\n',
        "localized content description",
    )
    source = replace_once(
        source,
        "        nativeContent(extra != null, packs.severed, packs.anisotropy, packs.skipIntro, packs.fixInputHistory);\n",
        "        nativeContent(extra != null, packs.severed, packs.anisotropy, packs.skipIntro || launch.skipIntro(), packs.fixInputHistory);\n",
        "launcher intro option",
    )
    source = replace_once(
        source,
        """        android.widget.FrameLayout content = new android.widget.FrameLayout(this);
        content.addView(surfaceView);
""",
        """        gameRoot = new android.widget.FrameLayout(this);
        android.widget.FrameLayout content = gameRoot;
        content.addView(surfaceView);
""",
        "retain game frame for launcher first-frame callback",
    )
    old_start = """    private void startGuest(SurfaceHolder holder) {
        if (started) return;
        started = true;
        int width = Math.max(holder.getSurfaceFrame().width(), 1280);
        int height = Math.max(holder.getSurfaceFrame().height(), 720);
        String data = getExternalFilesDir(null).getAbsolutePath();
        Log.i(TAG, "nativeStart data=" + data + " renderer=gles " + width + "x" + height);
        int result = nativeStart(data, "gles", false, width, height, 1);
        Log.i(TAG, "nativeStart returned " + result + " status=" + nativeStatus());
    }
"""
    new_start = """    private int launchInt(String key, int fallback) {
        try {
            String value = launch.option(key);
            return value == null || value.isEmpty() ? fallback : Integer.parseInt(value);
        } catch (RuntimeException ignored) {
            return fallback;
        }
    }

    private boolean launchFlag(String key, boolean fallback) {
        String value = launch.option(key);
        return value == null || value.isEmpty() ? fallback : "1".equals(value) || "true".equalsIgnoreCase(value);
    }

    private void startGuest(SurfaceHolder holder) {
        if (started) return;
        started = true;
        int width = Math.max(holder.getSurfaceFrame().width(), 1280);
        int height = Math.max(holder.getSurfaceFrame().height(), 720);
        java.io.File dataRoot = getExternalFilesDir(null);
        if (dataRoot == null) dataRoot = getFilesDir();
        String data = dataRoot.getAbsolutePath();
        String renderer = launch.renderer();
        if (renderer == null || renderer.isEmpty()) renderer = "gles";
        if ("turnip".equals(renderer)) renderer = "dxvk-turnip";
        int fps = launchInt("fps_limit", 60);
        int queryWait = launchInt("query_wait_us", 0);
        int precacheWait = launchInt("precache_wait_us", 0);
        int executionMode = launchInt("execution_mode", 1);
        boolean fixedSeed = launchFlag("fixed_seed", false);
        int configured = nativeConfigure(fps, queryWait, precacheWait, false);
        if (configured != 0) {
            launch.failed(uiText("Ошибка настройки нативного движка: ", "Native configuration failed: ") + configured);
            finish();
            return;
        }
        launch.starting();
        Log.i(TAG, "nativeStart data=" + data + " renderer=" + renderer + " " + width + "x" + height);
        int result = nativeStart(data, renderer, fixedSeed, width, height, executionMode);
        Log.i(TAG, "nativeStart returned " + result + " status=" + nativeStatus());
        if (result != 0) {
            launch.failed(uiText("Не удалось запустить игру: ", "Native game start failed: ") + result);
            finish();
            return;
        }
        statusHandler.postDelayed(statusPoll, 250);
    }
"""
    source = replace_once(source, old_start, new_start, "launcher-aware native start")
    source = replace_once(
        source,
        "    protected void onDestroy() {\n        guard.close();\n",
        "    protected void onDestroy() {\n        statusHandler.removeCallbacks(statusPoll);\n        guard.close();\n",
        "stop launcher status monitor",
    )
    return source


def main() -> int:
    manifest = ROOT / "android/app/AndroidManifest.xml"
    spec = ROOT / "android/port.json"
    if not manifest.is_file() or not spec.is_file():
        raise SystemExit("android/app/AndroidManifest.xml and android/port.json must exist")
    if not re.search(r'package="io\.github\.ds2port"', manifest.read_text(encoding="utf-8")):
        raise SystemExit("Android manifest package must be io.github.ds2port")
    JAVA.mkdir(parents=True, exist_ok=True)
    for name, source_path in SOURCES.items():
        if not source_path.is_file():
            raise SystemExit(f"Missing reviewed Android source: {source_path.relative_to(ROOT)}")
        text = source_path.read_text(encoding="utf-8")
        if name == "GameActivity.java" and "String uiText(String russian, String english)" not in text:
            raise SystemExit("GameActivity is missing the localized launcher text helper")
        if name == "TouchPad.java" and "game.uiText(" not in text:
            raise SystemExit("TouchPad is missing Russian/English localization calls")
        if name == "GameActivity.java":
            text = integrate_game_activity(text)
        target = JAVA / name
        target.write_text(text, encoding="utf-8", newline="\n")
        print(f"staged {target.relative_to(ROOT)} ({len(text)} chars)")
    print("Android app sources staged; launcher owns the MAIN/LAUNCHER entry point.")
    print("Launcher integration: ru/en localization, renderer/options handoff, first-frame and exit reporting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
