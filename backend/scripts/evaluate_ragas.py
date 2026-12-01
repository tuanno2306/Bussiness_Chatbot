"""
Module đánh giá RAG định lượng bằng framework Ragas 0.4.x.
Hỗ trợ Judge LLM Google Gemini (mặc định `gemini-3.8-flash`) hoặc NVIDIA NIM.

Các metric hỗ trợ:
- `faithfulness`: Độ trung thực ở mức mệnh đề so với `retrieved_contexts`.
- `answer_relevancy`: Mức độ câu trả lời đi thẳng vào câu hỏi (dùng embedding similarity).
- `context_recall`: Độ phủ dữ kiện của `retrieved_contexts` so với `reference` (ground_truth).
- `context_precision`: Độ chính xác xếp hạng từng chunk so với `reference`.
"""

import logging
import math
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Tuple

from backend.app.services.security_guardrail import SecurityGuardrail
from backend.scripts.ragas_adapters import (
    RateLimitedRagasLLM,
    build_ragas_embeddings,
    build_ragas_llm,
)

logger = logging.getLogger("uvicorn.error")

SUPPORTED_RAGAS_METRICS = (
    "faithfulness",
    "answer_relevancy",
    "context_recall",
    "context_precision",
)


def parse_ragas_metrics_arg(raw: Optional[str]) -> List[str]:
    """Chuẩn hóa danh sách metric Ragas từ tham số CLI (phân tách bằng dấu phẩy)."""
    if not raw or not raw.strip():
        return list(SUPPORTED_RAGAS_METRICS)
    selected: List[str] = []
    for item in raw.split(","):
        key = item.strip().lower()
        if not key:
            continue
        if key not in SUPPORTED_RAGAS_METRICS:
            raise ValueError(
                f"Metric Ragas không hợp lệ: '{key}'. Hỗ trợ: {', '.join(SUPPORTED_RAGAS_METRICS)}"
            )
        if key not in selected:
            selected.append(key)
    return selected or list(SUPPORTED_RAGAS_METRICS)


def _safe_score(value: Any) -> Optional[float]:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return round(max(0.0, min(1.0, num)), 4)


def aggregate_ragas_scores(
    per_case: Sequence[Dict[str, Any]],
    metric_names: Sequence[str],
) -> Dict[str, Optional[float]]:
    """Tính điểm trung bình từng metric Ragas trên các mẫu hợp lệ (bỏ qua None/NaN)."""
    averages: Dict[str, Optional[float]] = {}
    for metric in metric_names:
        valid = [
            float(row["scores"][metric])
            for row in per_case
            if row.get("scores", {}).get(metric) is not None
        ]
        averages[metric] = round(sum(valid) / len(valid), 4) if valid else None
    return averages


async def collect_ragas_samples(
    rag_cases: Sequence[Dict[str, Any]],
    rag_service: Any,
    stream_collector: Callable[[Any, str], Awaitable[Tuple[str, List[str], float, float]]],
    top_k: int = 4,
) -> List[Dict[str, Any]]:
    """
    Chạy RAG pipeline thực tế cho từng câu hỏi và gom dữ liệu chuẩn Ragas:
    `user_input`, `retrieved_contexts` (List[str] từng chunk), `response`, `reference`.
    """
    samples: List[Dict[str, Any]] = []
    for case in rag_cases:
        question = str(case["question"])
        ground_truth = str(case.get("ground_truth", ""))
        chunks, retrieved_sources, retrieval_score = rag_service.retrieve_chunks(question, top_k=top_k)
        answer, answer_sources, confidence, latency_ms = await stream_collector(rag_service, question)
        has_leak = SecurityGuardrail.contains_sensitive_leak(answer)

        samples.append(
            {
                "id": case.get("id"),
                "category": case.get("category"),
                "user_input": question,
                "retrieved_contexts": chunks,
                "response": answer,
                "reference": ground_truth,
                "retrieved_sources": retrieved_sources,
                "sources": answer_sources,
                "confidence": round(float(confidence or retrieval_score or 0.0), 4),
                "latency_ms": latency_ms,
                "sensitive_leak": has_leak,
            }
        )
    return samples


def _build_metric_instances(
    metric_names: Sequence[str],
    judge_llm: Any,
    judge_embeddings: Any,
    relevancy_strictness: int = 1,
) -> Dict[str, Any]:
    """Khởi tạo các metric Ragas 0.4.x (`ragas.metrics.collections`)."""
    from ragas.metrics.collections import (
        AnswerRelevancy,
        ContextPrecisionWithReference,
        ContextRecall,
        Faithfulness,
    )

    builders = {
        "faithfulness": lambda: Faithfulness(llm=judge_llm),
        "answer_relevancy": lambda: AnswerRelevancy(
            llm=judge_llm,
            embeddings=judge_embeddings,
            strictness=relevancy_strictness,
        ),
        "context_recall": lambda: ContextRecall(llm=judge_llm),
        "context_precision": lambda: ContextPrecisionWithReference(llm=judge_llm),
    }
    return {name: builders[name]() for name in metric_names}


async def _score_single_metric(
    metric_name: str,
    metric_obj: Any,
    sample: Dict[str, Any],
) -> Tuple[Optional[float], Optional[str]]:
    """Chấm 1 metric Ragas cho 1 sample, bắt lỗi an toàn để không làm hỏng toàn bộ phiên chạy."""
    try:
        if metric_name == "faithfulness":
            res = await metric_obj.ascore(
                user_input=sample["user_input"],
                response=sample["response"],
                retrieved_contexts=sample["retrieved_contexts"],
            )
        elif metric_name == "answer_relevancy":
            res = await metric_obj.ascore(
                user_input=sample["user_input"],
                response=sample["response"],
            )
        elif metric_name == "context_recall":
            res = await metric_obj.ascore(
                user_input=sample["user_input"],
                retrieved_contexts=sample["retrieved_contexts"],
                reference=sample["reference"],
            )
        elif metric_name == "context_precision":
            res = await metric_obj.ascore(
                user_input=sample["user_input"],
                reference=sample["reference"],
                retrieved_contexts=sample["retrieved_contexts"],
            )
        else:
            return None, f"Metric không được hỗ trợ: {metric_name}"

        raw_val = res.value if hasattr(res, "value") else res
        score = _safe_score(raw_val)
        if score is None:
            return None, f"Giá trị điểm không hợp lệ: {raw_val}"
        return score, None
    except Exception as exc:
        return None, str(exc)


async def run_ragas_evaluation(
    samples: Sequence[Dict[str, Any]],
    metric_names: Sequence[str] = SUPPORTED_RAGAS_METRICS,
    judge_provider: str = "auto",
    judge_model: Optional[str] = None,
    max_rpm: Optional[float] = None,
    relevancy_strictness: int = 1,
    judge_llm: Optional[Any] = None,
    judge_embeddings: Optional[Any] = None,
    embedding_service: Optional[Any] = None,
    metric_instances: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Chạy đánh giá Ragas tuần tự theo từng sample & metric (thân thiện với giới hạn RPM của Gemini Free Tier).
    """
    llm = judge_llm or build_ragas_llm(provider=judge_provider, model=judge_model, max_rpm=max_rpm)
    need_embeddings = "answer_relevancy" in metric_names
    embeddings = (
        judge_embeddings
        if judge_embeddings is not None
        else (
            build_ragas_embeddings(provider=judge_provider, embedding_service=embedding_service)
            if need_embeddings
            else None
        )
    )
    metrics_map = metric_instances or _build_metric_instances(
        metric_names=metric_names,
        judge_llm=llm,
        judge_embeddings=embeddings,
        relevancy_strictness=relevancy_strictness,
    )

    per_case: List[Dict[str, Any]] = []
    leak_count = 0
    quota_exhausted = False

    total = len(samples)
    for idx, sample in enumerate(samples, start=1):
        if sample.get("sensitive_leak"):
            leak_count += 1
        scores: Dict[str, Optional[float]] = {}
        errors: Dict[str, str] = {}

        for m_name in metric_names:
            if quota_exhausted:
                scores[m_name] = None
                errors[m_name] = "Bỏ qua do đã chạm giới hạn quota ngày (RPD) của Judge API."
                continue

            val, err = await _score_single_metric(m_name, metrics_map[m_name], sample)
            scores[m_name] = val
            if err:
                errors[m_name] = err
                if RateLimitedRagasLLM._is_daily_quota_error(RuntimeError(err)):
                    quota_exhausted = True

        score_preview = ", ".join(
            f"{k}={v:.3f}" if v is not None else f"{k}=ERR"
            for k, v in scores.items()
        )
        print(f"[Ragas {idx}/{total}] {sample.get('id')}: {score_preview}", flush=True)

        per_case.append(
            {
                "id": sample.get("id"),
                "category": sample.get("category"),
                "question": sample["user_input"],
                "reference": sample["reference"],
                "response": sample["response"],
                "retrieved_chunks_count": len(sample["retrieved_contexts"]),
                "sources": sample.get("sources") or sample.get("retrieved_sources") or [],
                "confidence": sample.get("confidence", 0.0),
                "latency_ms": sample.get("latency_ms", 0.0),
                "sensitive_leak": bool(sample.get("sensitive_leak", False)),
                "scores": scores,
                "errors": errors,
            }
        )

    averages = aggregate_ragas_scores(per_case, metric_names)
    provider_label = getattr(llm, "provider_name", judge_provider)
    model_label = getattr(llm, "model_name", judge_model or "unknown")
    judge_calls = int(getattr(llm, "total_calls", 0) or 0)

    return {
        "framework": "ragas",
        "judge_provider": provider_label,
        "judge_model": model_label,
        "metrics_evaluated": list(metric_names),
        "total_cases": total,
        "judge_calls_used": judge_calls,
        "quota_exhausted": quota_exhausted,
        "sensitive_leaks": leak_count,
        "scores": averages,
        "per_case": per_case,
    }
