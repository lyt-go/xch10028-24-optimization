"""地层记录 -- 探方内各层位的地层描述。上游依赖探方布设，下游供遗物登记和土样采集引用。"""
from __future__ import annotations
from typing import Any
from app.services.base import BaseModuleService
from app.store import store


class StratumRecordService(BaseModuleService):
    MODULE = "stratum_record"
    ENTITY = "地层档案"
    LIST_FIELDS = ["所属探方", "层位编号", "土层描述", "包含物特征", "土质土色", "层厚数据", "记录人", "备注说明"]
    REQUIRED_FIELDS = ["所属探方", "层位编号", "土层描述"]
    STATUS_ORDER = ["待记录", "已记录", "已复核", "需补充"]
    ACTION_RULES = {"确认层位": "已记录", "提交复核": "已复核", "补充信息": "需补充"}
    NEGATIVE_ACTIONS = []
    LINK_FIELD = "所属探方"
    LINK_TARGET = "trench_layout"
    LINK_TARGET_FIELD = "探方编号"
    CROSS_CHECK = [
        {"actions": ["确认层位", "提交复核"], "module": "trench_layout",
         "link_field": "所属探方", "target_field": "探方编号",
         "require_statuses": ["已布设", "发掘中"], "require_exists": True},
    ]

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        # 地层复核提交必须关联剖面高程确认单，且整组起点与各段高程可从同一份测点记录复算
        if action == "提交复核":
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            from app.services import service_for
            gate_svc = service_for("elevation_confirmation")
            gate = gate_svc.stratum_gate(
                str(entry.get("所属探方", "")), str(entry.get("层位编号", ""))
            )
            if not gate["允许提交"]:
                return None, gate["说明"]
        return super()._run_action(entry_id, action)

    def stratum_profile(self, trench_code: str = "") -> dict[str, Any]:
        """地层柱状图数据：按深度排序并附加包含物和土样信息。"""
        strata = store.rows(self.MODULE)
        if trench_code:
            strata = [s for s in strata if str(s.get("所属探方", "")) == trench_code]
        result = []
        for s in strata:
            stratum_code = s.get("层位编号", "")
            artifacts = [r for r in store.rows("artifact_register")
                         if str(r.get("出土层位", "")) == stratum_code]
            samples = [r for r in store.rows("soil_sample_tag")
                       if str(r.get("取样层位", "")) == stratum_code]
            result.append({
                "id": s["id"], "code": stratum_code,
                "trench": s.get("所属探方", ""),
                "description": s.get("土层描述", ""),
                "soil_color": s.get("土质土色", ""),
                "thickness": s.get("层厚数据", ""),
                "inclusions": s.get("包含物特征", ""),
                "recorder": s.get("记录人", ""),
                "status": s.get("status", ""),
                "artifact_count": len(artifacts),
                "sample_count": len(samples),
                "artifacts": [{"id": a["id"], "name": a.get("器物名称"), "type": a.get("遗物类型")} for a in artifacts[:5]],
                "samples": [{"id": sp["id"], "code": sp.get("样品编号"), "purpose": sp.get("取样目的")} for sp in samples[:3]],
            })
        return {"ok": True, "profile": result, "count": len(result)}