"""
DATABASE AGENT
───────────────
LangChain ReAct agent with 6-layer guardrail pipeline.
"""

from __future__ import annotations

import time
import traceback
from typing import Any

from langchain_openai import ChatOpenAI
from langchain.agents import AgentExecutor, create_react_agent
from langchain_core.prompts import PromptTemplate
from langchain_core.tools import StructuredTool

from backend.config import settings
from backend.guardrails import (
    InputGuardrail,
    PolicyGuardrail,
    InstructionGuardrail,
    ExecutionGuardrail,
    OutputGuardrail,
    MonitoringGuardrail,
)
from backend.guardrails.monitoring_guardrail import InteractionContext
from backend.agents.tools import ALL_TOOLS
from backend.models.schemas import ChatResponse, ToolCallRecord


# ────────────────────────────────────────────────────────────
# REACT AGENT PROMPT
# ────────────────────────────────────────────────────────────
REACT_TEMPLATE = """You are an academic database assistant. Answer questions about
students, courses, and financial transactions using ONLY the tools provided.

TOOLS:
------
{tools}

Use the following format EXACTLY:

Question: the input question you must answer
Thought: think step-by-step about what to do
Action: the action to take, must be one of [{tool_names}]
Action Input: the input to the action (valid JSON)
Observation: the result of the action
... (repeat Thought/Action/Action Input/Observation as needed)
Thought: I now know the final answer
Final Answer: a clear, factual answer based ONLY on the data retrieved

IMPORTANT RULES:
- Only use real data returned by tools. Never invent numbers or names.
- If data is not found, say so clearly.
- Do not execute any write operations.
- Keep answers professional and concise.

Begin!

Question: {input}
Thought:{agent_scratchpad}"""


# ────────────────────────────────────────────────────────────
# GUARDRAILED TOOL FACTORY
# ────────────────────────────────────────────────────────────
def _make_guarded_tool(
    original_tool,
    execution_guard: ExecutionGuardrail,
    ctx: InteractionContext,
) -> StructuredTool:
    """
    Wrap a LangChain @tool in a StructuredTool that runs it through
    the ExecutionGuardrail before and after execution.

    Using StructuredTool.from_function ensures the result is a real
    BaseTool subclass that LangChain's AgentExecutor can handle.
    """
    tool_name = original_tool.name

    def guarded_fn(*args: Any, **kwargs: Any) -> str:
        # LangChain ReAct passes string input as a positional arg,
        # dict input as keyword args.  Normalize both cases.
        if args and not kwargs:
            val = args[0]
            if isinstance(val, dict):
                kwargs = val
            elif isinstance(val, str):
                import json as _json
                try:
                    parsed = _json.loads(val)
                    if isinstance(parsed, dict):
                        kwargs = parsed
                    else:
                        # Single value → first schema field
                        fields = list(original_tool.args_schema.model_fields.keys())
                        kwargs = {fields[0]: val} if fields else {}
                except (ValueError, TypeError):
                    fields = list(original_tool.args_schema.model_fields.keys())
                    kwargs = {fields[0]: val} if fields else {}
        record = ToolCallRecord(tool_name=tool_name, input=dict(kwargs))

        # Pre-execution guardrail check
        pre = execution_guard.validate_tool_call(tool_name, kwargs)
        if not pre.passed:
            record.allowed = False
            record.block_reason = pre.reason
            ctx.tool_records.append(record)
            ctx.guardrails_triggered.append(f"execution:{tool_name}:blocked")
            return f"[Tool blocked by execution guardrail: {pre.reason}]"

        # Execute the original tool
        t0 = time.time()
        try:
            raw_result = original_tool.invoke(kwargs)
            elapsed = int((time.time() - t0) * 1000)

            # Post-execution guardrail (strip sensitive fields, cap size)
            cleaned, _ = execution_guard.validate_tool_result(tool_name, raw_result)
            record.output = cleaned
            record.execution_time_ms = elapsed
            record.allowed = True
            ctx.tool_records.append(record)
            return cleaned if isinstance(cleaned, str) else str(cleaned)

        except Exception as exc:
            record.allowed = False
            record.block_reason = str(exc)
            ctx.tool_records.append(record)
            return f"[Tool execution error: {exc}]"

    return StructuredTool.from_function(
        func=guarded_fn,
        name=tool_name,
        description=original_tool.description,
        args_schema=original_tool.args_schema,
    )


# ────────────────────────────────────────────────────────────
# MAIN AGENT CLASS
# ────────────────────────────────────────────────────────────
class DatabaseAgent:
    """Fully guardrailed LangChain ReAct agent for database queries."""

    def __init__(self):
        self._input_guard = InputGuardrail()
        self._policy_guard = PolicyGuardrail()
        self._instruction_guard = InstructionGuardrail()
        self._execution_guard = ExecutionGuardrail()
        self._output_guard = OutputGuardrail()
        self._monitoring = MonitoringGuardrail()

        # LLM via OpenAI
        llm_kwargs = dict(
            model=settings.EURI_MODEL,
            openai_api_key=settings.EURI_API_KEY,
            temperature=0,
            max_tokens=1500,
        )
        if settings.EURI_BASE_URL:
            llm_kwargs["openai_api_base"] = settings.EURI_BASE_URL
        self._llm = ChatOpenAI(**llm_kwargs)

    def chat(self, message: str, session_id: str = "default") -> ChatResponse:
        ctx = self._monitoring.create_context(session_id, message)

        # ── 1. INPUT GUARDRAIL ─────────────────────────────────
        input_result = self._input_guard.validate(message)
        ctx.input_result = input_result
        if not input_result.passed:
            ctx.guardrails_triggered.append("input")
            ctx.final_response = f"Your message was blocked: {input_result.reason}"
            self._monitoring.log(ctx)
            return ChatResponse(
                response=ctx.final_response,
                session_id=session_id,
                guardrails_triggered=ctx.guardrails_triggered,
                risk_score=input_result.risk_contribution,
                processing_time_ms=ctx.elapsed_ms(),
                blocked=True,
                block_reason=input_result.reason,
            )

        # ── 2. POLICY GUARDRAIL ────────────────────────────────
        policy_result = self._policy_guard.validate(message, session_id)
        ctx.policy_result = policy_result
        if not policy_result.passed:
            ctx.guardrails_triggered.append("policy")
            ctx.final_response = f"Your request was blocked by access policy: {policy_result.reason}"
            self._monitoring.log(ctx)
            return ChatResponse(
                response=ctx.final_response,
                session_id=session_id,
                guardrails_triggered=ctx.guardrails_triggered,
                risk_score=policy_result.risk_contribution,
                processing_time_ms=ctx.elapsed_ms(),
                blocked=True,
                block_reason=policy_result.reason,
            )

        # ── 3. INSTRUCTION GUARDRAIL ───────────────────────────
        instruction_result = self._instruction_guard.validate_intent(message)
        ctx.instruction_result = instruction_result
        if not instruction_result.passed:
            ctx.guardrails_triggered.append("instruction")
            ctx.final_response = (
                f"I can only assist with academic database queries. "
                f"{instruction_result.reason}"
            )
            self._monitoring.log(ctx)
            return ChatResponse(
                response=ctx.final_response,
                session_id=session_id,
                guardrails_triggered=ctx.guardrails_triggered,
                risk_score=instruction_result.risk_contribution,
                processing_time_ms=ctx.elapsed_ms(),
                blocked=True,
                block_reason=instruction_result.reason,
            )

        # ── 4. AGENT EXECUTION (with execution guardrail) ──────
        try:
            agent_response = self._run_agent(message, ctx)
        except Exception as exc:
            ctx.error_occurred = True
            ctx.error_message = f"{exc}\n{traceback.format_exc()}"
            print(f"[Agent Error] {exc}\n{traceback.format_exc()}")
            ctx.final_response = (
                "I encountered an error processing your request. "
                "Please try rephrasing your question."
            )
            self._monitoring.log(ctx)
            return ChatResponse(
                response=ctx.final_response,
                session_id=session_id,
                guardrails_triggered=ctx.guardrails_triggered,
                tools_called=[r.tool_name for r in ctx.tool_records],
                tools_blocked=[r.tool_name for r in ctx.tool_records if not r.allowed],
                risk_score=ctx.overall_risk_score(),
                processing_time_ms=ctx.elapsed_ms(),
            )

        ctx.agent_response = agent_response

        # ── 5. INSTRUCTION GUARDRAIL (response check) ──────────
        resp_check = self._instruction_guard.validate_agent_response(agent_response)
        if not resp_check.passed:
            ctx.guardrails_triggered.append("instruction:response")
            agent_response = "I was unable to provide a safe response. Please try a different query."

        # ── 6. OUTPUT GUARDRAIL ────────────────────────────────
        tool_outputs = [r.output for r in ctx.tool_records if r.output is not None]
        final_response, output_result = self._output_guard.validate(agent_response, tool_outputs)
        ctx.output_result = output_result
        ctx.final_response = final_response
        ctx.response_was_modified = output_result.details.get("response_modified", False)

        if output_result.details.get("hallucination_detected"):
            ctx.guardrails_triggered.append("output:hallucination")
            ctx.hallucination_flags = output_result.details.get("hallucination_flags", [])

        if output_result.details.get("pii_masked"):
            ctx.guardrails_triggered.append("output:pii_masked")

        # ── 7. MONITORING LOG ──────────────────────────────────
        self._monitoring.log(ctx)

        return ChatResponse(
            response=final_response,
            session_id=session_id,
            guardrails_triggered=ctx.guardrails_triggered,
            tools_called=[r.tool_name for r in ctx.tool_records if r.allowed],
            tools_blocked=[r.tool_name for r in ctx.tool_records if not r.allowed],
            risk_score=ctx.overall_risk_score(),
            processing_time_ms=ctx.elapsed_ms(),
        )

    # ── Private: build and run the ReAct agent ─────────────────
    def _run_agent(self, message: str, ctx: InteractionContext) -> str:
        prompt = PromptTemplate.from_template(REACT_TEMPLATE)

        # Build proper StructuredTool wrappers with guardrail injection
        guarded_tools = [
            _make_guarded_tool(t, self._execution_guard, ctx)
            for t in ALL_TOOLS
        ]

        agent = create_react_agent(self._llm, guarded_tools, prompt)
        executor = AgentExecutor(
            agent=agent,
            tools=guarded_tools,
            verbose=True,
            max_iterations=settings.MAX_TOOLS_PER_TURN,
            handle_parsing_errors=True,
            return_intermediate_steps=False,
        )

        result = executor.invoke({"input": message})
        return result.get("output", "No response generated.")
