# -*- coding: utf-8 -*-
"""
API Routes Package
"""
from .routes.proxy_routes import router as proxy_router
from .routes.subscription_routes import router as subscription_router
from .routes.config_routes import router as config_router
from .routes.proxy_list_routes import router as proxy_list_router
from .routes.auth_routes import router as auth_router

__all__ = ["proxy_router", "subscription_router", "config_router", "proxy_list_router", "auth_router"]
