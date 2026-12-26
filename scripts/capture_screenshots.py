import asyncio
import json
import os
import re
import urllib.request
from io import BytesIO
from PIL import Image
from playwright.async_api import async_playwright

ROOT = r"d:\Gemini\Studio0808"
SHOT_DIR = os.path.join(ROOT, "screenshots")
ASSETS_DIR = os.path.join(ROOT, "assets")
os.makedirs(SHOT_DIR, exist_ok=True)
os.makedirs(ASSETS_DIR, exist_ok=True)

# Direct high-res app screenshots from GitHub repos / local files
DIRECT_IMAGE_OVERRIDES = {
    16: "https://raw.githubusercontent.com/begin0808/QPhoneMirror/main/assets/screenshots/07_themes_showcase.png",
    47: "https://raw.githubusercontent.com/begin0808/Course_Scheduling_System/main/docs/manual-img/04-workbench.png",
}

def make_slug(idx, title, url):
    m = re.search(r"https?://[^/]+/([^/?#]+)", url)
    if url == "#":
        return f"p{idx:02d}_offline"
    if "gemini.google.com/share/" in url:
        return f"p{idx:02d}_gemini"
    if "begin0808.github.io/studio0808/" in url:
        fname = url.split("/")[-1].replace(".html", "").lower()
        return f"p{idx:02d}_{fname}"
    host = re.sub(r"^https?://", "", url).split("/")[0]
    if host == "begin0808.github.io" and m:
        return f"p{idx:02d}_{m.group(1).lower()}"
    base = host.split(".")[0].lower()
    return f"p{idx:02d}_{base}"

def save_optimized_jpg(raw_bytes, out_path, target_size=(720, 450)):
    im = Image.open(BytesIO(raw_bytes)).convert("RGB")
    # Crop/fit cleanly to 16:10 keeping top alignment
    tw, th = target_size
    src_ratio = im.width / im.height
    dst_ratio = tw / th
    if abs(src_ratio - dst_ratio) > 0.02:
        if src_ratio > dst_ratio:
            new_w = int(im.height * dst_ratio)
            left = (im.width - new_w) // 2
            im = im.crop((left, 0, left + new_w, im.height))
        else:
            new_h = int(im.width / dst_ratio)
            im = im.crop((0, 0, im.width, min(im.height, new_h)))
    im = im.resize((tw, th), Image.Resampling.LANCZOS)
    im.save(out_path, format="WEBP", quality=78, method=6)

def build_avatar():
    src = os.path.join(ROOT, "image", "10_藏青夾克外套_自信正面.webp")
    dst = os.path.join(ASSETS_DIR, "avatar.webp")
    if os.path.exists(src):
        im = Image.open(src).convert("RGB")
        im.thumbnail((420, 560), Image.Resampling.LANCZOS)
        im.save(dst, format="JPEG", quality=85, optimize=True, progressive=True)
        print(f"Avatar created: {dst} ({os.path.getsize(dst)} bytes)")

async def capture_one(context, sem, item, slug):
    idx = item["idx"]
    url = item["url"]
    out_path = os.path.join(SHOT_DIR, f"{slug}.webp")

    if url == "#":
        return (idx, slug, "OFFLINE", "")

    if idx in DIRECT_IMAGE_OVERRIDES:
        try:
            req = urllib.request.Request(DIRECT_IMAGE_OVERRIDES[idx], headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=20).read()
            save_optimized_jpg(raw, out_path)
            print(f"OK [direct] {slug}")
            return (idx, slug, "OK", "")
        except Exception as e:
            print(f"FAIL [direct] {slug}: {e}")
            return (idx, slug, "FAIL", str(e))

    async with sem:
        page = await context.new_page()
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=22000)
            await page.wait_for_timeout(2800)
            title_now = await page.title()
            raw = await page.screenshot(type="png")
            save_optimized_jpg(raw, out_path)
            print(f"OK [{idx:02d}] {slug} | page_title={title_now[:40]}")
            return (idx, slug, "OK", title_now)
        except Exception as e:
            print(f"FAIL [{idx:02d}] {slug}: {e}")
            return (idx, slug, "FAIL", str(e))
        finally:
            await page.close()

async def main():
    build_avatar()
    with open(r"C:\Users\begin\.gemini\antigravity\brain\85ce0a42-0b80-4230-8cf6-818437078ac8\scratch\all_projects.json", encoding="utf-8") as f:
        projects = json.load(f)

    launch_kwargs = {"headless": True}
    for exe in [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]:
        if os.path.exists(exe):
            launch_kwargs["executable_path"] = exe
            break

    async with async_playwright() as p:
        browser = await p.chromium.launch(**launch_kwargs)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            device_scale_factor=1,
            locale="zh-TW",
        )
        sem = asyncio.Semaphore(6)
        tasks = []
        slug_map = {}
        for item in projects:
            slug = make_slug(item["idx"], item["title"], item["url"])
            slug_map[item["idx"]] = slug
            tasks.append(capture_one(context, sem, item, slug))
        results = await asyncio.gather(*tasks)
        await browser.close()

    # Save enriched mapping
    res_map = {r[0]: {"slug": r[1], "status": r[2], "page_title": r[3]} for r in results}
    for item in projects:
        info = res_map[item["idx"]]
        item["slug"] = info["slug"]
        item["shot"] = f"screenshots/{info['slug']}.webp" if info["status"] == "OK" else ""
        item["shot_status"] = info["status"]
        item["captured_title"] = info["page_title"]

    out_json = r"C:\Users\begin\.gemini\antigravity\brain\85ce0a42-0b80-4230-8cf6-818437078ac8\scratch\all_projects_with_shots.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(projects, f, ensure_ascii=False, indent=2)

    ok_cnt = sum(1 for r in results if r[2] == "OK")
    fail_cnt = sum(1 for r in results if r[2] == "FAIL")
    off_cnt = sum(1 for r in results if r[2] == "OFFLINE")
    print(f"DONE! OK={ok_cnt}, FAIL={fail_cnt}, OFFLINE={off_cnt}")

if __name__ == "__main__":
    asyncio.run(main())
