import uvicorn
from app.config import settings
from app.main import app
if __name__ == "__main__":
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=settings.app_port,access_log=False))
    app.state.server=server
    server.run()
