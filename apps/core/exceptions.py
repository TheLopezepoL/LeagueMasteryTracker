class RiotAPIException(Exception):
    pass


class PlayerNotFoundException(RiotAPIException):
    pass


class RateLimitExceededException(RiotAPIException):
    def __init__(self, retry_after: int, *args: object) -> None:
        super().__init__(*args)
        self.retry_after = retry_after


class UnauthorizedException(RiotAPIException):
    pass


class RiotServerException(RiotAPIException):
    pass


class DataDragonException(Exception):
    pass
