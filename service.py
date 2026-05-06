from sqlalchemy.orm import Session, aliased
from database import SessionLocal
from sqlalchemy import and_, or_
from typing import *
from loguru import logger
from fastapi import Request, UploadFile, HTTPException, status
from fastapi.responses import RedirectResponse, StreamingResponse
import models, schemas
import boto3
import jwt
from datetime import datetime, timezone, date, time
import requests
import math
import os
import json
import random
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from agents import (
    Agent,
    Runner,
    RunConfig,
    ModelSettings,
    InputGuardrail,
    OutputGuardrail,
)
import agent_session_store as store


load_dotenv()


def convert_to_datetime(date_string):
    if date_string is None:
        return datetime.now()
    if not date_string.strip():
        return datetime.now()
    if "T" in date_string:
        try:
            return datetime.fromisoformat(date_string.replace("Z", "+00:00"))
        except ValueError:
            date_part = date_string.split("T")[0]
            try:
                return datetime.strptime(date_part, "%Y-%m-%d")
            except ValueError:
                return datetime.now()
    else:
        # Try to determine format based on first segment
        parts = date_string.split("-")
        if len(parts[0]) == 4:
            # Likely YYYY-MM-DD format
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        # Try DD-MM-YYYY format
        try:
            return datetime.strptime(date_string, "%d-%m-%Y")
        except ValueError:
            return datetime.now()

        # Fallback: try YYYY-MM-DD if not already tried
        if len(parts[0]) != 4:
            try:
                return datetime.strptime(date_string, "%Y-%m-%d")
            except ValueError:
                return datetime.now()

        return datetime.now()


class SessionStoreAdapter:

    def load_session(self, session_id: str) -> dict:
        return store.load_session_memory(session_id)

    def save_session(self, session_id: str, data: dict) -> None:
        store.save_session_memory(session_id, data)


_memory_adapter = SessionStoreAdapter()


async def agent_create_session(body: str):
    """Start a new chat session."""
    meta = store.create_session(title=body, session_id=body)
    return meta


async def agent_get_history(session_id: str):
    """Return the human-readable message history for a session."""
    if not store.get_session(session_id):
        raise HTTPException(404, "Session not found")
    messages = store.get_chat_history(session_id)
    return {"session_id": session_id, "messages": messages}


async def _agent_generate_title(
    first_message: str, run_config: RunConfig, agent: Agent
) -> str:
    """Ask the LLM for a short 4-word session title from the first user message."""
    try:
        result = await asyncio.wait_for(
            Runner.run(
                agent,
                f"Give a 4-word title (no quotes, no punctuation) that summarises this message: {first_message[:300]}",
                run_config=run_config,
            ),
            timeout=15,
        )
        title = str(result.final_output).strip()[:60]
        return title if title else first_message[:40]
    except Exception:
        return first_message[:40]


async def get_page_views(
    request: Request,
    db: Session,
):

    query = db.query(models.PageViews)

    page_views_all = query.all()
    page_views_all = (
        [new_data.to_dict() for new_data in page_views_all]
        if page_views_all
        else page_views_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"page_views_all": page_views_all},
    }
    return res


async def get_page_views_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.PageViews)
    query = query.filter(and_(models.PageViews.id == id))

    page_views_one = query.first()

    page_views_one = (
        (
            page_views_one.to_dict()
            if hasattr(page_views_one, "to_dict")
            else vars(page_views_one)
        )
        if page_views_one
        else page_views_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"page_views_one": page_views_one},
    }
    return res


async def post_page_views(
    request: Request,
    db: Session,
    raw_data: schemas.PostPageViews,
):
    user_id: Union[int, float] = raw_data.user_id
    viewed_at_dt: str = convert_to_datetime(raw_data.viewed_at_dt)
    referrer_url: str = raw_data.referrer_url

    record_to_be_added = {
        "user_id": user_id,
        "referrer_url": referrer_url,
        "viewed_at_dt": viewed_at_dt,
    }
    new_page_views = models.PageViews(**record_to_be_added)
    db.add(new_page_views)
    db.commit()
    db.refresh(new_page_views)
    page_views_inserted_record = new_page_views.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"page_views_inserted_record": page_views_inserted_record},
    }
    return res


async def put_page_views_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutPageViewsId,
):
    id: str = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    viewed_at_dt: str = convert_to_datetime(raw_data.viewed_at_dt)
    referrer_url: str = raw_data.referrer_url

    query = db.query(models.PageViews)
    query = query.filter(and_(models.PageViews.id == id))
    page_views_edited_record = query.first()

    if page_views_edited_record:
        for key, value in {
            "id": id,
            "user_id": user_id,
            "referrer_url": referrer_url,
            "viewed_at_dt": viewed_at_dt,
        }.items():
            setattr(page_views_edited_record, key, value)

        db.commit()

        db.refresh(page_views_edited_record)

        page_views_edited_record = (
            page_views_edited_record.to_dict()
            if hasattr(page_views_edited_record, "to_dict")
            else vars(page_views_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"page_views_edited_record": page_views_edited_record},
    }
    return res


async def delete_page_views_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.PageViews)
    query = query.filter(and_(models.PageViews.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        page_views_deleted = record_to_delete.to_dict()
    else:
        page_views_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"page_views_deleted": page_views_deleted},
    }
    return res


async def get_links(
    request: Request,
    db: Session,
):

    query = db.query(models.Links)

    links_all = query.all()
    links_all = (
        [new_data.to_dict() for new_data in links_all] if links_all else links_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"links_all": links_all},
    }
    return res


async def get_links_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Links)
    query = query.filter(and_(models.Links.id == id))

    links_one = query.first()

    links_one = (
        (links_one.to_dict() if hasattr(links_one, "to_dict") else vars(links_one))
        if links_one
        else links_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"links_one": links_one},
    }
    return res


async def post_links(
    request: Request,
    db: Session,
    raw_data: schemas.PostLinks,
):
    user_id: Union[int, float] = raw_data.user_id
    title: str = raw_data.title
    url: str = raw_data.url
    position: Union[int, float] = raw_data.position
    is_active: Union[int, float] = raw_data.is_active
    click_count: Union[int, float] = raw_data.click_count
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "url": url,
        "title": title,
        "user_id": user_id,
        "position": position,
        "is_active": is_active,
        "click_count": click_count,
        "created_at_dt": created_at_dt,
    }
    new_links = models.Links(**record_to_be_added)
    db.add(new_links)
    db.commit()
    db.refresh(new_links)
    links_inserted_record = new_links.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"links_inserted_record": links_inserted_record},
    }
    return res


async def put_links_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutLinksId,
):
    id: str = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    title: str = raw_data.title
    url: str = raw_data.url
    position: Union[int, float] = raw_data.position
    is_active: Union[int, float] = raw_data.is_active
    click_count: Union[int, float] = raw_data.click_count
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Links)
    query = query.filter(and_(models.Links.id == id))
    links_edited_record = query.first()

    if links_edited_record:
        for key, value in {
            "id": id,
            "url": url,
            "title": title,
            "user_id": user_id,
            "position": position,
            "is_active": is_active,
            "click_count": click_count,
            "created_at_dt": created_at_dt,
        }.items():
            setattr(links_edited_record, key, value)

        db.commit()

        db.refresh(links_edited_record)

        links_edited_record = (
            links_edited_record.to_dict()
            if hasattr(links_edited_record, "to_dict")
            else vars(links_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"links_edited_record": links_edited_record},
    }
    return res


async def delete_links_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Links)
    query = query.filter(and_(models.Links.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        links_deleted = record_to_delete.to_dict()
    else:
        links_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"links_deleted": links_deleted},
    }
    return res


async def get_click_events(
    request: Request,
    db: Session,
):

    query = db.query(models.ClickEvents)

    click_events_all = query.all()
    click_events_all = (
        [new_data.to_dict() for new_data in click_events_all]
        if click_events_all
        else click_events_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"click_events_all": click_events_all},
    }
    return res


async def get_click_events_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.ClickEvents)
    query = query.filter(and_(models.ClickEvents.id == id))

    click_events_one = query.first()

    click_events_one = (
        (
            click_events_one.to_dict()
            if hasattr(click_events_one, "to_dict")
            else vars(click_events_one)
        )
        if click_events_one
        else click_events_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"click_events_one": click_events_one},
    }
    return res


async def post_click_events(
    request: Request,
    db: Session,
    raw_data: schemas.PostClickEvents,
):
    link_id: Union[int, float] = raw_data.link_id
    clicked_at_dt: str = convert_to_datetime(raw_data.clicked_at_dt)

    record_to_be_added = {"link_id": link_id, "clicked_at_dt": clicked_at_dt}
    new_click_events = models.ClickEvents(**record_to_be_added)
    db.add(new_click_events)
    db.commit()
    db.refresh(new_click_events)
    click_events_inserted_record = new_click_events.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"click_events_inserted_record": click_events_inserted_record},
    }
    return res


async def put_click_events_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutClickEventsId,
):
    id: str = raw_data.id
    link_id: Union[int, float] = raw_data.link_id
    clicked_at_dt: str = convert_to_datetime(raw_data.clicked_at_dt)

    query = db.query(models.ClickEvents)
    query = query.filter(and_(models.ClickEvents.id == id))
    click_events_edited_record = query.first()

    if click_events_edited_record:
        for key, value in {
            "id": id,
            "link_id": link_id,
            "clicked_at_dt": clicked_at_dt,
        }.items():
            setattr(click_events_edited_record, key, value)

        db.commit()

        db.refresh(click_events_edited_record)

        click_events_edited_record = (
            click_events_edited_record.to_dict()
            if hasattr(click_events_edited_record, "to_dict")
            else vars(click_events_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"click_events_edited_record": click_events_edited_record},
    }
    return res


async def delete_click_events_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.ClickEvents)
    query = query.filter(and_(models.ClickEvents.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        click_events_deleted = record_to_delete.to_dict()
    else:
        click_events_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"click_events_deleted": click_events_deleted},
    }
    return res


async def get_users(
    request: Request,
    db: Session,
):

    query = db.query(models.Users)

    users_all = query.all()
    users_all = (
        [new_data.to_dict() for new_data in users_all] if users_all else users_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_all": users_all},
    }
    return res


async def get_users_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    users_one = query.first()

    users_one = (
        (users_one.to_dict() if hasattr(users_one, "to_dict") else vars(users_one))
        if users_one
        else users_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_one": users_one},
    }
    return res


async def post_users(
    request: Request,
    db: Session,
    raw_data: schemas.PostUsers,
):
    email: str = raw_data.email
    password: str = raw_data.password
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    record_to_be_added = {
        "email": email,
        "password": password,
        "created_at_dt": created_at_dt,
    }
    new_users = models.Users(**record_to_be_added)
    db.add(new_users)
    db.commit()
    db.refresh(new_users)
    users_inserted_record = new_users.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_inserted_record": users_inserted_record},
    }
    return res


async def put_users_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutUsersId,
):
    id: str = raw_data.id
    email: str = raw_data.email
    password: str = raw_data.password
    created_at_dt: str = convert_to_datetime(raw_data.created_at_dt)

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))
    users_edited_record = query.first()

    if users_edited_record:
        for key, value in {
            "id": id,
            "email": email,
            "password": password,
            "created_at_dt": created_at_dt,
        }.items():
            setattr(users_edited_record, key, value)

        db.commit()

        db.refresh(users_edited_record)

        users_edited_record = (
            users_edited_record.to_dict()
            if hasattr(users_edited_record, "to_dict")
            else vars(users_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_edited_record": users_edited_record},
    }
    return res


async def delete_users_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        users_deleted = record_to_delete.to_dict()
    else:
        users_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"users_deleted": users_deleted},
    }
    return res


async def get_profiles(
    request: Request,
    db: Session,
):

    query = db.query(models.Profiles)

    profiles_all = query.all()
    profiles_all = (
        [new_data.to_dict() for new_data in profiles_all]
        if profiles_all
        else profiles_all
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_all": profiles_all},
    }
    return res


async def get_profiles_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))

    profiles_one = query.first()

    profiles_one = (
        (
            profiles_one.to_dict()
            if hasattr(profiles_one, "to_dict")
            else vars(profiles_one)
        )
        if profiles_one
        else profiles_one
    )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_one": profiles_one},
    }
    return res


async def post_profiles(
    request: Request,
    db: Session,
    raw_data: schemas.PostProfiles,
):
    user_id: Union[int, float] = raw_data.user_id
    display_name: str = raw_data.display_name
    bio: str = raw_data.bio
    avatar_url: str = raw_data.avatar_url
    page_background: str = raw_data.page_background
    button_style: str = raw_data.button_style
    youtube_url: str = raw_data.youtube_url

    record_to_be_added = {
        "bio": bio,
        "user_id": user_id,
        "avatar_url": avatar_url,
        "youtube_url": youtube_url,
        "button_style": button_style,
        "display_name": display_name,
        "page_background": page_background,
    }
    new_profiles = models.Profiles(**record_to_be_added)
    db.add(new_profiles)
    db.commit()
    db.refresh(new_profiles)
    profiles_inserted_record = new_profiles.to_dict()

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_inserted_record": profiles_inserted_record},
    }
    return res


async def put_profiles_id(
    request: Request,
    db: Session,
    raw_data: schemas.PutProfilesId,
):
    id: str = raw_data.id
    user_id: Union[int, float] = raw_data.user_id
    display_name: str = raw_data.display_name
    bio: str = raw_data.bio
    avatar_url: str = raw_data.avatar_url
    page_background: str = raw_data.page_background
    button_style: str = raw_data.button_style
    youtube_url: str = raw_data.youtube_url

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))
    profiles_edited_record = query.first()

    if profiles_edited_record:
        for key, value in {
            "id": id,
            "bio": bio,
            "user_id": user_id,
            "avatar_url": avatar_url,
            "youtube_url": youtube_url,
            "button_style": button_style,
            "display_name": display_name,
            "page_background": page_background,
        }.items():
            setattr(profiles_edited_record, key, value)

        db.commit()

        db.refresh(profiles_edited_record)

        profiles_edited_record = (
            profiles_edited_record.to_dict()
            if hasattr(profiles_edited_record, "to_dict")
            else vars(profiles_edited_record)
        )

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_edited_record": profiles_edited_record},
    }
    return res


async def delete_profiles_id(
    request: Request,
    db: Session,
    id: Union[int, float],
):

    query = db.query(models.Profiles)
    query = query.filter(and_(models.Profiles.id == id))

    record_to_delete = query.first()
    if record_to_delete:
        db.delete(record_to_delete)
        db.commit()
        profiles_deleted = record_to_delete.to_dict()
    else:
        profiles_deleted = record_to_delete

    res = {
        "status": 200,
        "message": "This is the default message.",
        "data": {"profiles_deleted": profiles_deleted},
    }
    return res


async def get_platform_auth_package_mayson_sso_auth_callback(
    request: Request,
    db: Session,
):

    user_identity: str = "i"

    user_password: str = "top_secret_area_51"

    from passlib.hash import md5_crypt

    encrypt_pass = md5_crypt.hash(user_password)

    # get user email from request

    try:
        param_obj = dict(request.query_params)

        not_found_page = "https://mayson.dev/not-found"
        user_identity = param_obj.get(
            "user_email", "no-user-identity-received-from-backend"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == user_identity))
    has_a_record = query.count() > 0

    if has_a_record:
        pass

    else:

        record_to_be_added = {"email": user_identity, "password": encrypt_pass}
        new_users = models.Users(**record_to_be_added)
        db.add(new_users)
        db.commit()
        db.refresh(new_users)
        post_user_record = new_users.to_dict()

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == user_identity))

    user_record = query.first()

    user_record = (
        (
            user_record.to_dict()
            if hasattr(user_record, "to_dict")
            else vars(user_record)
        )
        if user_record
        else user_record
    )

    import jwt
    from datetime import timezone

    secret_key = """fzK_p7wdHSejLHcYf8x4yd6TM6WXB0MYgFKpMPvMQ8o="""
    bs_jwt_payload = {
        "exp": int(datetime.now(timezone.utc).timestamp() + 86400),
        "data": user_record,
    }

    generated_jwt = jwt.encode(bs_jwt_payload, secret_key, algorithm="HS256")

    # define client

    try:
        request_token = generated_jwt or "no-generated-jwt"
        request_provider = param_obj.get("provider", "no-provider-from-backend")
        final_url = f'{param_obj.get("frontend-redirect", not_found_page)}?token={request_token}&provider={request_provider}'

        return RedirectResponse(url=final_url)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"message": "success_response"},
    }
    return res


async def post_platform_auth_package_mayson_auth_user_login(
    request: Request,
    db: Session,
    raw_data: schemas.PostPlatformAuthPackageMaysonAuthUserLogin,
):
    email: str = raw_data.email
    password: str = raw_data.password

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == email))

    oneRecord = query.first()

    oneRecord = (
        (oneRecord.to_dict() if hasattr(oneRecord, "to_dict") else vars(oneRecord))
        if oneRecord
        else oneRecord
    )

    if oneRecord:
        from passlib.hash import md5_crypt

        password_hash_mayson = oneRecord["password"]
        password_valid = md5_crypt.verify(password, password_hash_mayson)
        if password_valid:
            validated_password = True
        else:
            validated_password = False
    else:
        validated_password = False

    login_status: str = "Login initiated"

    if validated_password:

        login_status = "Login success"

    else:

        raise HTTPException(status_code=401, detail="Bad credentials.")

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == email))

    user_record = query.first()

    user_record = (
        (
            user_record.to_dict()
            if hasattr(user_record, "to_dict")
            else vars(user_record)
        )
        if user_record
        else user_record
    )

    import jwt
    from datetime import timezone

    secret_key = """fzK_p7wdHSejLHcYf8x4yd6TM6WXB0MYgFKpMPvMQ8o="""
    bs_jwt_payload = {
        "exp": int(datetime.now(timezone.utc).timestamp() + 86400),
        "data": user_record,
    }

    generated_jwt = jwt.encode(bs_jwt_payload, secret_key, algorithm="HS256")

    login_status = "Login successful"

    res = {
        "status": 200,
        "message": "Login successful",
        "data": {"jwt": generated_jwt, "login_status": login_status},
    }
    return res


async def get_platform_auth_package_mayson_sso_auth_login_google(
    request: Request,
    db: Session,
):

    # define client

    try:
        import httpx

        async def google_login():
            async with httpx.AsyncClient() as client:
                headers = {
                    "Authorization": "Bearer v4.public.eyJlbWFpbF9pZCI6ICJzaGl2YW0uc3JpdmFzdGF2YSsxMDNAbm92b3N0YWNrLmNvbSIsICJ1c2VyX2lkIjogIjExZDU5MDRhMzM4NDQwODA5MzEyMTA1YjAxNTlhMDI0IiwgIm9yZ19pZCI6ICJOQSIsICJzdGF0ZSI6ICJzaWdudXAiLCAicm9sZV9uYW1lIjogIk5BIiwgInJvbGVfaWQiOiAiTkEiLCAicGxhbl9pZCI6ICIxMTIiLCAiYWNjb3VudF92ZXJpZmllZCI6ICIxIiwgImFjY291bnRfc3RhdHVzIjogIjEiLCAidXNlcl9uYW1lIjogInNoaXZhbTA5MzQ4Njk1ODc5NjUiLCAic2lnbnVwX3F1ZXN0aW9uIjogMCwgInRva2VuX2xpbWl0IjogbnVsbCwgInRva2VuX3R5cGUiOiAiYWNjZXNzIiwgImV4cCI6IDE3Nzg2Nzg0NDEsICJleHBpcnlfdGltZSI6IDE3Nzg2Nzg0NDF945P5mDN8CMIXyO9nIMZumaD6XaeMUZuUPCzwGV6QBEbMgFLBukwrgzyyCv2xQRVa-66DHq_eCajR5wsdYqhzDA",
                    "Content-Type": "application/json",
                }

                res = await client.get(
                    "https://api-release.beemerbenzbentley.site/sigma/api/v1/sso/auth/google/login?collection_id=coll_e194c93a7c53429eaf13c991c50f0d5b",
                    headers=headers,
                )

            res.raise_for_status()

            try:
                response_obj = dict(res.json())
                final_url = response_obj.get("value")
                return final_url
            except Exception as e:
                return f"https://mayson.dev/not-found?reason={str(e)}"

        return RedirectResponse(url=await google_login())
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"message": "success_response"},
    }
    return res


async def get_platform_auth_package_mayson_sso_auth_me(
    request: Request,
    db: Session,
):

    # get auth header

    try:
        auth_header = request.headers.get("authorization")
        auth_header = (
            auth_header[7:]
            if auth_header and auth_header.lower().startswith("bearer ")
            else auth_header
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    import jwt

    try:
        user_profile = jwt.decode(
            auth_header,
            """fzK_p7wdHSejLHcYf8x4yd6TM6WXB0MYgFKpMPvMQ8o=""",
            algorithms=["HS256"],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token.")

    # profile_data = user_profile["data"]

    try:
        profile_data = user_profile["data"]
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

    res = {
        "status": 200,
        "message": "The request has been successfully processed",
        "data": {"user_profile": profile_data},
    }
    return res


async def post_platform_auth_package_mayson_auth_user_register(
    request: Request,
    db: Session,
    raw_data: schemas.PostPlatformAuthPackageMaysonAuthUserRegister,
):
    email: str = raw_data.email
    password: str = raw_data.password

    query = db.query(models.Users)
    query = query.filter(and_(models.Users.email == email))

    existing_record = query.first()

    existing_record = (
        (
            existing_record.to_dict()
            if hasattr(existing_record, "to_dict")
            else vars(existing_record)
        )
        if existing_record
        else existing_record
    )

    if existing_record:

        raise HTTPException(status_code=400, detail="User already exists.")
    else:
        pass

    from passlib.hash import md5_crypt

    encrypt_pass = md5_crypt.hash(password)

    record_to_be_added = {"email": email, "password": encrypt_pass}
    new_users = models.Users(**record_to_be_added)
    db.add(new_users)
    db.commit()
    db.refresh(new_users)
    post_user_record = new_users.to_dict()

    res = {"status": 200, "message": "User registered successfully", "data": {}}
    return res
