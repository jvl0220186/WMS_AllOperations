class AppError(Exception):
    """Error de negocio con código estable para el portal y las apps de piso."""

    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)
