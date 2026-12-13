import pathway as pw


class LogSchema(pw.Schema):
    user_id: str
    location: str
    timestamp: str
    login_success: int
