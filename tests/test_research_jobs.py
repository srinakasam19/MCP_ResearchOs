import asyncio

import pytest

import backend.main as main


@pytest.mark.asyncio
async def test_job_creation_status_completion_and_duplicate_prevention(monkeypatch):
    main.jobs.clear()
    main.reports.clear()
    main.active_topics.clear()
    release = asyncio.Event()

    async def fake_run(job_id, topic):
        job = main.jobs[job_id]
        job["status"] = "running"
        job["progress"]["status"] = "running"
        job["progress"]["current_agent"] = "planner"
        job["progress"]["agents"]["planner"] = {"status": "running"}
        await release.wait()
        job["status"] = "completed"
        job["progress"]["status"] = "completed"
        job["state"].update({"execution_status": "completed", "report": "done"})
        main.reports[job_id] = job
        main.active_topics.pop(topic, None)

    monkeypatch.setattr(main, "_run_job", fake_run)
    first = await main.create_research_job(main.ResearchRequest(topic="A sufficiently specific topic"))
    await asyncio.sleep(0)
    second = await main.create_research_job(main.ResearchRequest(topic="A sufficiently specific topic"))

    assert first["id"] == second["id"]
    assert second["status"] in {"pending", "running"}
    assert second["progress"]["agents"]["planner"]["status"] == "running"

    release.set()
    await asyncio.sleep(0)
    status = await main.research_job_status(first["id"])
    assert status["status"] == "completed"
    assert status["state"]["report"] == "done"


@pytest.mark.asyncio
async def test_job_failure_is_reported(monkeypatch):
    main.jobs.clear()
    main.reports.clear()
    main.active_topics.clear()

    async def fake_run(job_id, topic):
        job = main.jobs[job_id]
        job["status"] = "failed"
        job["progress"]["status"] = "failed"
        job["error"] = "synthetic workflow failure"
        job["state"]["execution_status"] = "failed"

    monkeypatch.setattr(main, "_run_job", fake_run)
    created = await main.create_research_job(main.ResearchRequest(topic="Another specific topic"))
    await asyncio.sleep(0)
    status = await main.research_job_status(created["id"])

    assert status["status"] == "failed"
    assert status["error"] == "synthetic workflow failure"
    assert status["state"]["execution_status"] == "failed"
