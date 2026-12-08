import os

import uvicorn

uvicorn.run("audit_service.api:app", host="0.0.0.0", port=int(os.environ["SERVICE_PORT"]), workers=1)
