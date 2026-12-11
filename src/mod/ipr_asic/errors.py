# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE


class FailedConnectionError(Exception):
    """Raised for failed connection or timeout"""


class AuthenticationError(Exception):
    """Raised for authentication error"""


class APIError(Exception):
    """Raised for API error"""


class APIInvalidResponse(APIError):
    """Raised for invalid API response"""

    def __init__(self, reason: str | None = None):
        self.msg: str = "Failed to validate API response"
        self.reason: str | None = reason
        if self.reason:
            self.msg = f"{self.msg}: {self.reason}"
        super().__init__(self.msg)


class UnknownClientError(Exception):
    """Raised for unknown/unsupported client error"""


class UnsupportedOperationError(APIError):
    """Raised for unsupported operation error"""
