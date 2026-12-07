import asyncio
import json

from odi.EVC.audio_stream import transcribe_stream


def test_deepgram_wire_closes_window_and_uses_only_final_transcripts(monkeypatch):
    from websockets.asyncio import client

    monkeypatch.setenv("DEEPGRAM_API_KEY", "test")
    sent = []

    def result(start, text, *, final=True):
        return json.dumps({"type": "Results", "start": start, "is_final": final,
                           "channel": {"alternatives": [{"transcript": text, "words": []}]}})

    async def run():
        class FakeConnection:
            def __init__(self):
                self.finished = asyncio.Event()

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def send(self, message):
                sent.append(message)
                if message == '{"type":"CloseStream"}':
                    self.finished.set()

            async def __aiter__(self):
                await self.finished.wait()
                yield result(0, "삭제해야 하는 초벌 전사", final=False)
                yield result(1, "둘째 문장입니다.")
                yield result(0, "첫째 문장입니다.")
                yield '{"type":"Metadata"}'

        def connect(uri, **kwargs):
            assert uri.startswith("wss://api.deepgram.com/v1/listen?")
            assert "language=ko" in uri and "sample_rate=16000" in uri
            assert kwargs["additional_headers"]["Authorization"].startswith("Token ")
            return FakeConnection()

        monkeypatch.setattr(client, "connect", connect)
        first, second = b"\x01\x00" * 800, b"\x02\x00" * 800
        text = await transcribe_stream([first, second])
        assert text.transcript == "첫째 문장입니다. 둘째 문장입니다."
        assert sent == [first, second, '{"type":"CloseStream"}']

    asyncio.run(run())
