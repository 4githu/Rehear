"""Serve the playback routes on loopback with synthetic provider responses."""

import argparse
import logging
import os
import sys
import time
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import uvicorn
from fastapi import APIRouter, FastAPI

from odi.EVC import observability, pipeline
from odi.EVC.evaluation import EvaluationProviderConfigurationError, EvaluationProviderError
from odi.EVC.speech2text import STTProviderError
from odi.EVC.tests.replay_playback_baseline import fixed_wav
from odi.EVC.tests.test_command_pipeline_api import EvaluationProvider, STTProvider


@dataclass(frozen=True)
class Scenario:
    stt_delay_s: float = 0
    evaluation_delay_s: float = 0
    stt_error: type[STTProviderError] | None = None
    evaluation_error: type[EvaluationProviderError] | None = None


SCENARIOS = {
    "normal": Scenario(),
    "delayed": Scenario(stt_delay_s=2, evaluation_delay_s=3),
    "stt-error": Scenario(stt_error=STTProviderError),
    "evaluation-error": Scenario(evaluation_error=EvaluationProviderError),
    "evaluation-unavailable": Scenario(evaluation_error=EvaluationProviderConfigurationError),
}

PLAYBACK_ROUTE_NAMES = {"smart_start", "update_evc", "read_session", "delete_session", "poll_reactions"}


class ReplayProviders(STTProvider, EvaluationProvider):
    def __init__(self, scenario: Scenario):
        self.scenario = scenario

    def transcribe(self, file_path, language):
        if self.scenario.stt_delay_s:
            time.sleep(self.scenario.stt_delay_s)
        if self.scenario.stt_error is not None:
            raise self.scenario.stt_error("Synthetic transcription failure")
        return super().transcribe(file_path, language)

    def evaluate(self, payload):
        if self.scenario.evaluation_delay_s:
            time.sleep(self.scenario.evaluation_delay_s)
        if self.scenario.evaluation_error is not None:
            raise self.scenario.evaluation_error("Synthetic evaluation failure")
        return super().evaluate(payload)


def serve(port: int, scenario: Scenario) -> None:
    routes = import_module("odi.EVC.router")
    playback_router = APIRouter()
    playback_router.routes.extend(route for route in routes.router.routes if route.name in PLAYBACK_ROUTE_NAMES)
    app = FastAPI(title="Re:hear P1 playback")
    app.include_router(playback_router, prefix="/odi")

    providers = ReplayProviders(scenario)
    logger = logging.Logger("evc.playback_repro", level=logging.INFO)
    logger.addHandler(logging.StreamHandler(sys.stdout))
    with (
        TemporaryDirectory(prefix="rehear-p1-slides-") as slide_area,
        patch.dict(os.environ, {"EVC_STT_PROVIDER": "deepgram"}),
        patch.object(routes, "EVC_UPLOAD_DIR", Path(slide_area)),
        patch.object(routes.odidb, "get_pre_session_by_pin", lambda _pin: None),
        patch.object(routes, "validate_provider_configuration", lambda _provider: None),
        patch.object(pipeline, "provider_for_name", lambda _provider: providers),
        patch.object(pipeline, "default_segment_provider", lambda: providers),
        patch.object(observability, "EVC_DEBUG_LOG", False),
        patch.object(observability, "logger", logger),
    ):
        uvicorn.run(app, host="127.0.0.1", port=port, workers=1, lifespan="off", access_log=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--scenario", choices=SCENARIOS, default="normal")
    parser.add_argument("--write-wav", type=Path, metavar="PATH", help="write the fixed input WAV and exit")
    args = parser.parse_args()
    if args.write_wav is not None:
        args.write_wav.write_bytes(fixed_wav())
        return
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    serve(args.port, SCENARIOS[args.scenario])


if __name__ == "__main__":
    main()
