"""Names and limits shared by everything that applies the rules."""
TEAMS = ("Blue Team", "Orange Team")
ACTIVE = ("ready", "teamvote", "draft", "mapvote", "gather", "live")
TIE = -1


class QueueError(Exception):
    """A rule was broken. The message is safe to show to the player."""
