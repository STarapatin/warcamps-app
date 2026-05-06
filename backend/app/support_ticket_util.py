from __future__ import annotations

from app.models import SupportTicket


def support_ticket_public_created(ticket: SupportTicket) -> dict:
    return {"id": str(ticket.id), "status": ticket.status}


def support_ticket_player_dict(ticket: SupportTicket) -> dict:
    return {
        "id": str(ticket.id),
        "subject": ticket.subject,
        "message": ticket.message,
        "status": ticket.status,
        "createdAt": ticket.created_at.isoformat().replace("+00:00", "Z"),
        "updatedAt": ticket.updated_at.isoformat().replace("+00:00", "Z"),
    }


def support_ticket_admin_dict(ticket: SupportTicket) -> dict:
    return {
        "id": str(ticket.id),
        "userId": str(ticket.user_id) if ticket.user_id else None,
        "subject": ticket.subject,
        "message": ticket.message,
        "contact": ticket.contact,
        "locale": ticket.locale,
        "steamId": ticket.steam_id,
        "status": ticket.status,
        "createdAt": ticket.created_at.isoformat().replace("+00:00", "Z"),
        "updatedAt": ticket.updated_at.isoformat().replace("+00:00", "Z"),
    }
