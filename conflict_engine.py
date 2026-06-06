from datetime import datetime, timedelta
from typing import Optional, Callable
from models import DeviceStatus, DeviceSnapshot, ConflictRecord
from config import settings


DEVICE_PRIORITY_MAP = {
    "wall_switch": 10,
    "mobile_app": 5,
    "voice_assistant": 8,
    "timer": 3,
    "sensor": 1,
}


class ConflictDetector:
    CONFLICT_WINDOW_SECONDS = 2

    def detect_conflict(
        self,
        new_status: DeviceStatus,
        snapshot: Optional[DeviceSnapshot]
    ) -> Optional[list[dict]]:
        if not snapshot:
            return None

        now = datetime.utcnow()
        window_start = now - timedelta(seconds=self.CONFLICT_WINDOW_SECONDS)

        recent_states = []
        for state in snapshot.previous_states:
            state_time = datetime.fromisoformat(state["timestamp"])
            if state_time >= window_start:
                recent_states.append(state)

        if snapshot.last_update >= window_start:
            recent_states.append({
                "controller_id": snapshot.last_controller_id,
                "state": snapshot.current_state,
                "timestamp": snapshot.last_update.isoformat()
            })

        conflicting_states = []
        for state in recent_states:
            if state["state"] != new_status.state:
                conflicting_states.append(state)

        if conflicting_states:
            all_states = conflicting_states + [{
                "controller_id": new_status.controller_id,
                "state": new_status.state,
                "timestamp": new_status.timestamp.isoformat()
            }]

            controllers = set(s["controller_id"] for s in all_states)
            if len(controllers) <= 1:
                return None

            return all_states

        return None


class PriorityResolver:
    def __init__(self):
        self.strategies: dict[str, Callable] = {
            "last_wins": self._last_wins_strategy,
            "highest_priority": self._highest_priority_strategy,
            "specific_device": self._specific_device_strategy,
        }

    def resolve(self, conflicting_states: list[dict], strategy: Optional[str] = None) -> tuple[str, str]:
        if not conflicting_states:
            raise ValueError("No conflicting states to resolve")

        strategy = strategy or settings.conflict_resolution_strategy
        resolver = self.strategies.get(strategy, self._last_wins_strategy)
        resolved_state, used_strategy = resolver(conflicting_states)
        return resolved_state, used_strategy

    def _last_wins_strategy(self, conflicting_states: list[dict]) -> tuple[str, str]:
        sorted_states = sorted(
            conflicting_states,
            key=lambda x: x["timestamp"],
            reverse=True
        )
        return sorted_states[0]["state"], "last_wins"

    def _highest_priority_strategy(self, conflicting_states: list[dict]) -> tuple[str, str]:
        def get_priority(state: dict) -> int:
            controller_id = state["controller_id"]
            for device_type, priority in DEVICE_PRIORITY_MAP.items():
                if device_type in controller_id.lower():
                    return priority
            return 0

        sorted_states = sorted(
            conflicting_states,
            key=lambda x: (get_priority(x), x["timestamp"]),
            reverse=True
        )
        return sorted_states[0]["state"], "highest_priority"

    def _specific_device_strategy(self, conflicting_states: list[dict]) -> tuple[str, str]:
        wall_switch_states = [
            s for s in conflicting_states
            if "wall_switch" in s["controller_id"].lower()
        ]
        if wall_switch_states:
            sorted_wall = sorted(
                wall_switch_states,
                key=lambda x: x["timestamp"],
                reverse=True
            )
            return sorted_wall[0]["state"], "specific_device"
        return self._last_wins_strategy(conflicting_states)


conflict_detector = ConflictDetector()
priority_resolver = PriorityResolver()
