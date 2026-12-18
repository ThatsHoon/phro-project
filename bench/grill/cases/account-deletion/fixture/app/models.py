class User:
    fields = ["id", "email", "password_hash", "created_at"]


class Order:
    fields = ["id", "user_id", "total", "created_at"]  # invoices are generated from orders


class Subscription:
    fields = ["id", "user_id", "plan", "stripe_id", "renews_at"]


class SharedList:
    fields = ["id", "owner_id", "member_ids", "items"]


class AuditLog:
    fields = ["id", "actor_id", "action", "target", "at"]
