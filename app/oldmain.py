"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from app.routes.career_routes import router as career_router
#from app.routes.roadmap_routes import router as roadmap_router
#from app.routes.interview_routes import router as interview_router
#from app.routes.feedback_routes import router as feedback_router

from app.utils.logger import logger

app = FastAPI(
    title="Career Compass AI",
    description="AI Career Growth Partner",
    version="1.0.0"
)


# =====================================================
# ROOT ROUTE
# =====================================================

@app.get("/")
async def home():

    logger.info("Home route accessed")

    return {
        "status": "success",
        "message": "Career Compass AI Running Successfully"
    }


# =====================================================
# REQUEST LOGGING MIDDLEWARE
# =====================================================

@app.middleware("http")
async def log_requests(request: Request, call_next):

    logger.info(
        f"Incoming Request | "
        f"Method: {request.method} | "
        f"URL: {request.url}"
    )

    try:

        response = await call_next(request)

        logger.info(
            f"Response Sent | "
            f"Status Code: {response.status_code}"
        )

        return response

    except Exception as e:

        logger.exception(
            f"Middleware Error: {str(e)}"
        )

        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "message": "Internal Middleware Error"
            }
        )


# =====================================================
# VALIDATION ERROR HANDLER
# =====================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
):

    logger.error(
        f"Validation Error | "
        f"Errors: {exc.errors()}"
    )

    return JSONResponse(
        status_code=422,
        content={
            "status": "error",
            "message": "Validation Error",
            "details": exc.errors()
        }
    )


# =====================================================
# GLOBAL EXCEPTION HANDLER
# =====================================================

@app.exception_handler(Exception)
async def global_exception_handler(
    request: Request,
    exc: Exception
):

    logger.exception(
        f"Unhandled Exception: {str(exc)}"
    )

    return JSONResponse(
        status_code=500,
        content={
            "status": "error",
            "message": "Internal Server Error"
        }
    )


# =====================================================
# INCLUDE ROUTERS
# =====================================================

app.include_router(career_router)
#app.include_router(roadmap_router)
#app.include_router(interview_router)
#app.include_router(feedback_router)
"""
