from fastapi import APIRouter, HTTPException, Query
from typing import Optional
from models import (
    ConflictHistoryResponse,
    ConflictRecord,
    DeviceStateResponse,
    DeviceSnapshot,
    ConflictDevicesStatsResponse,
    ConflictDeviceStats
)
from storage import redis_client
from mqtt_handler import mqtt_client

router = APIRouter(prefix="/api/v1", tags=["smart-home"])


@router.get("/devices", response_model=list[DeviceStateResponse])
async def get_all_devices():
    devices = redis_client.get_all_devices()
    return [
        DeviceStateResponse(
            device_id=d.device_id,
            state=d.current_state,
            last_update=d.last_update,
            last_controller_id=d.last_controller_id
        )
        for d in devices
    ]


@router.get("/devices/{device_id}", response_model=DeviceSnapshot)
async def get_device(device_id: str):
    snapshot = redis_client.get_device_snapshot(device_id)
    if not snapshot:
        raise HTTPException(status_code=404, detail="Device not found")
    return snapshot


@router.delete("/devices/{device_id}")
async def delete_device(device_id: str):
    deleted = redis_client.delete_device(device_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Device not found")
    return {"message": "Device deleted successfully"}


@router.get("/conflicts", response_model=ConflictHistoryResponse)
async def get_conflict_history(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0)
):
    conflicts, total = redis_client.get_conflict_history(limit=limit, offset=offset)
    return ConflictHistoryResponse(total=total, conflicts=conflicts)


@router.get("/conflicts/{conflict_id}", response_model=ConflictRecord)
async def get_conflict_detail(conflict_id: str):
    conflicts, _ = redis_client.get_conflict_history(limit=1000, offset=0)
    for conflict in conflicts:
        if conflict.conflict_id == conflict_id:
            return conflict
    raise HTTPException(status_code=404, detail="Conflict record not found")


@router.post("/devices/{device_id}/command")
async def send_device_command(device_id: str, state: str, source: Optional[str] = "api"):
    valid_states = ["ON", "OFF", "OPEN", "CLOSE", "STOP"]
    if state not in valid_states:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid state. Must be one of: {valid_states}"
        )
    mqtt_client.publish_command(device_id, state, source)
    return {"message": "Command sent", "device_id": device_id, "state": state}


@router.get("/stats/conflict-devices", response_model=ConflictDevicesStatsResponse)
async def get_top_conflict_devices():
    top_devices = redis_client.get_top_conflict_devices(top_n=3)
    result = []
    for i, (device_id, count) in enumerate(top_devices):
        result.append(
            ConflictDeviceStats(
                device_id=device_id,
                conflict_count=count,
                rank=i + 1
            )
        )
    return ConflictDevicesStatsResponse(top_devices=result)


@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "smart-home-controller"}
