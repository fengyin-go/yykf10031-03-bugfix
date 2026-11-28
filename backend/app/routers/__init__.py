"""业务路由汇总：评估整改复核工作流路由需先于通用资源路由注册，
避免 /api/eval-workflow 被 /api/{module} 动态路径抢先匹配。
"""
from __future__ import annotations

from app.routers import eval_workflow, resource

ROUTERS = [eval_workflow, resource]
