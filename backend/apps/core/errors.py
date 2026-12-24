"""The one kind of error whose text people get to see."""


class RuleError(ValueError):
    """The app refuses a request, and the message tells the user why.

    Give it only sentences that are written in this code base. The API sends them
    to the user as they are. Every other error, a plain ValueError from a library
    included, becomes a logged server error without its text.
    """

    status_code = 400
