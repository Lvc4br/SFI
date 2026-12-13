class PermanentJobError(RuntimeError):
    """A job failure that should not be retried."""

    def __init__(self, code: str):
        if not code or len(code) > 80 or not code.replace("_", "").isalnum():
            raise ValueError("Código de falha permanente inválido.")
        self.code = code
        super().__init__(code)
