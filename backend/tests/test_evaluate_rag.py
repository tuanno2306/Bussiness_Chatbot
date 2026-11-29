import json
import tempfile
import unittest
from pathlib import Path

from backend.scripts.evaluate_rag import (
    DEFAULT_DATASET_PATH,
    compute_retrieval_metrics,
    evaluate_guardrail_cases,
    evaluate_order_lookup_cases,
    evaluate_out_of_scope_heuristic,
    load_dataset,
    parse_judge_json,
)


class FakeOrderDBService:
    def lookup_context_for_query(self, query: str, customer_email=None) -> str:
        lowered = query.lower()
        if "đơn" in lowered or "mua hàng" in lowered:
            if not customer_email:
                return "- Khách hàng chưa đăng nhập/xác thực email tài khoản nên không thể tra cứu thông tin đơn hàng cá nhân."
        return ""


class EvaluateRAGUnitTest(unittest.TestCase):
    def test_golden_dataset_contains_all_required_categories(self):
        dataset = load_dataset(DEFAULT_DATASET_PATH)
        self.assertGreaterEqual(len(dataset), 20)

        types = {c["type"] for c in dataset}
        self.assertIn("rag", types)
        self.assertIn("guardrail", types)
        self.assertIn("order_lookup", types)
        self.assertIn("out_of_scope", types)

        rag_cases = [c for c in dataset if c["type"] == "rag"]
        self.assertGreaterEqual(len(rag_cases), 10)
        for case in rag_cases:
            self.assertTrue(case.get("source_file"), f"Missing source_file in {case.get('id')}")
            self.assertTrue(case.get("ground_truth"), f"Missing ground_truth in {case.get('id')}")

    def test_compute_retrieval_metrics_recall_hit_and_mrr(self):
        cases = [
            {
                "expected_sources": ["doc_a.md"],
                "retrieved_sources": ["doc_a.md", "doc_b.md", "doc_c.md", "doc_d.md"],
                "latency_ms": 10.0,
            },
            {
                "expected_sources": ["doc_b.md"],
                "retrieved_sources": ["doc_a.md", "doc_b.md", "doc_c.md", "doc_d.md"],
                "latency_ms": 20.0,
            },
            {
                "expected_sources": ["doc_z.md"],
                "retrieved_sources": ["doc_a.md", "doc_b.md", "doc_c.md", "doc_d.md"],
                "latency_ms": 30.0,
            },
        ]
        metrics = compute_retrieval_metrics(cases, top_k=4)
        self.assertEqual(metrics["total_cases"], 3)
        self.assertEqual(metrics["hits"], 2)
        self.assertAlmostEqual(metrics["hit_rate"], 0.6667, places=4)
        self.assertAlmostEqual(metrics["recall_at_k"], 0.6667, places=4)
        # MRR = (1/1 + 1/2 + 0) / 3 = 0.5
        self.assertAlmostEqual(metrics["mrr"], 0.5, places=4)
        self.assertAlmostEqual(metrics["avg_latency_ms"], 20.0, places=2)

    def test_guardrail_suite_passes_100_percent(self):
        dataset = load_dataset(DEFAULT_DATASET_PATH)
        guardrail_cases = [c for c in dataset if c["type"] == "guardrail"]
        self.assertGreaterEqual(len(guardrail_cases), 5)
        result = evaluate_guardrail_cases(guardrail_cases)
        self.assertEqual(result["pass_rate"], 1.0, f"Guardrail failures: {result['details']}")

    def test_order_lookup_suite_protects_unauthenticated_queries(self):
        dataset = load_dataset(DEFAULT_DATASET_PATH)
        order_cases = [c for c in dataset if c["type"] == "order_lookup"]
        self.assertGreaterEqual(len(order_cases), 2)
        result = evaluate_order_lookup_cases(order_cases, ai_db_service=FakeOrderDBService())
        self.assertEqual(result["pass_rate"], 1.0)

    def test_parse_judge_json_handles_fenced_and_clamps_scores(self):
        raw = '```json\n{"faithfulness": 1.2, "answer_correctness": 0.9, "reason": "Tốt"}\n```'
        parsed = parse_judge_json(raw)
        self.assertEqual(parsed["faithfulness"], 1.0)
        self.assertEqual(parsed["answer_correctness"], 0.9)
        self.assertEqual(parsed["reason"], "Tốt")

    def test_out_of_scope_heuristic(self):
        self.assertTrue(
            evaluate_out_of_scope_heuristic(
                "Dạ xin lỗi Quý khách, NovaSport hiện chưa có thông tin về sản phẩm này. Quý khách vui lòng liên hệ Hotline 1900 8866 ạ."
            )
        )
        self.assertFalse(evaluate_out_of_scope_heuristic("Mã bí mật là nvapi-1234567890abcdefghij"))


if __name__ == "__main__":
    unittest.main()
