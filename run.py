import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
import sys
from zoneinfo import ZoneInfo

import pandas as pd
import requests

from config import ANCHOR, ANCHOR_BACKUP, DATA, OUT, ROOT, THRESHOLDS
from src.collect import catalog, collect, search_trend
from src.demo import build
from src.evidence import usage_snapshot
from src.evaluate import calibrate, evaluate, manual_score, screen_groups
from src.normalize import anchor_quality, normalize_series, quality
from src.pipeline import save, signals, timeline
from src.report import casecharts, packet, weekly
from src.youtube import collect_titles

DEMO_END = pd.Timestamp("2026-10-19")


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def series_from(path, required=True):
    if path.exists():
        return pd.read_csv(path, parse_dates=["date"])
    if required:
        raise ValueError(f"{path.name} 파일이 필요합니다. 먼저 수집 명령을 실행하세요.")
    return pd.DataFrame(columns=["id", "audience", "date", "S", "G"])


def evaluate_run(path, historical, *, tag="기준", demo=False, screen_only=False):
    history = series_from(path / "backtest_timeline.csv")
    screening, groups = screen_groups(history, historical)
    save(screening, path / "backtest_screening.csv")
    if screen_only:
        return
    config = path / "calibration.json"
    floor = json.loads(config.read_text())["rise_level"] if config.exists() else None
    scored, matrix, metrics = evaluate(screening, groups, floor)
    save(scored, path / f"backtest_{tag}.csv")
    matrix.rename_axis("actual").to_csv(path / f"confusion_{tag}.csv", encoding="utf-8-sig")
    write_json(path / f"metrics_{tag}.json", {"demo": demo, "tag": tag, "thresholds": {
        **THRESHOLDS, "rise_level": floor if floor is not None else THRESHOLDS["rise_level"]}, **metrics})
    reports = path / "reports" / tag
    reports.mkdir(parents=True, exist_ok=True)
    packet(scored, reports)
    casecharts(scored, reports)


def set_calibration(path, historical):
    screening, groups = screen_groups(series_from(path / "backtest_timeline.csv"), historical)
    write_json(path / "calibration.json", {"rise_level": calibrate(screening, groups)})


def show_signals(path, live, end, *, demo=False):
    settings = path / "calibration.json"
    floor = json.loads(settings.read_text())["rise_level"] if settings.exists() else None
    return signals(live, series_from(path / "live_timeline.csv", required=False),
                   end, path, demo=demo, rise_level=floor)


def snapshot(path):
    stamp = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y%m%d-%H%M%S-%f")
    destination = path / "snapshots" / stamp
    destination.mkdir(parents=True)
    artifacts = sorted(p for p in path.rglob("*") if p.is_file() and
                       p.relative_to(path).parts[0] not in {"snapshots", "demo"})
    effective = dict(THRESHOLDS)
    if (path / "calibration.json").exists():
        fitted = json.loads((path / "calibration.json").read_text())["rise_level"]
        if fitted is not None:
            effective["rise_level"] = fitted
    manifest = {"thresholds": effective, "anchor": ANCHOR, "anchor_backup": ANCHOR_BACKUP,
                "data_date": pd.read_csv(path / "timing.csv").date.max(),
                "code": {}, "artifacts": {}, "inputs": {}}
    for file in [ROOT / "run.py", ROOT / "config.py", ROOT / "app.py", *sorted((ROOT / "src").glob("*.py"))]:
        manifest["code"][str(file.relative_to(ROOT))] = hashlib.sha256(file.read_bytes()).hexdigest()
    for file in [DATA / name for name in ("memes.csv", "tiktok_manual.csv", "instagram_manual.csv",
                                         "risk_overrides.csv", "meme_cards.md", "meme_cards_v4.md")] + [
            usage_snapshot() / name for name in ("memes.csv", "comments.csv",
                                                 f"comment_reactions_{usage_snapshot().name}.csv")]:
        if not file.exists():
            continue
        manifest["inputs"][str(file.relative_to(ROOT))] = hashlib.sha256(file.read_bytes()).hexdigest()
    for file in artifacts:
        relative = file.relative_to(path)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, target)
        manifest["artifacts"][str(relative)] = hashlib.sha256(file.read_bytes()).hexdigest()
    write_json(destination / "manifest.json", manifest)
    return destination


def run(command, *, end=None, path=OUT, tag="기준", candidates=None, sheet=None):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    today = pd.Timestamp(datetime.now(ZoneInfo("Asia/Seoul")).date())
    explicit_date = end is not None
    end = pd.Timestamp(end) if end is not None else (DEMO_END if command == "demo" else today - pd.Timedelta(days=2))
    if command in {"find-window", "collect-backtest", "prep"}:
        window = path / "backtest_window.csv"
        if not explicit_date:
            end = pd.Timestamp(pd.read_csv(window).end.iloc[0]) if window.exists() else pd.Timestamp("2026-09-30")
        if command in {"prep", "find-window"}:
            save(pd.DataFrame([{"start": str((end - pd.Timedelta(days=364)).date()),
                                "end": str(end.date())}]), window)
        if command == "find-window":
            return
    if command == "demo":
        memes, raw = build(end)
        live, historical = (memes.loc[memes["set"].eq(group)] for group in ("live", "backtest"))
        save(memes, path / "memes.csv")
        history = timeline(raw)
        save(history.loc[history.id.isin(live.id)], path / "live_timeline.csv")
        save(history.loc[history.id.isin(historical.id)], path / "backtest_timeline.csv")
        set_calibration(path, historical)
        evaluate_run(path, historical, tag=tag, demo=True)
        verdicts = show_signals(path, live, end, demo=True)
        weekly(verdicts, pd.read_csv(path / "top5.csv"), path, demo=True)
        return
    memes = catalog()
    live, historical = (memes.loc[memes["set"].eq(group)] for group in ("live", "backtest"))
    if command == "hub-test":
        ratios = search_trend({"primary": [ANCHOR], "backup": [ANCHOR_BACKUP]}, end)
        if not ratios.gt(0).any().all():
            raise ValueError("앵커 검색어의 양수 응답이 없습니다.")
    elif command == "anchor-check":
        groups = {word: [word] for word in (candidates or "날씨,지도,번역,환율,계산기").split(",")}
        records = []
        words = list(groups)
        for target in (False, True):
            for offset in range(0, len(words), 5):
                ratios = search_trend({k: groups[k] for k in words[offset:offset + 5]}, end, target=target)
                records.extend(dict(anchor=word, audience="women25_34" if target else "all",
                                    **anchor_quality(ratios[word])) for word in ratios)
        sizes = pd.DataFrame(records).sort_values(["zero_rate", "cv", "drift"])
        sizes["status"] = (sizes.zero_rate.le(THRESHOLDS["anchor_zero_max"]) &
                           sizes.cv.le(THRESHOLDS["anchor_cv_max"]) &
                           sizes.drift.le(THRESHOLDS["anchor_drift_max"])).map({True: "ok", False: "점검"})
        save(sizes, path / "anchor_check.csv")
    elif command == "pilot":
        raw = collect(live.head(4), end)
        save(quality(normalize_series(raw)), path / "pilot_quality.csv")
    elif command in {"daily", "collect-backtest", "prep"}:
        subset = live if command == "daily" else historical
        label = "live" if command == "daily" else "backtest"
        raw = collect(subset, end)
        save(raw, path / f"{label}_raw.csv")
        save(timeline(raw), path / f"{label}_timeline.csv")
        if command == "daily":
            show_signals(path, live, end)
        if command == "prep":
            set_calibration(path, historical)
            evaluate_run(path, historical, tag=tag)
    elif command == "calibrate":
        set_calibration(path, historical)
    elif command in {"backtest", "screen"}:
        evaluate_run(path, historical, tag=tag, screen_only=command == "screen")
    elif command in {"judge", "signals", "risk", "weekly", "report"}:
        historical_live = series_from(path / "live_timeline.csv", required=False)
        if not historical_live.empty:
            latest = historical_live.loc[historical_live.date.le(end), "date"].max()
            end = latest if pd.notna(latest) else end
        verdicts = show_signals(path, live, today if not explicit_date and historical_live.empty else end)
        if command in {"weekly", "report"}:
            weekly(verdicts, pd.read_csv(path / "top5.csv"), path)
    elif command == "youtube":
        selected = live.loc[live.v4_october.eq("Y")]
        collect_titles(selected, end, path, discovery_memes=live)
    elif command == "all":
        run("daily", end=end, path=path)
        run("weekly", end=end, path=path)
        from dotenv import dotenv_values
        import os
        env = {**dotenv_values(ROOT / ".env"), **os.environ}
        if env.get("MEMETA_YOUTUBE_API_KEY") or env.get("YOUTUBE_API_KEY"):
            run("youtube", end=end, path=path)
    elif command == "manual-score":
        if sheet is None:
            raise ValueError("--sheet에 세 평가자가 작성한 CSV를 지정하세요.")
        write_json(path / "manual_score.json", manual_score(pd.read_csv(sheet, dtype=str)))
    elif command == "freeze":
        if not (path / "timing.csv").exists():
            raise ValueError("스냅샷을 만들려면 판정표가 필요합니다.")
        print(snapshot(path))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices="demo hub-test anchor-check pilot prep find-window collect-backtest calibrate backtest screen daily judge signals risk weekly report youtube all manual-score freeze".split())
    parser.add_argument("--as-of", type=lambda date: pd.Timestamp(datetime.strptime(date, "%Y-%m-%d")))
    parser.add_argument("--tag", default="기준")
    parser.add_argument("--candidates")
    parser.add_argument("--sheet", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.tag.replace("_", "").replace("-", "").isalnum():
        parser.error("--tag에는 문자, 숫자, 밑줄, 하이픈을 사용할 수 있습니다.")
    output = args.output or (OUT / "demo" if args.command == "demo" else OUT)
    try:
        run(args.command, end=args.as_of, path=output, tag=args.tag,
            candidates=args.candidates, sheet=args.sheet)
    except (requests.RequestException, ValueError, OSError) as error:
        print(f"실행 실패 · {error}", file=sys.stderr)
        return 1
    print(f"{args.command} 완료 · {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
