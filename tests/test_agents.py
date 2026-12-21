from __future__ import annotations

from datetime import datetime, timezone

from app.agents.chart_agent import ChartAgent
from app.agents.conversation import ConversationAgent
from app.agents.endurance_analyst import EnduranceAnalystAgent
from app.agents.orchestrator import OrchestratorAgent
from app.agents.strength_analyst import StrengthAnalystAgent
from app.clients.gemini import GeminiDailyCapExceeded
from app.memory.session import SessionManager, contains_pronoun, soft_confirmation_prefix
from app.models.agent_io import ChartSelection
from app.models.enums import FocusType, Intent, RunClassification
from app.models.session import FocusRef
from app.models.workout import EnduranceWorkoutContext, StrengthWorkoutContext
from tests.conftest import FakeRedis


class _FailingGemini:
    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    def generate_structured(self, **kwargs):
        raise self._exc


def test_orchestrator_falls_back_to_conversation_on_error():
    agent = OrchestratorAgent(_FailingGemini(RuntimeError("boom")), "m")
    out = agent.route(session_context="", user_message="hi")
    assert out.intent == Intent.UNCLEAR
    assert out.route_to == "conversation"


def test_chart_agent_rejects_invented_chart_ids():
    class _InventedGemini:
        def generate_structured(self, **kwargs):
            return ChartSelection(chart_id="z99_fake", params=[], caption="fake")

    agent = ChartAgent(_InventedGemini(), "m")
    sel = agent.select(
        session_context="",
        available_data_keys_json="[]",
        trigger_reason="chart",
        default_chart_id="s01_volume_by_muscle",
    )
    assert sel.chart_id == "s01_volume_by_muscle"


def test_analysts_and_conversation_return_deterministic_fallbacks_on_cap():
    now = datetime(2026, 7, 1, tzinfo=timezone.utc)
    s_ctx = StrengthWorkoutContext(
        strava_activity_id=1,
        title="Push",
        start_time=now,
        duration_s=3600,
        total_volume_kg=4000,
        working_set_count=12,
        total_reps=90,
        density_kg_per_min=66.7,
        push_pull_ratio=1.8,
        upper_lower_ratio=None,
        avg_rpe=None,
        avg_rest_seconds=None,
    )
    e_ctx = EnduranceWorkoutContext(
        strava_activity_id=2,
        sport_type="Run",
        start_time=now,
        distance_m=5000,
        moving_time_s=1500,
        elapsed_time_s=1550,
        avg_hr=150,
        max_hr_observed=170,
        elevation_gain_m=40,
        pace_cv=None,
        grade_adjusted_pace_s_per_km=None,
        decoupling_pct=3.1,
        efficiency_factor=1.3,
        cadence_spm=174,
        cadence_cv=None,
        trimp=50,
        suffer_score=None,
        zone1_fade_pct=None,
        classification=RunClassification.EASY_RECOVERY,
        classification_confidence=0.8,
        classification_evidence=["85% Z1-Z2"],
    )

    cap = _FailingGemini(GeminiDailyCapExceeded("cap"))
    sa = StrengthAnalystAgent(cap, "m").analyze(
        context=s_ctx, recent_history_json="[]", raw_activity_text="", training_goal="Hybrid"
    )
    assert "4000 kg" in sa.headline

    ea = EnduranceAnalystAgent(cap, "m").analyze(
        context=e_ctx, recent_history_json="[]", raw_activity_text="", training_goal="Hybrid"
    )
    assert ea.classification == RunClassification.EASY_RECOVERY

    reply = ConversationAgent(cap, "m").reply(
        training_goal="Hybrid",
        session_context="",
        recent_turns="",
        fetched_data_json="{}",
        raw_activity_text="",
        user_message="how was it?",
    )
    assert "limit reached" in reply.reply_markdown.lower()


def test_session_memory_and_pronoun_prefix():
    redis = FakeRedis()
    mgr = SessionManager(redis, ttl_seconds=1800)
    focus = FocusRef(type=FocusType.WORKOUT, ref="1", label="Push Day", set_at=1.0, set_by="briefing")
    state, is_new = mgr.get_or_create(42, fallback_focus=focus)
    assert is_new is True
    mgr.save(state)

    loaded, is_new_2 = mgr.get_or_create(42)
    assert is_new_2 is False
    assert loaded.focus is not None and loaded.focus.label == "Push Day"
    assert contains_pronoun("how was it?") is True
    assert soft_confirmation_prefix(focus) == "Picking up on your Push Day — "

    mgr.forget(42)
    assert mgr.load(42) is None
