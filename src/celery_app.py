# from celery import Celery
# from config import REDIS_URL

# app = Celery(
#     "linkedin_collector",
#     broker=REDIS_URL,
#     backend=REDIS_URL,
#     include=["tasks"]
# )

# app.conf.update(
#     task_serializer="json",
#     accept_content=["json"],
#     result_serializer="json",
#     timezone="UTC",
#     enable_utc=True,
#     task_track_started=True,
#     worker_concurrency=1,  # Single concurrency per IP ensures stealth pacing
#     task_annotations={
#         "tasks.scrape_profile_details": {
#             "rate_limit": "8/m"  # Max 8 deep profile lookups per minute
#         }
#     }
# )