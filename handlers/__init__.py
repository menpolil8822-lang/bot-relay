from handlers.user import router as user_router
from handlers.admin import router as admin_router
from handlers.callbacks import router as callbacks_router

__all__ = ["user_router", "admin_router", "callbacks_router"]