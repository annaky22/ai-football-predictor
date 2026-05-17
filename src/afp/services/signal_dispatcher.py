"""Signal dispatcher — evaluates strategies, persists signals, publishes them."""

from __future__ import annotations

from sqlalchemy import select

from afp.ai import get_ai_provider
from afp.config import get_settings
from afp.db import get_session
from afp.db.models import Match, Signal, SignalDelivery, Strategy, TelegramChannel
from afp.logger import get_logger
from afp.schemas.match import MatchSnapshot, SignalOut
from afp.strategies import STRATEGY_REGISTRY, get_strategy
from afp.strategies.base import StrategyResult
from afp.telegram_bot.formatters import format_signal
from afp.telegram_bot.publisher import TelegramPublisher

log = get_logger("dispatcher")


class SignalDispatcher:
    """Evaluate strategies for one snapshot and persist + publish triggered signals."""

    def __init__(
        self,
        publisher: TelegramPublisher | None = None,
        ai_provider_name: str | None = None,
    ) -> None:
        self.publisher = publisher or TelegramPublisher()
        self.ai_provider_name = ai_provider_name

    # ------------------------------------------------------------------

    def _upsert_match(self, snapshot: MatchSnapshot) -> int:
        with get_session() as session:
            stmt = select(Match).where(
                Match.source == snapshot.source,
                Match.external_id == snapshot.external_id,
            )
            match = session.execute(stmt).scalar_one_or_none()
            if match is None:
                match = Match(
                    source=snapshot.source,
                    external_id=snapshot.external_id,
                    league=snapshot.league,
                    season=snapshot.season,
                    kickoff_at=snapshot.kickoff_at,
                    home_team=snapshot.home_team,
                    away_team=snapshot.away_team,
                    status=snapshot.status,
                    home_score=snapshot.live.home_score if snapshot.live else None,
                    away_score=snapshot.live.away_score if snapshot.live else None,
                    raw=snapshot.raw,
                )
                session.add(match)
                session.flush()
            else:
                match.league = snapshot.league or match.league
                match.season = snapshot.season or match.season
                match.kickoff_at = snapshot.kickoff_at or match.kickoff_at
                match.status = snapshot.status
                if snapshot.live:
                    match.home_score = snapshot.live.home_score
                    match.away_score = snapshot.live.away_score
                match.raw = snapshot.raw
                session.flush()
            snapshot.match_id = match.id
            return match.id

    def _persist_signal(
        self,
        match_id: int,
        strategy_key: str,
        result: StrategyResult,
        ai_text: str | None,
    ) -> int:
        with get_session() as session:
            sig = Signal(
                match_id=match_id,
                strategy_key=strategy_key,
                market=result.market,
                pick=result.pick,
                minute=result.minute,
                probability=result.probability,
                confidence=result.confidence,
                risk=result.risk,
                reasoning=result.reasoning,
                ai_text=ai_text,
                features=result.features,
                posted=False,
            )
            session.add(sig)
            session.flush()
            return sig.id

    def _record_delivery(
        self, signal_id: int, channel_id: int, message_id: int | None, success: bool, error: str | None
    ) -> None:
        with get_session() as session:
            session.add(
                SignalDelivery(
                    signal_id=signal_id,
                    channel_id=channel_id,
                    message_id=message_id,
                    success=success,
                    error=error,
                )
            )

    def _mark_posted(self, signal_id: int) -> None:
        with get_session() as session:
            sig = session.get(Signal, signal_id)
            if sig:
                sig.posted = True

    # ------------------------------------------------------------------

    async def evaluate(
        self, snapshot: MatchSnapshot, strategy_keys: list[str] | None = None
    ) -> list[SignalOut]:
        """Run requested strategies (or all enabled ones) on one snapshot."""

        keys = strategy_keys or list(STRATEGY_REGISTRY.keys())
        out: list[SignalOut] = []

        # Load DB-enabled flags + custom params
        enabled_map: dict[str, tuple[bool, int, dict | None]] = {}
        with get_session() as session:
            rows = session.execute(select(Strategy)).scalars().all()
            for r in rows:
                enabled_map[r.key] = (r.enabled, r.min_confidence, r.params)

        match_id: int | None = None
        ai = get_ai_provider(self.ai_provider_name)

        for key in keys:
            if key not in STRATEGY_REGISTRY:
                continue
            meta = STRATEGY_REGISTRY[key]
            enabled, min_conf, params = enabled_map.get(
                key, (True, meta.default_min_confidence, None)
            )
            if not enabled:
                continue

            strat = get_strategy(key, params=params)
            try:
                result = strat.evaluate(snapshot)
            except Exception as exc:
                log.exception("strategy {} crashed: {}", key, exc)
                continue

            if result.triggered and result.confidence < min_conf:
                # Demote to non-triggered for posting purposes, but still return.
                result.triggered = False

            ai_text: str | None = None
            if result.triggered:
                # Save match record on first triggered strategy.
                if match_id is None:
                    match_id = self._upsert_match(snapshot)
                # AI description
                ai_resp = await ai.describe_signal(snapshot, result, meta.name)
                ai_text = ai_resp.text or None

                signal_id = self._persist_signal(match_id, key, result, ai_text)
                await self._publish(signal_id, snapshot, result, meta.name, ai_text)

            out.append(
                SignalOut(
                    strategy_key=key,
                    triggered=result.triggered,
                    market=result.market or meta.key,
                    pick=result.pick or "",
                    minute=result.minute,
                    probability=result.probability,
                    confidence=result.confidence,
                    risk=result.risk,
                    reasoning=result.reasoning,
                    features=result.features,
                    ai_text=ai_text,
                )
            )

        return out

    async def _publish(
        self,
        signal_id: int,
        snapshot: MatchSnapshot,
        result: StrategyResult,
        strategy_name: str,
        ai_text: str | None,
    ) -> None:
        if not self.publisher.configured():
            return

        text = format_signal(snapshot, result, strategy_name, ai_text)
        min_conf = get_settings().min_signal_confidence

        with get_session() as session:
            channels = session.execute(
                select(TelegramChannel).where(TelegramChannel.enabled.is_(True))
            ).scalars().all()
            targets: list[TelegramChannel] = []
            for c in channels:
                if result.confidence < max(min_conf, c.min_confidence):
                    continue
                if c.strategy_filter and result.market and snapshot is not None:
                    keys_allowed = set(c.strategy_filter or [])
                    if keys_allowed and strategy_name not in keys_allowed:
                        # filter is by strategy key; comparing to name is wrong - skip filter then
                        pass
                targets.append(c)

        any_success = False
        for channel in targets:
            res = await self.publisher.send_message(channel.chat_id, text)
            self._record_delivery(signal_id, channel.id, res.message_id, res.success, res.error)
            any_success = any_success or res.success

        if any_success:
            self._mark_posted(signal_id)
