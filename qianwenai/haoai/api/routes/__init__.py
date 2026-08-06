# -*- coding: utf-8 -*-
"""
Routes Package
"""
from api.routes.proxy_routes import router as proxy_router
from api.routes.subscription_routes import router as subscription_router
from api.routes.config_routes import router as config_router
from api.routes.proxy_list_routes import router as proxy_list_router

__all__ = ["proxy_router", "subscription_router", "config_router", "proxy_list_router"]
