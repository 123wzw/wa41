from datetime import datetime
from typing import Optional


DEVICE_TYPE_NAMES = {
    "light": "灯",
    "socket": "插座",
    "curtain": "窗帘",
    "ac": "空调",
    "heater": "加热器",
    "fan": "风扇",
    "tv": "电视",
}


STRATEGY_NAMES = {
    "last_wins": "最后指令优先",
    "highest_priority": "设备优先级优先",
    "specific_device": "特定设备优先（墙壁开关优先）",
}


class DiagnosisGenerator:
    def generate(
        self,
        device_id: str,
        device_type: str,
        conflicting_states: list[dict],
        resolved_state: str,
        resolution_strategy: str,
        timestamp: Optional[datetime] = None
    ) -> str:
        device_name = self._get_device_name(device_id, device_type)
        time_str = self._format_time(timestamp)
        state_descriptions = self._format_conflicting_states(conflicting_states)
        strategy_name = STRATEGY_NAMES.get(resolution_strategy, resolution_strategy)

        if len(conflicting_states) == 2:
            template = (
                "{device} 在 {time} 收到来自 {controller_a} 的 {state_a} "
                "和 {controller_b} 的 {state_b}，"
                "根据{strategy}规则已自动纠正为 {final_state}"
            )
            return template.format(
                device=device_name,
                time=time_str,
                controller_a=self._format_controller(conflicting_states[0]["controller_id"]),
                state_a=conflicting_states[0]["state"],
                controller_b=self._format_controller(conflicting_states[1]["controller_id"]),
                state_b=conflicting_states[1]["state"],
                strategy=strategy_name,
                final_state=resolved_state
            )
        else:
            template = (
                "{device} 在 {time} 收到 {count} 条冲突指令：{states}，"
                "根据{strategy}规则已自动纠正为 {final_state}"
            )
            return template.format(
                device=device_name,
                time=time_str,
                count=len(conflicting_states),
                states=state_descriptions,
                strategy=strategy_name,
                final_state=resolved_state
            )

    def _get_device_name(self, device_id: str, device_type: str) -> str:
        type_name = DEVICE_TYPE_NAMES.get(device_type, device_type)
        return f"{type_name} {device_id}"

    def _format_time(self, dt: Optional[datetime]) -> str:
        if dt is None:
            dt = datetime.utcnow()
        return dt.strftime("%H:%M:%S")

    def _format_conflicting_states(self, states: list[dict]) -> str:
        formatted = []
        for s in states:
            controller = self._format_controller(s["controller_id"])
            formatted.append(f"{controller}→{s['state']}")
        return "、".join(formatted)

    def _format_controller(self, controller_id: str) -> str:
        controller_id = controller_id.lower()
        if "wall_switch" in controller_id:
            return f"开关{controller_id.split('_')[-1]}"
        if "mobile_app" in controller_id:
            return f"手机APP{controller_id.split('_')[-1]}"
        if "voice_assistant" in controller_id:
            return f"语音助手{controller_id.split('_')[-1]}"
        if "timer" in controller_id:
            return f"定时器{controller_id.split('_')[-1]}"
        if "sensor" in controller_id:
            return f"传感器{controller_id.split('_')[-1]}"
        if "api" in controller_id:
            return f"API接口"
        return controller_id


diagnosis_generator = DiagnosisGenerator()
