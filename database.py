

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

engine = create_engine(
     "sqlite+libsql:///embedded.db",
     connect_args={
         "sync_url": "libsql://coll-e194c93a7c53429eaf13c991c50f0d5b-mayson.aws-ap-south-1.turso.io",
         "auth_token": "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9.eyJpYXQiOjE3NzgwNzM1OTQsInAiOnsicm9hIjp7Im5zIjpbIjAxOWRmZDcxLWUwMDEtNzdmZS05ZGQzLWE0MzQ3OTIxYTAwZiJdfSwicnciOnsibnMiOlsiMDE5ZGZkNzEtZTAwMS03N2ZlLTlkZDMtYTQzNDc5MjFhMDBmIl19fSwicmlkIjoiNzc2MWM0NzQtMWQzYi00ZGM5LTg1ZTMtZmYwOWVjYjIyNjNkIn0.9vsMb0IROOYnMfa6z4_njRxL8d31QEczZhf97ol9kaar4XzbPdIHUzOoy2PR5t49iplqYFZJ_Env6kktZsK0CQ",
     },
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, expire_on_commit=False)
Base = declarative_base()

