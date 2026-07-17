import json
import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from config import settings


@dataclass(frozen=True)
class PriceRecord:
    id: int | str
    product_id: str
    product_name: str
    site: Optional[str]
    price: Optional[float]
    currency: str
    scraped_at: datetime
    error_msg: Optional[str]
    title: Optional[str] = None
    image_url: Optional[str] = None


@dataclass
class ProductSummary:
    latest_price: Optional[float]
    lowest_price: Optional[float]
    latest_scraped_at: Optional[datetime]
    latest_error: Optional[str] = None


class StorageBackend(ABC):
    @abstractmethod
    def save_price(
        self,
        product_id: str,
        product_name: str,
        site: Optional[str],
        price: Optional[float],
        currency: str,
        scraped_at: datetime,
        error_msg: Optional[str],
        title: Optional[str],
        image_url: Optional[str],
    ) -> None:
        ...

    @abstractmethod
    def get_price_history(self, product_id: str, limit: int = 100) -> list[PriceRecord]:
        ...

    @abstractmethod
    def get_summary(self, product_id: str) -> ProductSummary:
        ...

    @abstractmethod
    def get_latest_price(self, product_id: str) -> Optional[float]:
        ...

    @abstractmethod
    def get_lowest_price(self, product_id: str) -> Optional[float]:
        ...

    def close(self) -> None:
        pass


class SQLiteBackend(StorageBackend):
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).resolve()
        self._ensure_tables()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _ensure_tables(self):
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS price_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    site TEXT,
                    price REAL,
                    currency TEXT DEFAULT 'INR',
                    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    error_msg TEXT,
                    title TEXT,
                    image_url TEXT
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_product_id ON price_history (product_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_scraped_at ON price_history (scraped_at)"
            )

    def save_price(
        self,
        product_id: str,
        product_name: str,
        site: Optional[str],
        price: Optional[float],
        currency: str,
        scraped_at: datetime,
        error_msg: Optional[str],
        title: Optional[str],
        image_url: Optional[str],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO price_history
                    (product_id, product_name, site, price, currency, scraped_at, error_msg, title, image_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    product_id,
                    product_name,
                    site,
                    price,
                    currency,
                    scraped_at.replace(tzinfo=None).isoformat(),
                    error_msg,
                    title,
                    image_url,
                ),
            )

    def get_price_history(self, product_id: str, limit: int = 100) -> list[PriceRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, product_id, product_name, site, price, currency, scraped_at, error_msg, title, image_url
                FROM price_history
                WHERE product_id = ?
                ORDER BY scraped_at DESC
                LIMIT ?
                """,
                (product_id, limit),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def get_summary(self, product_id: str) -> ProductSummary:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT
                    (SELECT price FROM price_history
                     WHERE product_id = ? AND price IS NOT NULL
                     ORDER BY scraped_at DESC LIMIT 1) AS latest_price,
                    (SELECT MIN(price) FROM price_history
                     WHERE product_id = ? AND price IS NOT NULL) AS lowest_price,
                    (SELECT scraped_at FROM price_history
                     WHERE product_id = ? AND price IS NOT NULL
                     ORDER BY scraped_at DESC LIMIT 1) AS latest_scraped_at,
                    (SELECT error_msg FROM price_history
                     WHERE product_id = ?
                     ORDER BY scraped_at DESC LIMIT 1) AS latest_error
                """,
                (product_id, product_id, product_id, product_id),
            ).fetchone()
        return ProductSummary(
            latest_price=row["latest_price"],
            lowest_price=row["lowest_price"],
            latest_scraped_at=(
                datetime.fromisoformat(row["latest_scraped_at"]).replace(tzinfo=timezone.utc)
                if row["latest_scraped_at"]
                else None
            ),
            latest_error=row["latest_error"],
        )

    def get_latest_price(self, product_id: str) -> Optional[float]:
        return self.get_summary(product_id).latest_price

    def get_lowest_price(self, product_id: str) -> Optional[float]:
        return self.get_summary(product_id).lowest_price

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> PriceRecord:
        return PriceRecord(
            id=row["id"],
            product_id=row["product_id"],
            product_name=row["product_name"],
            site=row["site"],
            price=row["price"],
            currency=row["currency"],
            scraped_at=datetime.fromisoformat(row["scraped_at"]).replace(tzinfo=timezone.utc),
            error_msg=row["error_msg"],
            title=row["title"],
            image_url=row["image_url"],
        )


class RedisBackend(StorageBackend):
    """Redis/Upstash KV backend for serverless/Vercel deployments."""

    def __init__(self, redis_url: str):
        try:
            import redis
        except ImportError as exc:
            raise ImportError("redis package is required for RedisBackend. Install: pip install redis") from exc
        self.client = redis.from_url(redis_url, decode_responses=True)
        self._prefix = "pt"

    def _key(self, product_id: str) -> str:
        return f"{self._prefix}:history:{product_id}"

    def _latest_key(self, product_id: str) -> str:
        return f"{self._prefix}:latest:{product_id}"

    def _min_key(self, product_id: str) -> str:
        return f"{self._prefix}:min:{product_id}"

    def save_price(
        self,
        product_id: str,
        product_name: str,
        site: Optional[str],
        price: Optional[float],
        currency: str,
        scraped_at: datetime,
        error_msg: Optional[str],
        title: Optional[str],
        image_url: Optional[str],
    ) -> None:
        record = {
            "id": scraped_at.timestamp(),
            "product_id": product_id,
            "product_name": product_name,
            "site": site,
            "price": price,
            "currency": currency,
            "scraped_at": scraped_at.isoformat(),
            "error_msg": error_msg,
            "title": title,
            "image_url": image_url,
        }
        payload = json.dumps(record)
        pipe = self.client.pipeline()
        pipe.rpush(self._key(product_id), payload)
        pipe.ltrim(self._key(product_id), -500, -1)  # keep last 500 points
        pipe.set(self._latest_key(product_id), payload)
        if price is not None:
            current_min = self.client.get(self._min_key(product_id))
            if current_min is None or price < float(current_min):
                pipe.set(self._min_key(product_id), price)
        pipe.execute()

    def get_price_history(self, product_id: str, limit: int = 100) -> list[PriceRecord]:
        items = self.client.lrange(self._key(product_id), -limit, -1)
        return list(reversed([self._json_to_record(i) for i in items]))

    def get_summary(self, product_id: str) -> ProductSummary:
        latest = self.client.get(self._latest_key(product_id))
        min_raw = self.client.get(self._min_key(product_id))
        latest_price = latest_error = latest_scraped_at = None
        if latest:
            rec = json.loads(latest)
            latest_price = rec.get("price")
            latest_error = rec.get("error_msg")
            latest_scraped_at = datetime.fromisoformat(rec["scraped_at"])
        return ProductSummary(
            latest_price=latest_price,
            lowest_price=float(min_raw) if min_raw else None,
            latest_scraped_at=latest_scraped_at,
            latest_error=latest_error,
        )

    def get_latest_price(self, product_id: str) -> Optional[float]:
        return self.get_summary(product_id).latest_price

    def get_lowest_price(self, product_id: str) -> Optional[float]:
        return self.get_summary(product_id).lowest_price

    @staticmethod
    def _json_to_record(json_str: str) -> PriceRecord:
        data = json.loads(json_str)
        return PriceRecord(
            id=data["id"],
            product_id=data["product_id"],
            product_name=data["product_name"],
            site=data.get("site"),
            price=data.get("price"),
            currency=data.get("currency", "INR"),
            scraped_at=datetime.fromisoformat(data["scraped_at"]),
            error_msg=data.get("error_msg"),
            title=data.get("title"),
            image_url=data.get("image_url"),
        )


class PriceHistoryDB:
    def __init__(self, backend: StorageBackend):
        self.backend = backend

    def save_price(
        self,
        product_id: str,
        product_name: str,
        site: Optional[str] = None,
        price: Optional[float] = None,
        currency: str = "INR",
        error_msg: Optional[str] = None,
        title: Optional[str] = None,
        image_url: Optional[str] = None,
    ) -> None:
        self.backend.save_price(
            product_id=product_id,
            product_name=product_name,
            site=site,
            price=price,
            currency=currency,
            scraped_at=datetime.now(timezone.utc),
            error_msg=error_msg,
            title=title,
            image_url=image_url,
        )

    def get_price_history(self, product_id: str, limit: int = 100) -> list[PriceRecord]:
        return self.backend.get_price_history(product_id, limit)

    def get_summary(self, product_id: str) -> ProductSummary:
        return self.backend.get_summary(product_id)

    def get_lowest_price(self, product_id: str) -> Optional[float]:
        return self.backend.get_lowest_price(product_id)

    def get_latest_price(self, product_id: str) -> Optional[float]:
        return self.backend.get_latest_price(product_id)

    def close(self) -> None:
        self.backend.close()


def _create_backend() -> StorageBackend:
    redis_url = settings.redis_url
    if redis_url:
        return RedisBackend(redis_url)
    return SQLiteBackend(settings.database_url)


_db_instance: PriceHistoryDB | None = None


def get_db() -> PriceHistoryDB:
    global _db_instance
    if _db_instance is None:
        _db_instance = PriceHistoryDB(_create_backend())
    return _db_instance
