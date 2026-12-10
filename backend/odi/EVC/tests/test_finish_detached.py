import asyncio
from uuid import uuid4

from odi.EVC import router
from odi.EVC.report_schema import ReportFinishRequest


def test_finish_continues_when_request_is_cancelled(monkeypatch):
    async def scenario():
        started = asyncio.Event()
        release = asyncio.Event()
        completed = asyncio.Event()

        async def generate(**kwargs):
            started.set()
            await release.wait()
            completed.set()
            return object()

        monkeypatch.setattr(router, 'finish_session_with_report', generate)
        request = asyncio.create_task(router.finish_presentation_session(
            uuid4(), ReportFinishRequest(request_id=uuid4()), 'token'))
        await started.wait()
        request.cancel()
        try:
            await request
        except asyncio.CancelledError:
            pass
        assert not completed.is_set()
        release.set()
        await asyncio.wait_for(completed.wait(), timeout=1)
        await asyncio.sleep(0)
        assert not router._report_tasks

    asyncio.run(scenario())
