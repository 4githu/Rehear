"""Check the Unity PlayMode result against the local server's recorded responses."""
import argparse
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET


def verify(output):
    xml = ET.parse(output / "playmode.xml").getroot()
    assert xml.attrib["result"] == "Passed", xml.attrib
    assert any(case.get("name") == "PresentationToFeedback" and case.get("result") == "Passed"
               for case in xml.iter("test-case"))
    events = [json.loads(line) for line in (output / "server.log").read_text().splitlines() if line.startswith("{")]
    response = lambda suffix: [e for e in events if e.get("path", "").endswith(suffix) and e["status"] == 200]
    updates = response("/update")
    assert [u["step"] for u in updates] == [1, 2] and all(u["latest_speech"] for u in updates)
    questions = response("/generate")
    assert len(questions) == 1 and len(questions[0]["questions"]) == 2
    assert 2 in {step for q in questions[0]["questions"] for step in q["source_steps"]}, "Last chunk did not ground questions"
    assert len(response("/speech")) == 2
    answers = response("/answer")
    assert len(answers) == 2 and all(a["transcript"] for a in answers)
    adaptive = answers[0]["next_question"]["question"]
    assert adaptive and adaptive != questions[0]["questions"][0]["question"]
    assert answers[1]["next_question"] is None
    reports = response("/finish")
    assert len(reports) == 1 and reports[0]["generation"]["source_segment_count"] == 2
    assert reports[0]["qa_questions"] == [questions[0]["questions"][0]["question"], adaptive]
    assert any(e.get("stage") == "cleanup" and e["sessions"] == 1 for e in events)
    log = (output / "editor.log").read_text()
    timeline = [line for line in log.splitlines() if line.startswith(("[P1 flow]", "[P1 capture]", "[P1 reaction]"))]
    packet = re.search(r"^\[P1 reaction\] request_id=([\w-]+) sync_group=([\w-]+) actor=(\w+) layer=Body", log, re.M)
    assert packet, "Unity did not execute a Body command"
    request_id, sync_group, actor = packet.groups()
    reactions = [item for item in response("/reactions") if item["request_id"] == request_id]
    assert len(reactions) == 1
    assert any(c["sync_group"] == sync_group and c["agent_id"] == actor and c["layer"] == "Body"
               for c in reactions[0]["commands"])
    started = re.search(r"^\[P1 flow\] running clock=([\d.]+)", log, re.M)
    sent = re.search(r"^\[P1 capture\] index=1 clock=([\d.]+)", log, re.M)
    weighted = re.search(r"^\[P1 flow\] weighted clip clock=([\d.]+) play_call_clock=([\d.]+)", log, re.M)
    scene_score = re.search(r"^\[P1 flow\] feedback clock=[\d.]+ score=(\d+)", log, re.M)
    assert int(scene_score[1]) == reports[0]["score"]
    start_time, sent_time, mixer_time, play_time = map(float, [started[1], sent[1], *weighted.groups()])
    return {
        "unity": "6000.3.9f1", "playmode": "Passed", "fixture_capture": True,
        "reaction": {"request_id": request_id, "sync_group": sync_group, "actor": actor},
        "seconds": {"start_to_first_upload": round(sent_time - start_time, 3),
                    "first_upload_to_play_call": round(play_time - sent_time, 3),
                    "play_call_to_weighted_frame": round(mixer_time - play_time, 3),
                    "start_to_weighted_frame": round(mixer_time - start_time, 3)},
        "unity_events": timeline, "server_events": events,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.output), indent=2, ensure_ascii=False))
