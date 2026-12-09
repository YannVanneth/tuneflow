"""Which Hugging Face repositories a person may save a training to.

The team shares one Hugging Face token, which can usually write to every repository of the team (and of
the token's owner). So a run may only save to a repository that does not exist yet, or that this app
claimed for the same person earlier. Claims live in the `hf_repos` table, written when a run asking for a
new repository is accepted.

Why a table and not a marker file (e.g. `tuneflow.json`) in the repository: anyone with write access to
the repository could forge or delete a marker, checking it would cost an extra upload and a read on every
check, and it would show up in people's repositories. The database is local and only this app writes it.
"""

from __future__ import annotations

import re

import httpx
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tuneflow_api.models import HfRepo, User

HF_API = "https://huggingface.co/api"
TIMEOUT_S = 15.0
REPO_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}/[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")

BAD_NAME = "Write the Hugging Face name as owner/name, for example my-team/support-bot."
NOT_MADE_HERE = "That Hugging Face repository already exists and was not made here. Pick a new name."
TAKEN_HERE = "Someone else here already saves to that Hugging Face repository. Pick a new name."
UNREACHABLE = "Hugging Face could not be reached to check that name. Try again in a minute."
TOKEN_REFUSED = ("Hugging Face did not accept the saved token. Ask your admin to check the Hugging Face "
                 "connection in Settings.")


class RepoRefused(Exception):
    """The message says why, for the person starting the run."""


async def _exists(repo_id: str, token: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_S) as http:
            r = await http.get(f"{HF_API}/models/{repo_id}", headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError:
        raise RepoRefused(UNREACHABLE) from None
    if r.status_code == 200:
        return True
    if r.status_code == 404:
        return False
    if r.status_code in (401, 403):
        # A valid token answers 404 for a repository that does not exist; 401/403 means the token itself was
        # refused, or the repository exists but is not ours to use.
        raise RepoRefused(TOKEN_REFUSED if "invalid" in r.text.lower() else NOT_MADE_HERE)
    raise RepoRefused(UNREACHABLE)


async def claim_repo(db: Session, user: User, repo_id: str, token: str) -> None:
    """Allow saving to `repo_id` for this person, or raise RepoRefused. Records a claim on a new name."""
    if not REPO_ID.match(repo_id):
        raise RepoRefused(BAD_NAME)
    key = repo_id.lower()  # Hugging Face names are case-insensitive
    claim = db.get(HfRepo, key)
    if claim is not None and claim.user_id != user.id:
        raise RepoRefused(TAKEN_HERE)
    exists = await _exists(repo_id, token)
    if claim is not None:
        return  # made here for this person (or claimed by them and not uploaded yet)
    if exists:
        raise RepoRefused(NOT_MADE_HERE)
    db.add(HfRepo(repo_id=key, user_id=user.id))
    try:
        db.commit()
    except IntegrityError:  # someone claimed the same new name a moment ago
        db.rollback()
        claim = db.get(HfRepo, key)
        if claim is None or claim.user_id != user.id:
            raise RepoRefused(TAKEN_HERE) from None
