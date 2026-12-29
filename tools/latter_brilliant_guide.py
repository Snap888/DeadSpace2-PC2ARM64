"""Assemble the two printable guides and the offline interactive page for R1.0.5."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "docs/controls"
NAME = "DS2-R1.0.5-Latter-Brilliant"
LANGS = ("zh-Hans", "en")

# Keep the original content of earlier offline guides reproducible.
LEGACY_TEXT = [
    ("可选陀螺仪辅助转向。持物锁定后，左上可收取或长按放下。",
     "固定触控预设。体感未接入，按键位置随屏幕比例略有不同。"),
    ("Optional gyro aiming. With lock on, tap Collect or hold Drop at the top left.",
     "Fixed touch preset. No motion controls. Positions vary with screen size."),
    ("默认点右侧空白投掷。开启持物锁定后，改点「投掷」。",
     "抓住后，点右侧空白处投掷，点「解除」放下。"),
    ("Tap right to throw. With lock on, use Throw instead.",
     "Tap empty space on the right to throw. Tap Release to drop."),
    ("转向默认增强，可在设置中改为标准或原版。陀螺仪默认关闭。",
     "固定触控预设 · 体感操作暂未接入"),
    ("Swipes default to Boosted. Try Standard or Original for slower turns. Gyroscope starts off.",
     "Fixed touch preset · Motion controls are pending"),
    ("默认点右侧空白处投掷，点「解除」放下。开启「念力持物锁定」后，右侧只转镜头。停下连点，等念力键显示「投掷」再点。左上角可收取或长按放下。",
     "抓住后点右侧空白处投掷，点「解除」放下。"),
    ("By default, tap an empty area on the right to throw or Release to drop. With Kinesis lock on, right-side swipes only turn the camera. Stop tapping and wait for Throw on the Kinesis button. Tap Collect or hold Drop at the top left.",
     "Tap open space on the right to throw or Release to drop."),
]


def version_text(text, tag):
    if tag == "R1.0.5":
        return text
    if tag == "R1.0.4":
        return text.replace("1.0.5", "1.0.4")
    if tag == "R1.0.3":
        return text.replace("1.0.5", "1.0.3")
    if tag == "R1.0.2":
        return text.replace("1.0.5", "1.0.2")
    if tag == "R1.0.0":
        return text.replace("1.0.5", "1.0.0")
    if tag not in ("R0.9.4", "R0.9.5", "R0.9.6"):
        raise ValueError(tag)
    if tag != "R0.9.6":
        for new, prior in LEGACY_TEXT:
            text = text.replace(new, prior)
    return text.replace("R1.0.5", tag).replace("1.0.5", "0.85." + tag.rsplit(".", 1)[1])


def illustration(lang, tag="R1.0.5"):
    svg = (ART / f"latter-brilliant.{lang}.svg").read_text(encoding="utf-8")
    node = ET.fromstring(svg)
    if node.get("viewBox") != "0 0 1120 1824" or svg.count('id="corner-key"') != 1:
        raise ValueError("Unexpected illustration dimensions or controls")
    if "Latter_Brilliant compat" not in svg or "R1.0.4" not in svg:
        raise ValueError("Unexpected preset or version")
    return version_text(svg.strip().replace("1.0.4", "1.0.5"), tag)


def offline_page(tag="R1.0.5"):
    page = (ART / "latter-brilliant.template.html").read_text(encoding="utf-8")
    for lang, marker in zip(LANGS, ("<!--ZH_ART-->", "<!--EN_ART-->")):
        if page.count(marker) != 1:
            raise ValueError("Missing inline illustration slot")
        page = page.replace(marker, illustration(lang))
    return version_text(page.replace("1.0.4", "1.0.5"), tag).encode("utf-8")


def render(directory):
    from playwright.sync_api import sync_playwright

    directory.mkdir(exist_ok=True, parents=True)
    (directory / f"{NAME}.html").write_bytes(offline_page())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1120, "height": 1824})
        for lang in LANGS:
            page.set_content("<style>html,body{background:#060f17;margin:0}svg{display:block}</style>"
                             + illustration(lang))
            page.evaluate("document.fonts.ready")
            page.screenshot(path=str(directory / f"{NAME}.{lang}.png"))
        browser.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, help="Output directory for the HTML and localized PNGs")
    render(cli.parse_args().directory)
