import json
import logging
import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger("uvicorn.error")

_TOKEN_PATTERN = re.compile(
    r"[0-9a-zàáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩ"
    r"òóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]+"
    r"(?:[-_][0-9a-zàáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩ"
    r"òóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]+)*"
)


class SparseService:
    """
    Dịch vụ tạo Sparse Vector theo thuật toán Okapi BM25 cho tiếng Việt và mã định danh (SKU, FAQ, SĐT).
    Xuất ra định dạng Dict[int, float] tương thích trực tiếp với SPARSE_FLOAT_VECTOR của Milvus.
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.vocab: Dict[str, int] = {}
        self.idf: Dict[str, float] = {}
        self.avgdl: float = 0.0

    @property
    def is_ready(self) -> bool:
        return bool(self.vocab and self.idf and self.avgdl > 0)

    @staticmethod
    def tokenize(text: str) -> List[str]:
        """Tách từ giữ nguyên dấu tiếng Việt, số và các mã có dấu gạch nối/gạch dưới."""
        if not text:
            return []
        lowered = text.lower()
        raw_tokens = _TOKEN_PATTERN.findall(lowered)
        tokens: List[str] = []
        for tok in raw_tokens:
            tokens.append(tok)
            if "-" in tok or "_" in tok:
                parts = [p for p in re.split(r"[-_]", tok) if p]
                if len(parts) > 1:
                    tokens.extend(parts)
        return tokens

    def fit(self, documents: List[str]) -> "SparseService":
        """Huấn luyện từ điển BM25 và IDF trên toàn bộ tập tài liệu."""
        n_docs = len(documents)
        if n_docs == 0:
            raise ValueError("Không thể fit BM25 trên danh sách tài liệu rỗng.")

        tokenized_docs = [self.tokenize(doc) for doc in documents]
        total_len = sum(len(doc) for doc in tokenized_docs)
        self.avgdl = total_len / n_docs if total_len > 0 else 1.0

        df: Counter = Counter()
        for tokens in tokenized_docs:
            df.update(set(tokens))

        self.vocab = {token: idx for idx, token in enumerate(sorted(df.keys()))}
        self.idf = {
            token: math.log((n_docs - freq + 0.5) / (freq + 0.5) + 1.0)
            for token, freq in df.items()
        }
        return self

    def encode_document(self, text: str) -> Dict[int, float]:
        """Mã hóa một đoạn văn bản thành BM25 sparse vector."""
        if not self.is_ready:
            raise RuntimeError("SparseService chưa được fit hoặc load vocab.")

        tokens = self.tokenize(text)
        dl = len(tokens)
        if dl == 0:
            return {}

        tf = Counter(tokens)
        sparse_vec: Dict[int, float] = {}
        for token, freq in tf.items():
            if token not in self.vocab:
                continue
            idf_val = self.idf[token]
            tf_norm = (freq * (self.k1 + 1.0)) / (
                freq + self.k1 * (1.0 - self.b + self.b * (dl / self.avgdl))
            )
            weight = idf_val * tf_norm
            if weight > 0:
                sparse_vec[self.vocab[token]] = round(float(weight), 6)
        return sparse_vec

    def encode_documents(self, documents: List[str]) -> List[Dict[int, float]]:
        """Mã hóa hàng loạt tài liệu thành danh sách BM25 sparse vectors."""
        return [self.encode_document(doc) for doc in documents]

    def encode_query(self, query: str) -> Dict[int, float]:
        """Mã hóa câu truy vấn người dùng thành sparse vector."""
        if not self.is_ready:
            return {}

        tokens = self.tokenize(query)
        if not tokens:
            return {}

        tf = Counter(tokens)
        sparse_vec: Dict[int, float] = {}
        for token, freq in tf.items():
            idx = self.vocab.get(token)
            if idx is not None:
                sparse_vec[idx] = float(freq)
        return sparse_vec

    def save(self, path: str) -> None:
        """Lưu trạng thái BM25 (vocab, idf, avgdl) ra file JSON."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "k1": self.k1,
            "b": self.b,
            "avgdl": self.avgdl,
            "vocab": self.vocab,
            "idf": self.idf,
        }
        target.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        logger.info(f"Đã lưu BM25 vocab ({len(self.vocab)} tokens) tại '{target}'.")

    def load(self, path: str) -> bool:
        """Nạp trạng thái BM25 từ file JSON. Trả về False nếu file chưa tồn tại."""
        target = Path(path)
        if not target.exists():
            logger.warning(f"Không tìm thấy BM25 vocab tại '{target}', sẽ fallback về Dense Search.")
            return False

        payload = json.loads(target.read_text(encoding="utf-8"))
        self.k1 = float(payload.get("k1", 1.5))
        self.b = float(payload.get("b", 0.75))
        self.avgdl = float(payload.get("avgdl", 0.0))
        self.vocab = {str(k): int(v) for k, v in payload.get("vocab", {}).items()}
        self.idf = {str(k): float(v) for k, v in payload.get("idf", {}).items()}
        logger.info(f"Đã nạp BM25 vocab ({len(self.vocab)} tokens) từ '{target}'.")
        return self.is_ready
