"""Top-level ``afp`` command — minimal CLI for diagnostics and bootstrap.

Subcommands::

    afp version
    afp init-db
    afp list-strategies
    afp telegram-check
    afp live-once          # one live-provider poll, dispatch, exit
    afp backend            # alias of afp-backend
    afp ui                 # alias of afp-ui
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from afp.logger import get_logger, setup_logging

log = get_logger("cli")


def _cmd_version(_: argparse.Namespace) -> int:
    from afp import __version__

    print(f"ai-football-predictor {__version__}")
    return 0


def _cmd_init_db(_: argparse.Namespace) -> int:
    from afp.db import init_db

    init_db()
    print("Database initialised.")
    return 0


def _cmd_list_strategies(_: argparse.Namespace) -> int:
    from afp.strategies import list_strategies

    for meta in list_strategies():
        print(f"- {meta.key:<24} {meta.name}")
    return 0


def _cmd_telegram_check(_: argparse.Namespace) -> int:
    from afp.telegram_bot.publisher import TelegramPublisher

    publisher = TelegramPublisher()
    ok = asyncio.run(publisher.check())
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


def _cmd_live_once(args: argparse.Namespace) -> int:
    from afp.live.factory import build_manager
    from afp.services.signal_dispatcher import SignalDispatcher

    async def _run() -> int:
        dispatcher = SignalDispatcher()
        manager = build_manager()
        try:
            snaps = await manager.fetch_live_snapshots()
        finally:
            await manager.close()
        active = manager.active_provider_name() or "<none>"
        print(f"Fetched {len(snaps)} live snapshots via provider={active}.")
        if args.verbose:
            for h in manager.health():
                print(
                    f"  · {h.name:<14} status={h.status} "
                    f"ok={h.last_ok_at} fails={h.consecutive_failures} "
                    f"err={h.last_error or ''}"
                )
        triggered_total = 0
        for snap in snaps:
            try:
                signals = await dispatcher.evaluate(snap)
            except Exception as exc:
                log.warning("dispatch failed for {}: {}", snap.external_id, exc)
                continue
            triggered = [s for s in signals if s.triggered]
            triggered_total += len(triggered)
            if triggered and args.verbose:
                print(f"  {snap.home_team} — {snap.away_team}:")
                for s in triggered:
                    print(f"    [{s.strategy_key}] {s.market} = {s.pick} ({s.confidence}%)")
        print(f"Total triggered signals: {triggered_total}")
        return 0

    return asyncio.run(_run())


def _cmd_backend(_: argparse.Namespace) -> int:
    from afp.api.app import run

    run()
    return 0


def _cmd_ui(_: argparse.Namespace) -> int:
    from afp.ui.main import main as ui_main

    return int(ui_main() or 0)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="afp", description="AI Football Predictor CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("version").set_defaults(func=_cmd_version)
    sub.add_parser("init-db").set_defaults(func=_cmd_init_db)
    sub.add_parser("list-strategies").set_defaults(func=_cmd_list_strategies)
    sub.add_parser("telegram-check").set_defaults(func=_cmd_telegram_check)
    p_live = sub.add_parser("live-once", help="One-shot live-provider poll + dispatch")
    p_live.add_argument("--verbose", "-v", action="store_true")
    p_live.set_defaults(func=_cmd_live_once)
    sub.add_parser("backend", help="Run FastAPI backend").set_defaults(func=_cmd_backend)
    sub.add_parser("ui", help="Run desktop UI").set_defaults(func=_cmd_ui)

    return parser


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    parser = _build_parser()
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
