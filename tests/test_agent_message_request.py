from backend.schemas import AgentMessageRequest


def test_agent_message_request_disables_tools_by_default():
    payload = AgentMessageRequest(text="hi")
    assert payload.allow_tools is False


def test_agent_message_request_accepts_tool_opt_in():
    payload = AgentMessageRequest(text="Show my jobs", allow_tools=True)
    assert payload.allow_tools is True
