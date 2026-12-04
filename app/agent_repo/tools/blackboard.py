"""Tools: a shared blackboard (in session state) for self-organizing peer teams."""

from google.adk.agents.callback_context import CallbackContext
from google.adk.tools import ToolContext

BOARD_KEY = "team_board"
_MAX_NOTES = 30
_MAX_NOTE_CHARS = 8000
_BOARD_INVOCATION_KEY = "team_board_invocation"


def post_note(note: str, tool_context: ToolContext) -> dict:
    """Post your result on the team's shared board so the other peers can work with it.

    Args:
        note: Your complete result (e.g. the full draft, findings with sources, a review).
    """
    board = list(tool_context.state.get(BOARD_KEY, []))
    board.append({"author": tool_context.agent_name, "note": note.strip()[:_MAX_NOTE_CHARS]})
    tool_context.state[BOARD_KEY] = board[-_MAX_NOTES:]
    return {"status": "posted", "notes_on_board": len(board)}


def read_board(tool_context: ToolContext) -> dict:
    """Read all notes on the team's shared board."""
    return {"notes": tool_context.state.get(BOARD_KEY, [])}


def reset_board_on_new_request(callback_context: CallbackContext) -> None:
    """before_agent_callback: start each new user request with an empty board.

    A run resumed after an approval (the user message is a confirmation, not text) keeps
    the board, so the team's progress survives the pause.
    """
    content = callback_context.user_content
    is_new_request = bool(content and content.parts and any(p.text for p in content.parts))
    if is_new_request and callback_context.state.get(_BOARD_INVOCATION_KEY) != callback_context.invocation_id:
        callback_context.state[BOARD_KEY] = []
        callback_context.state[_BOARD_INVOCATION_KEY] = callback_context.invocation_id
