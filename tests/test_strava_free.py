from __future__ import annotations

import json
from io import BytesIO
from types import SimpleNamespace

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from api.index import create_app
from app.config import Settings
from app.memory.session import SessionManager
from app.models.history import ExerciseBests, SessionBests
from app.models.profile import AthleteProfile
from app.parsers.gpx_tcx import parse_activity_file
from app.parsers.quick_run import looks_like_strength_workout, parse_quick_run
from app.web import worker
from tests.conftest import FakeEventLog, FakeRedis, make_test_settings

_SAMPLE_GPX = b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
  <trk>
    <name>Evening Park Run</name>
    <type>running</type>
    <trkseg>
      <trkpt lat="12.9716" lon="77.5946"><ele>920</ele><time>2026-07-01T12:00:00Z</time>
        <extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>140</gpxtpx:hr><gpxtpx:cad>84</gpxtpx:cad></gpxtpx:TrackPointExtension></extensions>
      </trkpt>
      <trkpt lat="12.9760" lon="77.5946"><ele>925</ele><time>2026-07-01T12:03:00Z</time>
        <extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>148</gpxtpx:hr><gpxtpx:cad>86</gpxtpx:cad></gpxtpx:TrackPointExtension></extensions>
      </trkpt>
      <trkpt lat="12.9805" lon="77.5946"><ele>930</ele><time>2026-07-01T12:06:00Z</time>
        <extensions><gpxtpx:TrackPointExtension><gpxtpx:hr>152</gpxtpx:hr><gpxtpx:cad>87</gpxtpx:cad></gpxtpx:TrackPointExtension></extensions>
      </trkpt>
    </trkseg>
  </trk>
</gpx>"""

_SAMPLE_TCX = b"""<?xml version="1.0" encoding="UTF-8"?>
<TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">
  <Activities>
    <Activity Sport="Running">
      <Lap>
        <Track>
          <Trackpoint><Time>2026-07-02T06:00:00Z</Time><DistanceMeters>0</DistanceMeters><AltitudeMeters>10</AltitudeMeters><HeartRateBpm><Value>135</Value></HeartRateBpm></Trackpoint>
          <Trackpoint><Time>2026-07-02T06:05:00Z</Time><DistanceMeters>1000</DistanceMeters><AltitudeMeters>18</AltitudeMeters><HeartRateBpm><Value>145</Value></HeartRateBpm></Trackpoint>
        </Track>
      </Lap>
    </Activity>
  </Activities>
</TrainingCenterDatabase>"""


def _base_env_without_strava(**overrides):
    data = {
        "telegram_bot_token": "123456:token",
        "telegram_webhook_secret": "w" * 16,
        "telegram_owner_chat_id": 42,
        "gemini_api_key": "AIza" + "k" * 32,
        "database_url": "postgresql://u:p@localhost/db",
        "upstash_redis_rest_url": "https://r.upstash.io",
        "upstash_redis_rest_token": "tok",
        "qstash_token": "qt",
        "qstash_current_signing_key": "c" * 32,
        "qstash_next_signing_key": "n" * 32,
        "encryption_key": Fernet.generate_key().decode(),
        "internal_api_secret": "i" * 32,
    }
    data.update(overrides)
    return data


def test_settings_allows_strava_free_by_default_and_enforces_when_enabled():
    s = Settings(_env_file=None, **_base_env_without_strava())
    assert s.strava_enabled is False
    assert s.strava_client_id is None

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **_base_env_without_strava(strava_enabled=True))


def test_parse_gpx_and_tcx():
    act, streams, laps = parse_activity_file(_SAMPLE_GPX, "run.gpx")
    assert act["sport_type"] == "Run"
    assert act["name"] == "Evening Park Run"
    assert act["distance"] > 900
    assert act["average_heartrate"] == pytest.approx((140 + 148 + 152) / 3)
    assert act["total_elevation_gain"] == pytest.approx(10.0)
    assert "heartrate" in streams and "cadence" in streams
    assert laps == []

    t_act, t_streams, _ = parse_activity_file(_SAMPLE_TCX, "morning_run.tcx")
    assert t_act["distance"] == pytest.approx(1000.0)
    assert t_act["total_elevation_gain"] == pytest.approx(8.0)
    assert len(t_streams["time"]["data"]) == 2


def test_parse_quick_run_and_strength_detection():
    assert looks_like_strength_workout("Bench Press\nSet 1: 80 kg x 8") is True
    assert looks_like_strength_workout("Run 5 km in 28 min") is False

    parsed = parse_quick_run("Morning run 5.2 km in 29 min avg hr 152")
    assert parsed is not None
    act, streams, _ = parsed
    assert act["sport_type"] == "Run"
    assert act["distance"] == pytest.approx(5200.0)
    assert act["moving_time"] == pytest.approx(1740.0)
    assert act["average_heartrate"] == pytest.approx(152.0)
    assert "heartrate" in streams

    parsed_hms = parse_quick_run("Walk 3 mi 01:00:00")
    assert parsed_hms is not None
    assert parsed_hms[0]["sport_type"] == "Walk"
    assert parsed_hms[0]["distance"] == pytest.approx(4828.032)

    assert parse_quick_run("How was my 5 km run in 28 min?") is None
    assert parse_quick_run("Bench Press 80 kg x 8") is None


class _FakeTelegram:
    def __init__(self) -> None:
        self.messages: list[str] = []
        self.photos: list[str | None] = []

    def send_chat_action(self, chat_id: int, action: str = "typing") -> None:
        pass

    def send_markdown(self, chat_id: int, markdown: str, reply_markup=None) -> list[dict]:
        self.messages.append(markdown)
        return [{"ok": True, "result": {"message_id": len(self.messages)}}]

    def send_photo(self, chat_id: int, photo: BytesIO, caption_html: str | None = None) -> dict:
        self.photos.append(caption_html)
        return {"ok": True, "result": {"message_id": 100 + len(self.photos)}}

    def get_file_path(self, file_id: str) -> str:
        return "documents/evening.gpx"

    def download_file(self, file_path: str) -> bytes:
        return _SAMPLE_GPX


class _FakeHistory:
    def __init__(self) -> None:
        self.strength: list[dict] = []
        self.endurance: list[dict] = []
        self.raw_by_id: dict[int, dict] = {}

    def get_previous_occurrence(self, key, before):
        return None

    def get_exercise_bests(self, key, *, exclude_activity_id=None):
        return ExerciseBests()

    def get_session_bests(self, *, exclude_activity_id=None):
        return SessionBests()

    def get_most_recent_activity_id(self):
        return max(self.raw_by_id.keys()) if self.raw_by_id else None

    def get_activity_raw(self, activity_id: int):
        return self.raw_by_id.get(activity_id)

    def get_endurance_load_window(self, *, before, exclude_activity_id=None):
        return {"acute_7d_load": 0.0, "chronic_28d_load": 0.0, "median_28d_distance_m": None}

    def record_strength_session(self, *, activity_raw_json, context):
        self.strength.append(activity_raw_json)
        self.raw_by_id[context.strava_activity_id] = activity_raw_json

    def record_endurance_session(self, *, activity_raw_json, context):
        self.endurance.append(activity_raw_json)
        self.raw_by_id[context.strava_activity_id] = activity_raw_json

    def record_briefing(self, *, source_id, message_ids, analysis_text):
        pass


def test_strava_free_telegram_paste_quick_run_gpx_and_last():
    tg = _FakeTelegram()
    hist = _FakeHistory()
    deps = worker.WorkerDeps(
        owner_chat_id=42,
        training_goal_default="Hybrid",
        strava=None,  # 100% Strava-free!
        telegram=tg,
        orchestrator=SimpleNamespace(route=lambda **kw: None),
        strength_analyst=SimpleNamespace(analyze=lambda **kw: None),
        endurance_analyst=SimpleNamespace(analyze=lambda **kw: None),
        chart_agent=SimpleNamespace(select=lambda **kw: None),
        conversation=SimpleNamespace(reply=lambda **kw: None),
        session_manager=SessionManager(FakeRedis(), 1800),
        profile_repo=SimpleNamespace(get=lambda: AthleteProfile(max_hr=190, resting_hr=55)),
        exercise_history=hist,
        event_log=FakeEventLog(),
        llm_analysis_enabled=False,
    )

    # 1. Paste Hevy lifting workout
    worker.process_telegram_update(
        {
            "update_id": 10,
            "message": {
                "chat": {"id": 42},
                "text": "Logged with hevyapp.com\n\nBench Press (Barbell)\nSet 1: 80 kg x 8\n",
            },
        },
        deps,
    )
    assert len(hist.strength) == 1
    assert len(tg.photos) == 1

    # 2. Type 1-line run
    worker.process_telegram_update(
        {
            "update_id": 11,
            "message": {"chat": {"id": 42}, "text": "Run 5.2 km in 29 min avg hr 152"},
        },
        deps,
    )
    assert len(hist.endurance) == 1
    assert len(tg.photos) == 2

    # 3. Upload GPX file
    worker.process_telegram_update(
        {
            "update_id": 12,
            "message": {
                "chat": {"id": 42},
                "document": {"file_id": "f1", "file_name": "evening.gpx"},
            },
        },
        deps,
    )
    assert len(hist.endurance) == 2
    assert len(tg.photos) == 3

    # 4. /last works completely without Strava
    prev_msgs = len(tg.messages)
    worker.process_telegram_update({"update_id": 13, "message": {"chat": {"id": 42}, "text": "/last"}}, deps)
    assert len(tg.messages) > prev_msgs


def test_api_reports_strava_disabled_cleanly():
    settings = make_test_settings(strava_enabled=False)
    wsgi_app = create_app(
        settings=settings,
        db=object(),
        redis=FakeRedis(),
        event_log=FakeEventLog(),
        queue=object(),
        token_store=object(),
        telegram=object(),
        worker_deps=object(),
    )
    captured = {}

    def start_response(status, headers):
        captured["status"] = int(status.split()[0])

    body = b"".join(
        wsgi_app(
            {
                "REQUEST_METHOD": "GET",
                "PATH_INFO": "/api/webhook/strava",
                "QUERY_STRING": "",
                "CONTENT_LENGTH": "0",
                "wsgi.input": BytesIO(b""),
            },
            start_response,
        )
    )
    assert captured["status"] == 200
    assert json.loads(body)["status"] == "strava_disabled"
