from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent.ollama import GroqClient
from agent.synthesizer import synthesize
from mcp_servers.common import DATA_DIR
from mcp_servers.knowledge.rag import LocalRAGStore

from .dataset import DEFAULT_EVAL_DATASET, EvalSample


def _run_ragas_metrics(samples_data: list[dict[str, Any]], store: LocalRAGStore) -> dict[str, Any]:
    """Run RAGAS metrics using Groq LLM and local SentenceTransformer embeddings."""
    try:
        from datasets import Dataset  # type: ignore
        from langchain_core.outputs import Generation, LLMResult  # type: ignore
        from ragas import RunConfig, evaluate  # type: ignore
        from ragas.embeddings import BaseRagasEmbeddings  # type: ignore
        from ragas.llms import BaseRagasLLM  # type: ignore
        from ragas.metrics import (  # type: ignore
            answer_relevancy,
            context_precision,
            context_recall,
            faithfulness,
        )
    except ImportError:
        return {
            "faithfulness": "unavailable (ragas not installed)",
            "answer_relevancy": "unavailable (ragas not installed)",
            "context_precision": "unavailable (ragas not installed)",
            "context_recall": "unavailable (ragas not installed)",
        }

    if not os.getenv("GROQ_API_KEY", "").strip():
        return {
            "faithfulness": "unavailable (GROQ_API_KEY missing)",
            "answer_relevancy": "unavailable (GROQ_API_KEY missing)",
            "context_precision": "unavailable (GROQ_API_KEY missing)",
            "context_recall": "unavailable (GROQ_API_KEY missing)",
        }

    class GroqRagasLLM(BaseRagasLLM):
        def __init__(self, client: GroqClient):
            super().__init__()
            self.client = client

        def generate_text(self, prompt, n=1, temperature=0.0, stop=None, callbacks=None):
            text = self.client.text_sync("You are an evaluation judge.", prompt.to_string())
            return LLMResult(generations=[[Generation(text=text or "")]])

        async def agenerate_text(self, prompt, n=1, temperature=0.0, stop=None, callbacks=None):
            text = await self.client.text("You are an evaluation judge.", prompt.to_string())
            return LLMResult(generations=[[Generation(text=text or "")]])

        def is_finished(self, response: LLMResult) -> bool:
            return True

    class LocalRagasEmbeddings(BaseRagasEmbeddings):
        def __init__(self, rag_store: LocalRAGStore):
            super().__init__()
            self.embed_fn = rag_store._get_embedder()

        def embed_query(self, text: str) -> list[float]:
            return self.embed_fn([text])[0].tolist()

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return self.embed_fn(texts).tolist()

        async def aembed_query(self, text: str) -> list[float]:
            return self.embed_query(text)

        async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
            return self.embed_documents(texts)

    try:
        ds = Dataset.from_list(
            [
                {
                    "user_input": s["question"],
                    "response": s["answer"],
                    "retrieved_contexts": s["contexts"],
                    "reference": s["reference_answer"],
                }
                for s in samples_data
            ]
        )
        res = evaluate(
            ds,
            metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
            llm=GroqRagasLLM(GroqClient()),
            embeddings=LocalRagasEmbeddings(store),
            run_config=RunConfig(max_workers=1, max_retries=2),
        )
        scores_dict = res.to_pandas().mean(numeric_only=True).to_dict() if hasattr(res, "to_pandas") else dict(res)
        return {
            k: (round(float(scores_dict[k]), 4) if k in scores_dict and scores_dict[k] == scores_dict[k] else "unavailable (no score)")
            for k in ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
        }
    except Exception as exc:
        msg = f"unavailable ({exc})"
        return {
            "faithfulness": msg,
            "answer_relevancy": msg,
            "context_precision": msg,
            "context_recall": msg,
        }


def _run_deepeval_metrics(samples_data: list[dict[str, Any]]) -> dict[str, Any]:
    """Run DeepEval checks using a custom Groq DeepEvalBaseLLM adapter."""
    try:
        from deepeval import evaluate as deepeval_evaluate  # type: ignore
        from deepeval.evaluate import AsyncConfig  # type: ignore
        from deepeval.metrics import GEval, HallucinationMetric  # type: ignore
        from deepeval.models.base_model import DeepEvalBaseLLM  # type: ignore
        from deepeval.test_case import LLMTestCase, LLMTestCaseParams  # type: ignore
    except ImportError:
        return {
            "hallucination": "unavailable (deepeval not installed)",
            "answer_correctness": "unavailable (deepeval not installed)",
            "task_completion": "unavailable (deepeval not installed)",
        }

    groq_key = os.getenv("GROQ_API_KEY", "").split("=")[-1].strip(" '\"")
    if not groq_key:
        return {
            "hallucination": "unavailable (GROQ_API_KEY missing)",
            "answer_correctness": "unavailable (GROQ_API_KEY missing)",
            "task_completion": "unavailable (GROQ_API_KEY missing)",
        }

    class GroqDeepEvalLLM(DeepEvalBaseLLM):
        def __init__(self, client: GroqClient):
            self.client = client

        def load_model(self):
            return self.client

        def generate(self, prompt: str) -> str:
            return self.client.text_sync(
                "You are an evaluation judge. Follow instructions strictly.", prompt
            ) or ""

        async def a_generate(self, prompt: str) -> str:
            return (await self.client.text("You are an evaluation judge. Follow instructions strictly.", prompt)) or ""

        def get_model_name(self) -> str:
            return self.client.model

    try:
        judge = GroqDeepEvalLLM(GroqClient())
        # DeepEval emits Unicode progress/status characters. On Windows the
        # default console can be cp1252/charmap, so keep its diagnostics from
        # turning an otherwise valid metric run into an encoding failure.
        import sys
        for stream in (sys.stdout, sys.stderr):
            reconfigure = getattr(stream, "reconfigure", None)
            if reconfigure is not None:
                reconfigure(encoding="utf-8", errors="replace")
        test_cases = [
            LLMTestCase(
                input=s["question"],
                actual_output=s["answer"],
                expected_output=s["reference_answer"],
                context=s["contexts"] or ["No context retrieved."],
                retrieval_context=s["contexts"] or ["No context retrieved."],
            )
            for s in samples_data
        ]
        # Synchronous mode avoids DeepEval trying to drive a second event loop
        # while evaluate_rag is already running asynchronously.
        hallucination = HallucinationMetric(threshold=0.5, model=judge, async_mode=False)
        correctness = GEval(
            name="Answer Correctness",
            criteria="Determine whether the actual output is factually correct compared to the expected output.",
            evaluation_params=[LLMTestCaseParams.INPUT, LLMTestCaseParams.ACTUAL_OUTPUT, LLMTestCaseParams.EXPECTED_OUTPUT],
            model=judge,
            async_mode=False,
        )
        task_completion = GEval(
            name="Task Completion",
            criteria="Determine whether the actual output completely and accurately fulfills the user's question using the retrieved context.",
            evaluation_params=[LLMTestCaseParams.INPUT, LLMTestCaseParams.ACTUAL_OUTPUT, LLMTestCaseParams.RETRIEVAL_CONTEXT],
            model=judge,
            async_mode=False,
        )
        res = deepeval_evaluate(
            test_cases=test_cases,
            metrics=[hallucination, correctness, task_completion],
            async_config=AsyncConfig(run_async=False, max_concurrent=1),
        )
        scores: dict[str, list[float]] = {"hallucination": [], "answer_correctness": [], "task_completion": []}
        for tr in getattr(res, "test_results", []):
            for md in getattr(tr, "metrics_data", []):
                name = getattr(md, "name", "").lower()
                val = getattr(md, "score", None)
                if val is None:
                    continue
                if "hallucination" in name:
                    scores["hallucination"].append(float(val))
                elif "correctness" in name:
                    scores["answer_correctness"].append(float(val))
                elif "task completion" in name:
                    scores["task_completion"].append(float(val))
        return {
            k: (round(sum(v) / len(v), 4) if v else "unavailable (no score returned)")
            for k, v in scores.items()
        }
    except Exception as exc:
        msg = f"unavailable ({exc})"
        return {
            "hallucination": msg,
            "answer_correctness": msg,
            "task_completion": msg,
        }


async def evaluate_rag(
    dataset: list[EvalSample] | None = None,
    store: LocalRAGStore | None = None,
    top_k: int = 3,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Evaluate actual RAG retrieval and synthesis on a dataset and persist JSON/CSV."""
    samples = dataset if dataset is not None else DEFAULT_EVAL_DATASET
    rag_store = store if store is not None else LocalRAGStore()
    llm_model = GroqClient().model

    samples_data: list[dict[str, Any]] = []
    source_hits = 0
    total_scores: list[float] = []

    for sample in samples:
        hits = rag_store.search(sample.question, top_k=top_k)
        contexts = [h["text"] for h in hits]
        retrieved_sources = [h["filename"] for h in hits]
        if any(exp in retrieved_sources for exp in sample.expected_sources):
            source_hits += 1
        total_scores.extend(float(h["score"]) for h in hits)

        evidence = [
            {
                "server": "knowledge",
                "tool": "semantic_search",
                "arguments": {"query": sample.question},
                "output_summary": f"[{h['filename']} | {h['chunk_id']}] {h['text']}",
            }
            for h in hits
        ]
        answer = await synthesize({"objective": sample.question, "entities": []}, evidence, [])
        samples_data.append(
            {
                "question": sample.question,
                "reference_answer": sample.reference_answer,
                "expected_sources": sample.expected_sources,
                "retrieved_sources": retrieved_sources,
                "contexts": contexts,
                "answer": answer,
            }
        )

    ragas_scores = _run_ragas_metrics(samples_data, rag_store)
    deepeval_scores = _run_deepeval_metrics(samples_data)

    metrics = {
        "source_hit_rate": round(source_hits / len(samples), 4) if samples else 0.0,
        "avg_retrieval_score": round(sum(total_scores) / len(total_scores), 4) if total_scores else 0.0,
        "samples_evaluated": len(samples),
        "ragas": ragas_scores,
        "deepeval": deepeval_scores,
    }

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model": llm_model,
        "embedding_model": rag_store.embedding_model_name,
        "dataset_size": len(samples),
        "metrics": metrics,
        "samples": samples_data,
    }

    if output_dir is not None:
        save_evaluation_results(report, output_dir)

    return report


def save_evaluation_results(report: dict[str, Any], output_dir: Path | None = None) -> tuple[Path, Path]:
    """Persist evaluation report as timestamped JSON and CSV."""
    target_dir = Path(output_dir) if output_dir else (DATA_DIR / "evaluations")
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    json_path = target_dir / f"eval_{ts}.json"
    csv_path = target_dir / f"eval_{ts}.csv"

    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    metrics = report.get("metrics", {})
    flat_rows = [
        ("timestamp", report.get("timestamp", "")),
        ("model", report.get("model", "")),
        ("embedding_model", report.get("embedding_model", "")),
        ("dataset_size", report.get("dataset_size", 0)),
        ("source_hit_rate", metrics.get("source_hit_rate", "")),
        ("avg_retrieval_score", metrics.get("avg_retrieval_score", "")),
    ]
    for k, v in metrics.get("ragas", {}).items():
        flat_rows.append((f"ragas.{k}", v))
    for k, v in metrics.get("deepeval", {}).items():
        flat_rows.append((f"deepeval.{k}", v))

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "value"])
        writer.writerows(flat_rows)

    return json_path, csv_path
