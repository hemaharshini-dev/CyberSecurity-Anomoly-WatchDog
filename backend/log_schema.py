import pathway as pw


class LogSchema(pw.Schema):
    user_id: str
    location: str
    timestamp: str
    login_success: int


class SimulatedLogSchema(LogSchema):
    event_id: str
    ip_address: str
    device_id: str
