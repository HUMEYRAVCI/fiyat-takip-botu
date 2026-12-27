"""Zamanlayıcı (Hümeyra): main.run() akışını belirli aralıklarla otomatik çalıştırır.

Kullanım:
    python scheduler.py --every 6 --unit hours             # 6 saatte bir gerçek tarama
    python scheduler.py --every 1 --unit days --no-initial # ilk taramayı hemen yapma

Durdurmak için terminalde Ctrl+C.
"""
import argparse
import inspect
import time
import traceback
from datetime import datetime

import schedule

import main

UNITS = ("minutes", "hours", "days")


def safe_job(demo=False, runner=None):
    """Bir tarama çalıştırır. Hata olursa programı durdurmaz, bir sonraki turu bekler."""
    runner = runner or main.run
    print(f"\n=== Tarama başladı: {datetime.now():%d.%m.%Y %H:%M:%S} ===")
    try:
        if "demo" in inspect.signature(runner).parameters:
            runner(demo=demo)
        else:
            runner()
    except Exception:
        print("[HATA] Tarama sırasında beklenmeyen hata, bir sonraki turda tekrar denenecek:")
        traceback.print_exc()


def build_schedule(every, unit, demo=False, runner=None):
    """Belirtilen aralıkta çalışacak bir zamanlayıcı kurar ve döndürür."""
    if unit not in UNITS:
        raise ValueError(f"unit şunlardan biri olmalı: {', '.join(UNITS)}")
    if every < 1:
        raise ValueError("every en az 1 olmalı")

    sched = schedule.Scheduler()
    attr = unit[:-1] if every == 1 else unit
    getattr(sched.every(every), attr).do(safe_job, demo=demo, runner=runner)
    return sched


def run_forever(sched):
    try:
        while True:
            sched.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nZamanlayıcı durduruldu.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Otomatik gerçek kitap fiyat taraması")
    parser.add_argument("--every", type=int, default=6, help="kaç birimde bir (varsayılan 6)")
    parser.add_argument("--unit", choices=UNITS, default="hours", help="birim (varsayılan hours)")
    parser.add_argument("--no-initial", action="store_true", help="başlangıçta hemen tarama yapma")
    args = parser.parse_args()

    scheduler = build_schedule(args.every, args.unit)
    print(f"Zamanlayıcı başladı: her {args.every} {args.unit} bir gerçek tarama yapılacak. Durdurmak için Ctrl+C.")
    if not args.no_initial:
        safe_job()
    run_forever(scheduler)
