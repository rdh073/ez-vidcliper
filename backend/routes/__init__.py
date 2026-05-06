"""Route modules — imported by backend.app to attach to the FastAPI instance."""
from . import jobs, clips, templates, system, agent

__all__ = ["jobs", "clips", "templates", "system", "agent"]
