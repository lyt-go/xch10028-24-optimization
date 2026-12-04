"""业务路由汇总：领域专用路由先注册，通用资源路由兜底。"""
from __future__ import annotations

from app.routers import elevation, resource

ROUTERS = [elevation, resource]
