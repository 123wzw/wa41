from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
import uuid


class DeviceStatus(BaseModel):
    device_id: str
    device_type: str
    state: str
    controller_id: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class DeviceSnapshot(BaseModel):
    device_id: str
    device_type: str
    current_state: str
    last_controller_id: str
    last_update: datetime
    previous_states: list[dict] = []


class ConflictRecord(BaseModel):
    conflict_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    device_id: str
    device_type: str
    conflicting_states: list[dict]
    resolved_state: str
    resolution_strategy: str
    diagnosis: str = ""
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    resolved: bool = True


class ConflictHistoryResponse(BaseModel):
    total: int
    conflicts: list[ConflictRecord]


class DeviceStateResponse(BaseModel):
    device_id: str
    state: str
    last_update: datetime
    last_controller_id: str


class ConflictDeviceStats(BaseModel):
    device_id: str
    conflict_count: int
    rank: int


class ConflictDevicesStatsResponse(BaseModel):
    top_devices: list[ConflictDeviceStats]
