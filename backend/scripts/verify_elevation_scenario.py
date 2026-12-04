#!/usr/bin/env python3
"""SURV-116 / STRA-1116 场景端到端核验脚本（仅读取 HTTP 接口，不导入应用代码）。

覆盖需求：
1. 测绘高程与基准在同一份确认单查看；整组起点与各段高程可从同一份测点记录复算。
2. 跨探方同名控制点拒收。
3. 第一段已复核签名保留；补报新高程更正共同零点 1 米，不能静默把第一段标成新结果。
4. 第二段只有点位签认、未办层厚复核；换基准后重开原单，可查未结段办理依据与待复测原点。
5. 地层「提交复核」接口必须关联剖面高程确认单。
6. 验收回执回答：第二段能否按整组旧测点继续复核、能否交现场使用、哪方重新签测；两组数据各能复算。
"""
import json
import sys
import urllib.request
import urllib.error

BASE = "http://127.0.0.1:8000"
failures = []


def call(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())


def check(name: str, condition: bool, detail=""):
    mark = "PASS" if condition else "FAIL"
    print(f"[{mark}] {name}" + (f" —— {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


# ---------- 0. 健康检查与种子确认单 ----------
status, body = call("GET", "/api/health")
check("服务健康", status == 200 and body["ok"] is True)

status, body = call("GET", "/api/elevation-sheets/1")
check("读取确认单 ELEV-116", status == 200 and body["sheet"]["确认单编号"] == "ELEV-116")
sheet = body["sheet"]
check("整组起点 CP-00 已签认", any(p["测点编号"] == "CP-00" and p["测点角色"] == "整组起点" for p in sheet["测点记录"]))
seg1 = next(s for s in sheet["复核分段"] if s["分段编号"] == "SEG-1")
seg2 = next(s for s in sheet["复核分段"] if s["分段编号"] == "SEG-2")
check("第一段已复核并保留签名", seg1["分段状态"] == "已复核" and seg1["复核签名"] == "复核员Q")
check("第二段仅待复核（层厚复核未结）", seg2["分段状态"] == "待复核" and seg2["复核签名"] is None)

# ---------- 1. 两组数据各能从同一份测点记录复算 ----------
status, body = call("GET", "/api/elevation-sheets/1/recompute")
check("复算接口可用", status == 200 and body["ok"])
point01 = next(p for p in body["测点复算"] if p["测点编号"] == "CP-01")
v1_elev = next(e for e in point01["各版本高程"] if e["版本号"] == "BM-V1")
check("旧基准下 CP-01 高程=原始读数 101.2", abs(v1_elev["复算高程"] - 101.2) < 1e-9, str(v1_elev))
seg2_calc = next(s for s in body["分段复算"] if s["分段编号"] == "SEG-2")
check("第二段旧基准层厚可复算=1.3", abs(seg2_calc["复算层厚"] - 1.3) < 1e-9, str(seg2_calc))
check("第一段复算层厚=1.2", abs(next(s for s in body["分段复算"] if s["分段编号"] == "SEG-1")["复算层厚"] - 1.2) < 1e-9)

# ---------- 2. 跨探方同名控制点拒收 ----------
# 确认单2属于 TREN-0012，已持有 CP-00；在确认单1（TREN-0011）签认 CP-00 应被冻结规则拦，
# 这里改用确认单2再签一个已在 TREN-0011 出现的控制点 CP-01 验证跨探方隔离。
status, body = call("POST", "/api/elevation-sheets/2/points",
                    {"values": {"测点编号": "CP-01", "原始读数": 99.9, "签认人": "测绘师I"}})
check("跨探方同名控制点 CP-01 拒收", status == 200 and body["ok"] is False and "另一探方" in body["message"], body.get("message", ""))

# 本单重复签认同一点位应被拒（原始读数冻结）
status, body = call("POST", "/api/elevation-sheets/1/points",
                    {"values": {"测点编号": "CP-01", "原始读数": 105.0, "签认人": "测绘师H"}})
check("已签认测点重复签认拒收", body["ok"] is False and "冻结" in body["message"], body.get("message", ""))

# ---------- 3. 地层复核提交必须关联确认单 ----------
# STRA-1116（id=19）已关联 ELEV-116，允许提交
status, body = call("POST", "/api/stratum_record/19/actions", {"action": "提交复核"})
check("已关联确认单的地层可提交复核", body["ok"] is True, body.get("message", ""))
# 未关联确认单的地层（STRA-0001, id=1）提交应被拒
status, body = call("POST", "/api/stratum_record/1/actions", {"action": "提交复核"})
check("未关联确认单的地层提交复核被拒", body["ok"] is False and "剖面高程确认单" in body["message"], body.get("message", ""))

# ---------- 4. 补报新高程：共同零点调整 1 米 ----------
status, body = call("POST", "/api/elevation-sheets/1/corrections",
                    {"values": {"新版本号": "BM-V2", "基准名称": "补报新高程基准",
                                "零点更正量": 1.0,
                                "启用说明": "SURV-116补报新高程，共同零点上调1米"}})
check("零点更正 1 米受理", body["ok"] is True, body.get("message", ""))

# 4a. 第一段保留原签名与原始读数，不被静默改成新复核结果
status, body = call("GET", "/api/elevation-sheets/1")
sheet = body["sheet"]
seg1 = next(s for s in sheet["复核分段"] if s["分段编号"] == "SEG-1")
check("第一段仍为已复核且签名/基准不变",
      seg1["分段状态"] == "已复核" and seg1["复核签名"] == "复核员Q" and seg1["复核采用基准"] == "BM-V1")
cp01 = next(p for p in sheet["测点记录"] if p["测点编号"] == "CP-01")
check("CP-01 原始读数冻结为 101.2", abs(cp01["原始读数"] - 101.2) < 1e-9)
# 试图静默重签第一段应被拒
status, body = call("POST", "/api/elevation-sheets/1/segments/verify",
                    {"values": {"分段编号": "SEG-1", "复核人": "复核员Q"}})
check("补正后静默重签第一段被拒", body["ok"] is False and "保留当时签名" in body["message"], body.get("message", ""))

# 4b. 两组数据各自可复算：同一点位在两个基准版本下高程相差恰为 1 米，层厚不变
status, body = call("GET", "/api/elevation-sheets/1/recompute")
cp01v = next(e for e in next(p for p in body["测点复算"] if p["测点编号"] == "CP-01")["各版本高程"] if e["版本号"] == "BM-V1")
cp01v2 = next(e for e in next(p for p in body["测点复算"] if p["测点编号"] == "CP-01")["各版本高程"] if e["版本号"] == "BM-V2")
check("CP-01 新基准高程=102.2（旧值+1米）", abs(cp01v2["复算高程"] - 102.2) < 1e-9, str(cp01v2))
check("新旧基准高程差恰为 1 米", abs((cp01v2["复算高程"] - cp01v["复算高程"]) - 1.0) < 1e-9)
seg2_calc = next(s for s in body["分段复算"] if s["分段编号"] == "SEG-2")
check("零点平移后第二段层厚仍为 1.3（可凭旧测点复算）", abs(seg2_calc["复算层厚"] - 1.3) < 1e-9, str(seg2_calc))

# ---------- 5. 换基准后重新打开原单 ----------
status, body = call("POST", "/api/elevation-sheets/1/reopen", {})
check("原单重开成功", body["ok"] is True, body.get("message", ""))
entry = body["entry"]
open_seg = next(s for s in entry["未结分段"] if s["分段编号"] == "SEG-2")
check("重开可见未结第二段", open_seg["分段状态"] != "已复核")
check("未结段可沿用已确认的 BM-V1 测点办理", "BM-V1" in entry["可沿用基准"], str(entry["可沿用基准"]))
check("测绘人员可领取待复测原点", set(entry["待复测原点"]) == {"CP-00", "CP-01", "CP-02"}, str(entry["待复测原点"]))

# 待复测任务清单
status, body = call("GET", "/api/elevation-sheets/tasks/resurvey")
task_points = {t["测点编号"] for t in body["tasks"] if t["确认单"] == "ELEV-116"}
check("待复测任务清单含三个原点", task_points == {"CP-00", "CP-01", "CP-02"}, str(task_points))

# ---------- 6. 复核员带第一段签字与第二段已认测点继续原单，完成第二段复核 ----------
status, body = call("POST", "/api/elevation-sheets/1/segments/verify",
                    {"values": {"分段编号": "SEG-2", "复核人": "复核员Q"}})
check("第二段凭已确认旧测点按 BM-V1 完成复核", body["ok"] is True, body.get("message", ""))
if body["ok"]:
    check("第二段复算层厚 1.3 留痕", abs(body["entry"]["复算层厚"] - 1.3) < 1e-9)

# ---------- 7. 验收回执 ----------
status, body = call("GET", "/api/elevation-sheets/1/acceptance")
check("验收回执可生成", body["ok"] is True and body["两组数据可各自复算"] is True)
v_seg2 = next(v for v in body["分段验收"] if v["分段编号"] == "SEG-2")
check("回执：第二段可按整组旧测点继续复核", v_seg2["可按整组旧测点继续复核"] is True)
check("回执：第二段已办复核可交现场使用", v_seg2["可交现场使用"] is True, str(v_seg2))
check("回执：标明重新签测责任方", "测绘人员" in v_seg2["重新签测责任方"] or "无需重新签测" in v_seg2["重新签测责任方"], v_seg2["重新签测责任方"])
v_seg1 = next(v for v in body["分段验收"] if v["分段编号"] == "SEG-1")
check("回执：第一段无需重新签测", "无需重新签测" in v_seg1["重新签测责任方"], v_seg1["重新签测责任方"])

# ---------- 8. 全部段复核后验收结案 ----------
status, body = call("POST", "/api/elevation-sheets/1/accept", {})
check("全段办结后验收结案", body["ok"] is True, body.get("message", ""))

# ---------- 9. 未更正场景：未结段在无零点更正时可直接交现场 ----------
# 用确认单2走一遍：签测点、建段后直接看验收回执
call("POST", "/api/elevation-sheets/2/points",
     {"values": {"测点编号": "CP-03", "原始读数": 100.5, "签认人": "测绘师I"}})
call("POST", "/api/elevation-sheets/2/segments",
     {"values": {"分段编号": "SEG-A", "上界测点": "CP-00", "下界测点": "CP-03"}})
status, body = call("GET", "/api/elevation-sheets/2/acceptance")
v = next(v for v in body["分段验收"] if v["分段编号"] == "SEG-A")
check("未更正基准的未结段可交现场使用", v["可交现场使用"] is True and v["可按整组旧测点继续复核"] is True, str(v))
check("未更正时无需重新签测", "无需重新签测" in v["重新签测责任方"], v["重新签测责任方"])

print()
if failures:
    print(f"共 {len(failures)} 项失败：{failures}")
    sys.exit(1)
print("全部核验通过")
