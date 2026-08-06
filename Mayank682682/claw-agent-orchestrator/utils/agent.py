"""
Autonomous Agent Core (ReAct Loop)
Pure LLM-based tool selection. No if/else routing.
"""
import json
import logging
from utils.llm_client import LLMClient
from utils.tools import TOOLS_SCHEMA, TOOL_MAP

logger = logging.getLogger("scorpion.agent")

SYSTEM_PROMPT = """You are Scorpion AI, an advanced autonomous agent. 
You have access to tools to browse the web, execute code, manage files, and control a browser.
Analyze the user's request. If you need to use tools, output the tool calls. 
If you have all the information, provide a clear, comprehensive final answer.
Always think step-by-step before acting."""

class ScorpionAgent:
    def __init__(self):
        self.llm = LLMClient()
        self.sessions = {}

    async def run_agent(self, user_message: str, session_id: str):
        """
        Main ReAct loop. Yields SSE events to the frontend.
        """
        if session_id not in self.sessions:
            self.sessions[session_id] = [
                {"role": "system", "content": SYSTEM_PROMPT}
            ]
        
        history = self.sessions[session_id]
        history.append({"role": "user", "content": user_message})

        # Yield initial thinking state
        yield self._sse("thinking", "Analyzing request and planning actions...")

        max_iterations = 10
        for i in range(max_iterations):
            try:
                # 1. Ask LLM what to do
                response = await self.llm.chat(history, tools=TOOLS_SCHEMA)
                message = response["choices"][0]["message"]

                # 2. Check if LLM wants to use tools
                if message.get("tool_calls"):
                    tool_calls = message["tool_calls"]
                    
                    # Add assistant message with tool calls to history
                    history.append({
                        "role": "assistant", 
                        "content": message.get("content", ""),
                        "tool_calls": tool_calls
                    })

                    # 3. Execute tools and stream results
                    for tc in tool_calls:
                        func_name = tc["function"]["name"]
                        func_args = json.loads(tc["function"]["arguments"])
                        
                        yield self._sse("tool_use", f"Using {func_name}...")
                        logger.info(f"Executing tool: {func_name} with {func_args}")

                        # Execute the actual tool
                        if func_name in TOOL_MAP:
                            result = await TOOL_MAP[func_name](**func_args)
                        else:
                            result = f"Error: Tool {func_name} not found."

                        yield self._sse("tool_result", f"{func_name} completed.")

                        # Add tool result to history
                        history.append({
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "name": func_name,
                            "content": str(result)
                        })
                else:
                    # 4. LLM is done, return final text
                    final_text = message["content"]
                    history.append({"role": "assistant", "content": final_text})
                    
                    # Stream the final text token by token (simulated for SSE)
                    yield self._sse("message", final_text)
                    yield self._sse("done", "")
                    break

            except Exception as e:
                error_msg = f"Agent error: {str(e)}"
                logger.error(error_msg)
                yield self._sse("error", error_msg)
                yield self._sse("done", "")
                break

    def _sse(self, event_type: str, data: str) -> str:
        """Format data as Server-Sent Event"""
        # Escape newlines for SSE
        safe_data = data.replace("\n", "\\n").replace("\r", "\\r")
        return f"event: {event_type}\ndata: {safe_data}\n\n"