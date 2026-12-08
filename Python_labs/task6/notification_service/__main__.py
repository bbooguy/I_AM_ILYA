import os

import uvicorn

uvicorn.run("notification_service.api:app", host="0.0.0.0", port=int(os.environ["SERVICE_PORT"]), workers=1)
