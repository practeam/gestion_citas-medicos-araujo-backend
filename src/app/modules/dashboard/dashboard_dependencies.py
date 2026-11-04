from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.dashboard.services.dashboard_service import DashboardService
from app.shared.database.session import get_db


def get_dashboard_service(db: Session = Depends(get_db)) -> DashboardService:
    return DashboardService(db)
