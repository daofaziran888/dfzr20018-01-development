"""业务路由汇总：领苗看板专用路由在前，统一资源路由按模块 key 分派。

main.py 遍历 ROUTERS 并取每个路由模块的 ``.router`` 注册。
专用看板路由先注册，避免 /api/seed-board 等固定前缀被 /api/{module} 动态路由抢先匹配。
"""
from app.routers import resource, seed_board

ROUTERS = [seed_board, resource]
