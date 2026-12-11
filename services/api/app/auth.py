from fastapi import Header, HTTPException

USERS = {"maria": "agent", "james": "supervisor"}

ACTION_ROLES = {
    "unlock_account": {"supervisor"},
    "escalate_to_human": {"agent", "supervisor"},
    "reply_with_guidance": {"agent", "supervisor"},
}


def current_user(x_user: str = Header(default="")) -> dict:
    name = x_user.strip().lower()
    role = USERS.get(name)
    if not role:
        raise HTTPException(401, "Unknown user. Send an X-User header (maria or james).")
    return {"name": name, "role": role}


def can_approve(role: str, action: str) -> bool:
    return role in ACTION_ROLES.get(action, set())
