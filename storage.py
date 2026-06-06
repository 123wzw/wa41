import json
import redis
from datetime import datetime
from typing import Optional
from config import settings
from models import DeviceSnapshot, ConflictRecord, DeviceStatus


class RedisClient:
    def __init__(self):
        self.client = redis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            password=settings.redis_password,
            decode_responses=True
        )

    def get_device_snapshot(self, device_id: str) -> Optional[DeviceSnapshot]:
        key = f"{settings.device_snapshot_key}:{device_id}"
        data = self.client.get(key)
        if data:
            return DeviceSnapshot(**json.loads(data))
        return None

    def save_device_snapshot(self, snapshot: DeviceSnapshot) -> None:
        key = f"{settings.device_snapshot_key}:{snapshot.device_id}"
        self.client.set(key, snapshot.model_dump_json())

    def get_all_devices(self) -> list[DeviceSnapshot]:
        pattern = f"{settings.device_snapshot_key}:*"
        keys = self.client.keys(pattern)
        devices = []
        for key in keys:
            data = self.client.get(key)
            if data:
                devices.append(DeviceSnapshot(**json.loads(data)))
        return devices

    def add_conflict_record(self, record: ConflictRecord) -> None:
        key = settings.conflict_history_key
        self.client.lpush(key, record.model_dump_json())
        self.client.ltrim(key, 0, settings.conflict_history_limit - 1)

    def get_conflict_history(self, limit: int = 100, offset: int = 0) -> tuple[list[ConflictRecord], int]:
        key = settings.conflict_history_key
        total = self.client.llen(key)
        end = offset + limit - 1
        data_list = self.client.lrange(key, offset, end)
        conflicts = [ConflictRecord(**json.loads(data)) for data in data_list]
        return conflicts, total

    def delete_device(self, device_id: str) -> bool:
        key = f"{settings.device_snapshot_key}:{device_id}"
        return bool(self.client.delete(key))

    def clear_all(self) -> None:
        self.client.flushdb()

    def add_pending_status(self, device_id: str, status: DeviceStatus) -> None:
        key = f"pending:status:{device_id}"
        self.client.rpush(key, status.model_dump_json())
        self.client.expire(key, 60)

    def get_pending_statuses(self, device_id: str) -> list[DeviceStatus]:
        key = f"pending:status:{device_id}"
        data_list = self.client.lrange(key, 0, -1)
        return [DeviceStatus(**json.loads(data)) for data in data_list]

    def clear_pending_statuses(self, device_id: str) -> None:
        key = f"pending:status:{device_id}"
        self.client.delete(key)

    def has_pending_statuses(self, device_id: str) -> bool:
        key = f"pending:status:{device_id}"
        return self.client.exists(key) > 0

    def get_top_conflict_devices(self, top_n: int = 3) -> list[tuple[str, int]]:
        key = settings.conflict_history_key
        data_list = self.client.lrange(key, 0, -1)
        device_counts: dict[str, int] = {}

        for data in data_list:
            try:
                record = ConflictRecord(**json.loads(data))
                device_counts[record.device_id] = device_counts.get(record.device_id, 0) + 1
            except Exception:
                continue

        sorted_devices = sorted(
            device_counts.items(),
            key=lambda x: x[1],
            reverse=True
        )
        return sorted_devices[:top_n]


redis_client = RedisClient()
