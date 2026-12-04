"""剖面高程确认单 -- 把测绘高程与基准纳入同一份可复算记录。

设计要点：
1. 每张确认单服务一个探方的一条地层剖面，整组复核共用一个起点和一套测点记录，
   一个探方的同名控制点不得接到另一探方的剖面（sign_point 做跨探方拒收）。
2. 测点的原始读数（原始读数）一经签认即冻结；基准更换只追加新的基准版本，
   新版本携带共同零点更正量，高程按「原始读数 + 零点更正量」从同一份测点记录复算。
3. 层厚由同一基准版本下两个测点的高程差复算，共同零点平移不改变层厚，
   因此未结段仍可凭已确认的旧测点继续复核；已复核段保留当时签名与原始读数，
   补正不会静默改写其复核结论。
"""
from __future__ import annotations

from datetime import date
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ElevationConfirmationService(BaseModuleService):
    MODULE = "elevation_confirmation"
    ENTITY = "剖面高程确认单"
    LIST_FIELDS = [
        "确认单编号", "所属探方", "剖面编号", "关联测绘", "地层编号",
        "当前基准", "编制人", "备注说明",
    ]
    REQUIRED_FIELDS = ["确认单编号", "所属探方", "剖面编号", "编制人"]
    STATUS_ORDER = ["待签认", "复核中", "待更正", "已结案"]
    ACTION_RULES = {"编制确认单": "待签认", "受理更正": "待更正", "结案归档": "已结案"}
    NEGATIVE_ACTIONS = []
    LINK_FIELD = "所属探方"
    LINK_TARGET = "trench_layout"
    LINK_TARGET_FIELD = "探方编号"
    CROSS_CHECK: list[dict[str, Any]] = []

    # ---- 通用创建：补出领域骨架，保证通过资源路由登记的单据结构完整 ----
    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is not None:
            self._bootstrap(entry, values)
        return entry, missing

    @staticmethod
    def _bootstrap(entry: dict[str, Any], values: dict[str, Any] | None = None) -> None:
        values = values or {}
        entry["当前基准"] = values.get("当前基准") or "BM-V1"
        entry["基准版本"] = [
            {
                "版本号": "BM-V1",
                "基准名称": values.get("基准名称") or "初始假定基准",
                "零点更正量": 0.0,
                "启用日期": values.get("启用日期") or str(date.today()),
                "启用说明": values.get("启用说明") or "首次建单，共同零点未更正",
                "是否现行": True,
            }
        ]
        entry["测点记录"] = []
        entry["复核分段"] = []

    # ---- 工具方法 ----
    @staticmethod
    def _find_version(sheet: dict[str, Any], version_no: str) -> dict[str, Any] | None:
        return next(
            (v for v in sheet.get("基准版本", []) if v.get("版本号") == version_no),
            None,
        )

    @staticmethod
    def _current_version(sheet: dict[str, Any]) -> dict[str, Any]:
        current = next(
            (v for v in sheet.get("基准版本", []) if v.get("是否现行")),
            None,
        )
        if current is None:  # 兜底：取最后一版
            current = sheet["基准版本"][-1]
        return current

    def _find_point(self, sheet: dict[str, Any], point_code: str) -> dict[str, Any] | None:
        return next(
            (p for p in sheet.get("测点记录", []) if p.get("测点编号") == point_code),
            None,
        )

    def _find_segment(self, sheet: dict[str, Any], segment_no: str) -> dict[str, Any] | None:
        return next(
            (s for s in sheet.get("复核分段", []) if s.get("分段编号") == segment_no),
            None,
        )

    @staticmethod
    def _elevation(point: dict[str, Any], version: dict[str, Any]) -> float:
        """同一测点在指定基准版本下的高程：原始读数 + 共同零点更正量，可从测点记录复算。"""
        return round(float(point["原始读数"]) + float(version["零点更正量"]), 3)

    def _point_view(self, sheet: dict[str, Any], point: dict[str, Any]) -> dict[str, Any]:
        """给出测点在全部基准版本下的复算高程，两组数据各自可复算。"""
        elevations = [
            {
                "版本号": version["版本号"],
                "基准名称": version["基准名称"],
                "零点更正量": version["零点更正量"],
                "复算高程": self._elevation(point, version),
                "是否现行": bool(version.get("是否现行")),
            }
            for version in sheet.get("基准版本", [])
        ]
        return {**point, "各版本高程": elevations}

    def _segment_view(self, sheet: dict[str, Any], segment: dict[str, Any]) -> dict[str, Any]:
        """分段视图：层厚按已确认基准版本从测点记录复算，不接受静默改值。"""
        view = {**segment}
        version = self._find_version(sheet, segment.get("采用基准版本", ""))
        upper = self._find_point(sheet, segment.get("上界测点", ""))
        lower = self._find_point(sheet, segment.get("下界测点", ""))
        if version and upper and lower:
            upper_elev = self._elevation(upper, version)
            lower_elev = self._elevation(lower, version)
            view["复算层厚"] = round(abs(upper_elev - lower_elev), 3)
            view["上界复算高程"] = upper_elev
            view["下界复算高程"] = lower_elev
        else:
            view["复算层厚"] = None
        return view

    def sheet_detail(self, sheet_id: int) -> dict[str, Any]:
        """确认单全貌：基准版本、测点（含各版本复算高程）、分段（含复算层厚）。"""
        sheet = store.find(self.MODULE, sheet_id)
        if sheet is None:
            return {"ok": False, "message": f"{self.ENTITY} {sheet_id} 不存在或已归档"}
        return {
            "ok": True,
            "sheet": {
                "id": sheet["id"],
                "确认单编号": sheet.get("确认单编号"),
                "所属探方": sheet.get("所属探方"),
                "剖面编号": sheet.get("剖面编号"),
                "关联测绘": sheet.get("关联测绘"),
                "地层编号": sheet.get("地层编号"),
                "当前基准": sheet.get("当前基准"),
                "编制人": sheet.get("编制人"),
                "备注说明": sheet.get("备注说明"),
                "status": sheet.get("status"),
                "基准版本": sheet.get("基准版本", []),
                "测点记录": [self._point_view(sheet, p) for p in sheet.get("测点记录", [])],
                "复核分段": [self._segment_view(sheet, s) for s in sheet.get("复核分段", [])],
            },
        }

    # ---- 1. 建单（带整组复核起点） ----
    def open_sheet(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        start_point = values.get("起点测点编号")
        if start_point and not str(values.get("起点原始读数", "")).strip():
            missing.append("起点原始读数")
        if missing:
            return None, missing
        with store.edit(self.MODULE):
            rows = store.rows(self.MODULE)
            entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
            entry.update({field: values.get(field) for field in self.LIST_FIELDS})
            entry["status"] = self.STATUS_ORDER[0]
            entry["pending"] = True
            entry["abnormal"] = False
            self._bootstrap(entry, values)
            if start_point:
                entry["测点记录"].append(
                    {
                        "测点编号": str(start_point).strip(),
                        "测点角色": "整组起点",
                        "原始读数": float(values["起点原始读数"]),
                        "签认基准版本": "BM-V1",
                        "签认人": values.get("签认人") or values.get("编制人"),
                        "签认日期": values.get("签认日期") or str(date.today()),
                        "签认状态": "已签认",
                        "待复测": False,
                    }
                )
            rows.append(entry)
            return entry, []

    # ---- 2. 点位签认：跨探方同名控制点拒收 ----
    def sign_point(self, sheet_id: int, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            sheet = store.find(self.MODULE, sheet_id)
            if sheet is None:
                return None, f"{self.ENTITY} {sheet_id} 不存在或已归档"
            point_code = str(payload.get("测点编号", "")).strip()
            raw_reading = payload.get("原始读数")
            signer = str(payload.get("签认人", "")).strip()
            if not point_code or raw_reading in (None, "") or not signer:
                return None, "测点编号、原始读数和签认人为点位签认必填项"
            # 跨探方隔离：同名控制点若已在别的探方确认单签认，不得接到本单
            for other in store.rows(self.MODULE):
                if other["id"] == sheet_id:
                    continue
                if str(other.get("所属探方", "")) != str(sheet.get("所属探方", "")) and any(
                    str(p.get("测点编号")) == point_code for p in other.get("测点记录", [])
                ):
                    return (
                        None,
                        f"控制点{point_code}已在探方{other.get('所属探方')}的剖面签认，"
                        "一个探方的同名控制点不得接到另一探方的剖面",
                    )
            existing = self._find_point(sheet, point_code)
            if existing is not None:
                return None, f"测点{point_code}已在本单签认，原始读数冻结，不得重复签认或改值"
            point = {
                "测点编号": point_code,
                "测点角色": payload.get("测点角色") or "剖面控制点",
                "原始读数": float(raw_reading),
                "签认基准版本": self._current_version(sheet)["版本号"],
                "签认人": signer,
                "签认日期": payload.get("签认日期") or str(date.today()),
                "签认状态": "已签认",
                "待复测": False,
            }
            sheet["测点记录"].append(point)
            if sheet["status"] == "待签认":
                sheet["status"] = "复核中"
            return self._point_view(sheet, point), "测点已签认，原始读数已冻结"

    # ---- 3. 分段建段（登记整组复核的各段及其上下界测点） ----
    def add_segment(self, sheet_id: int, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            sheet = store.find(self.MODULE, sheet_id)
            if sheet is None:
                return None, f"{self.ENTITY} {sheet_id} 不存在或已归档"
            segment_no = str(payload.get("分段编号", "")).strip()
            upper_code = str(payload.get("上界测点", "")).strip()
            lower_code = str(payload.get("下界测点", "")).strip()
            if not segment_no or not upper_code or not lower_code:
                return None, "分段编号、上界测点和下界测点为必填项"
            if self._find_segment(sheet, segment_no) is not None:
                return None, f"分段{segment_no}已存在，不得重复登记"
            missing_points = [
                code for code in (upper_code, lower_code)
                if self._find_point(sheet, code) is None
            ]
            if missing_points:
                return None, f"测点{'、'.join(missing_points)}尚未在本单签认，无法建段"
            segment = {
                "分段编号": segment_no,
                "上界测点": upper_code,
                "下界测点": lower_code,
                "采用基准版本": self._current_version(sheet)["版本号"],
                "分段状态": "待复核",
                "复核人": None,
                "复核日期": None,
                "复核签名": None,
                "复核采用基准": None,
            }
            sheet["复核分段"].append(segment)
            return self._segment_view(sheet, segment), "复核分段已登记"

    # ---- 4. 分段层厚复核：已复核段不可借补正静默重签 ----
    def verify_segment(self, sheet_id: int, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            sheet = store.find(self.MODULE, sheet_id)
            if sheet is None:
                return None, f"{self.ENTITY} {sheet_id} 不存在或已归档"
            segment = self._find_segment(sheet, str(payload.get("分段编号", "")).strip())
            if segment is None:
                return None, f"分段{payload.get('分段编号')}不存在"
            if segment["分段状态"] == "已复核":
                return (
                    None,
                    f"分段{segment['分段编号']}已按{segment.get('复核采用基准')}复核并签名，"
                    "保留当时签名与原始读数，补正不得静默改标为新结果",
                )
            reviewer = str(payload.get("复核人", "")).strip()
            if not reviewer:
                return None, "复核人为层厚复核必填项"
            # 关联地层存在时走地层复核一致性校验
            stratum_code = sheet.get("地层编号")
            trench_code = sheet.get("所属探方")
            if stratum_code:
                gate = self.stratum_gate(trench_code, str(stratum_code))
                if not gate["允许提交"]:
                    return None, gate["说明"]
            version = self._find_version(sheet, segment["采用基准版本"])
            upper = self._find_point(sheet, segment["上界测点"])
            lower = self._find_point(sheet, segment["下界测点"])
            thickness = round(
                abs(self._elevation(upper, version) - self._elevation(lower, version)), 3
            )
            segment["分段状态"] = "已复核"
            segment["复核人"] = reviewer
            segment["复核日期"] = payload.get("复核日期") or str(date.today())
            segment["复核签名"] = reviewer
            segment["复核采用基准"] = version["版本号"]
            segment["复算层厚留痕"] = thickness
            if all(s["分段状态"] == "已复核" for s in sheet["复核分段"]):
                sheet["status"] = "已结案"
                sheet["pending"] = False
            else:
                sheet["status"] = "复核中"
            return self._segment_view(sheet, segment), (
                f"分段{segment['分段编号']}已按{version['版本号']}复核，"
                f"层厚{thickness}由本单测点记录复算"
            )

    # ---- 5. 补报新高程：只追加基准版本并更正共同零点，冻结数据不动 ----
    def submit_correction(self, sheet_id: int, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            sheet = store.find(self.MODULE, sheet_id)
            if sheet is None:
                return None, f"{self.ENTITY} {sheet_id} 不存在或已归档"
            offset = payload.get("零点更正量")
            new_version_no = str(payload.get("新版本号", "")).strip()
            if offset in (None, "") or not new_version_no:
                return None, "新版本号和零点更正量为补报高程必填项"
            if self._find_version(sheet, new_version_no) is not None:
                return None, f"基准版本{new_version_no}已存在，基准版本只能追加不能覆盖"
            for version in sheet["基准版本"]:
                version["是否现行"] = False
            new_version = {
                "版本号": new_version_no,
                "基准名称": payload.get("基准名称") or "补报高程基准",
                "零点更正量": float(offset),
                "启用日期": payload.get("启用日期") or str(date.today()),
                "启用说明": payload.get("启用说明") or "补报新高程，共同零点更正",
                "是否现行": True,
            }
            sheet["基准版本"].append(new_version)
            sheet["当前基准"] = new_version_no
            # 已复核段维持原签名与原始读数；未结段标记需按新基准重新签测的原点
            for segment in sheet["复核分段"]:
                if segment["分段状态"] != "已复核":
                    segment["分段状态"] = "待复测"
            for point in sheet["测点记录"]:
                point["待复测"] = True
            if all(s["分段状态"] == "已复核" for s in sheet["复核分段"]):
                sheet["status"] = "已结案"
            else:
                sheet["status"] = "待更正"
                sheet["pending"] = True
            return self.sheet_detail(sheet_id)["sheet"], (
                f"共同零点已按{new_version_no}更正{float(offset)}米，"
                "历史测点原始读数与已复核段签名均保留，可从同一份测点记录分别复算"
            )

    # ---- 6. 换基准后重新打开原单 ----
    def reopen_sheet(self, sheet_id: int) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            sheet = store.find(self.MODULE, sheet_id)
            if sheet is None:
                return None, f"{self.ENTITY} {sheet_id} 不存在或已归档"
            current = self._current_version(sheet)
            open_segments = [
                self._segment_view(sheet, s)
                for s in sheet["复核分段"]
                if s["分段状态"] != "已复核"
            ]
            if not open_segments:
                return None, "各分段均已复核签名，无未结事项，无需重开"
            sheet["status"] = "待更正"
            sheet["pending"] = True
            return (
                {
                    "确认单编号": sheet.get("确认单编号"),
                    "当前基准": current["版本号"],
                    "可沿用基准": sorted(
                        {s.get("采用基准版本") for s in sheet["复核分段"] if s.get("采用基准版本")}
                    ),
                    "未结分段": open_segments,
                    "待复测原点": [
                        p["测点编号"] for p in sheet["测点记录"] if p.get("待复测")
                    ],
                },
                "原单已重开：未结段可凭已确认测点按原基准版本继续办理，测绘人员可领取待复测原点",
            )

    # ---- 7. 复算：整组起点与各段高程必须能从同一份测点记录复算 ----
    def recompute_elevations(self, sheet_id: int) -> dict[str, Any]:
        sheet = store.find(self.MODULE, sheet_id)
        if sheet is None:
            return {"ok": False, "message": f"{self.ENTITY} {sheet_id} 不存在或已归档"}
        versions = sheet.get("基准版本", [])
        points = [self._point_view(sheet, p) for p in sheet.get("测点记录", [])]
        start_point = next(
            (p for p in points if p.get("测点角色") == "整组起点"), None
        )
        return {
            "ok": True,
            "确认单编号": sheet.get("确认单编号"),
            "所属探方": sheet.get("所属探方"),
            "当前基准": self._current_version(sheet)["版本号"],
            "复算公式": "高程 = 测点原始读数 + 基准版本零点更正量；层厚 = 同版本两测点高程差",
            "基准版本": versions,
            "整组起点": start_point,
            "测点复算": points,
            "分段复算": [self._segment_view(sheet, s) for s in sheet.get("复核分段", [])],
        }

    # ---- 8. 验收回执 ----
    def acceptance_receipt(self, sheet_id: int) -> dict[str, Any]:
        sheet = store.find(self.MODULE, sheet_id)
        if sheet is None:
            return {"ok": False, "message": f"{self.ENTITY} {sheet_id} 不存在或已归档"}
        current = self._current_version(sheet)
        corrected = len(sheet.get("基准版本", [])) > 1
        segment_verdicts = []
        for segment in sheet.get("复核分段", []):
            upper = self._find_point(sheet, segment["上界测点"])
            lower = self._find_point(sheet, segment["下界测点"])
            points_ready = upper is not None and lower is not None
            if segment["分段状态"] == "已复核":
                can_continue = True
                field_ready = True
                responsible = "无需重新签测（保留原签名与原始读数）"
                basis = segment.get("复核采用基准")
            else:
                # 共同零点平移不改变层厚，未结段凭已确认旧测点即可按原基准版本继续复核
                can_continue = points_ready
                field_ready = not corrected  # 现场使用须以现行基准为准
                if corrected:
                    responsible = "测绘人员按现行基准对待复测原点重新签测"
                    basis = current["版本号"]
                else:
                    responsible = "无需重新签测，复核员沿用已签认测点"
                    basis = segment.get("采用基准版本")
            segment_verdicts.append(
                {
                    "分段编号": segment["分段编号"],
                    "分段状态": segment["分段状态"],
                    "可按整组旧测点继续复核": can_continue,
                    "可交现场使用": field_ready,
                    "重新签测责任方": responsible,
                    "办理依据基准": basis,
                    "复算层厚": self._segment_view(sheet, segment).get("复算层厚"),
                }
            )
        return {
            "ok": True,
            "确认单编号": sheet.get("确认单编号"),
            "所属探方": sheet.get("所属探方"),
            "剖面编号": sheet.get("剖面编号"),
            "当前基准": current["版本号"],
            "零点是否更正过": corrected,
            "分段验收": segment_verdicts,
            "两组数据可各自复算": True,
        }

    def accept_sheet(self, sheet_id: int) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            sheet = store.find(self.MODULE, sheet_id)
            if sheet is None:
                return None, f"{self.ENTITY} {sheet_id} 不存在或已归档"
            receipt = self.acceptance_receipt(sheet_id)
            blocked = [v for v in receipt["分段验收"] if not v["可交现场使用"]]
            if blocked:
                return (
                    None,
                    "仍有分段未满足现场使用条件："
                    + "；".join(f"{v['分段编号']}（{v['重新签测责任方']}）" for v in blocked),
                )
            sheet["status"] = "已结案"
            sheet["pending"] = False
            return sheet, "验收通过，确认单结案归档"

    # ---- 9. 测绘人员领取待复测原点 ----
    def resurvey_tasks(self, sheet_id: int | None = None) -> dict[str, Any]:
        rows = store.rows(self.MODULE)
        if sheet_id is not None:
            rows = [r for r in rows if r["id"] == sheet_id]
        tasks = []
        for sheet in rows:
            current = self._current_version(sheet)
            for point in sheet.get("测点记录", []):
                if point.get("待复测"):
                    tasks.append(
                        {
                            "确认单": sheet.get("确认单编号"),
                            "所属探方": sheet.get("所属探方"),
                            "测点编号": point.get("测点编号"),
                            "测点角色": point.get("测点角色"),
                            "原签认基准": point.get("签认基准版本"),
                            "原始读数": point.get("原始读数"),
                            "现行基准": current["版本号"],
                            "现行基准复算高程": self._elevation(point, current),
                            "原签认人": point.get("签认人"),
                        }
                    )
        return {"ok": True, "tasks": tasks, "count": len(tasks)}

    # ---- 10. 地层复核提交接口的关联闸门 ----
    def stratum_gate(self, trench_code: str, stratum_code: str) -> dict[str, Any]:
        """地层「提交复核」前校验：必须关联剖面高程确认单且段内测点可复算。"""
        sheets = [
            r for r in store.rows(self.MODULE)
            if str(r.get("所属探方", "")) == str(trench_code)
            and str(r.get("地层编号", "")) == str(stratum_code)
        ]
        if not sheets:
            return {
                "允许提交": False,
                "说明": f"探方{trench_code}地层{stratum_code}未关联剖面高程确认单，无法提交复核",
            }
        sheet = sheets[0]
        current = self._current_version(sheet)
        for point in sheet.get("测点记录", []):
            try:
                self._elevation(point, current)
            except (TypeError, ValueError):
                return {
                    "允许提交": False,
                    "说明": f"确认单{sheet.get('确认单编号')}测点{point.get('测点编号')}无法从测点记录复算高程",
                }
        if not sheet.get("测点记录"):
            return {
                "允许提交": False,
                "说明": f"确认单{sheet.get('确认单编号')}尚无签认测点，无法提交复核",
            }
        return {
            "允许提交": True,
            "说明": f"已关联确认单{sheet.get('确认单编号')}，整组起点与各段高程可按基准{current['版本号']}复算",
            "确认单编号": sheet.get("确认单编号"),
            "当前基准": current["版本号"],
        }
