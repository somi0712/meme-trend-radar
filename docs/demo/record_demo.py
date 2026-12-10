"""웹앱 시연 영상(memeta_demo.mp4)과 화면 캡처를 다시 만든다.

사용 (프로젝트 폴더에서):
    .venv/bin/streamlit run app.py --server.headless true --server.port 8501   # 터미널 1
    .venv/bin/python docs/demo/record_demo.py                                  # 터미널 2
"""
import shutil
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
RAW = HERE / "_raw"
URL = "http://localhost:8501"

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    context = browser.new_context(viewport={"width": 1280, "height": 800}, record_video_dir=str(RAW),
                                  record_video_size={"width": 1280, "height": 800})
    page = context.new_page()
    page.goto(URL)
    page.get_by_text("검색량 판정 기준일").wait_for(timeout=60000)

    def settle(ms=2500):
        page.wait_for_timeout(ms)

    def shot(name):
        page.screenshot(path=str(HERE / f"{name}.png"))

    def scroll(steps, delta=420, pause=1500):
        page.mouse.move(640, 500)
        for _ in range(steps):
            page.mouse.wheel(0, delta)
            page.wait_for_timeout(pause)

    def top():
        page.mouse.move(640, 500)
        page.mouse.wheel(0, -20000)
        settle(800)

    def tab(name):
        top()
        page.get_by_role("tab", name=name).click()
        settle()

    settle(4000)
    examples = page.locator('[class*="st-key-example_"] button')

    # 1) 예시 질문: 판정 → 타이밍·반응·위험 → 검색 추세 → 근거
    examples.nth(0).click()
    page.get_by_text("결정 이유").wait_for()
    settle()
    scroll(1, 380)
    shot("01_ask_verdict")
    scroll(4)

    # 2) 댓글 표본이 많은 밈
    top()
    examples.nth(1).click()
    settle(3000)
    scroll(1, 380)
    shot("02_ask_comments")
    scroll(2)

    # 3) 데이터에 없는 밈은 판정 보류
    top()
    examples.nth(2).click()
    page.get_by_text("오늘의 판정 대상에 없습니다").wait_for()
    settle(3500)
    shot("03_ask_unknown")

    # 4) 전체 판정표와 이름 검색
    tab("전체 판정")
    scroll(1, 330)
    shot("04_board")
    top()
    box = page.get_by_label("밈 이름 검색")
    box.fill("챌린지")
    box.press("Enter")
    settle(3500)

    # 5) 업종별
    tab("업종별 추천")
    scroll(1, 330)
    shot("05_industry")

    # 6) 판정 방법
    tab("판정 방법")
    shot("06_method")
    settle(2000)

    video = page.video.path()
    context.close()
    browser.close()

subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(HERE / "memeta_demo.mp4")], check=True)
shutil.rmtree(RAW)
print("저장:", HERE / "memeta_demo.mp4")
