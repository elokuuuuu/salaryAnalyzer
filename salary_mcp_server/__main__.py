"""
薪资洞察 MCP Server 入口 (MCP SDK 2.0)

启动方式: python -m salary_mcp_server
Java 端通过 Stdio MCP Client 以子进程方式启动，通过 stdin/stdout JSON-RPC 通信。
"""
import logging
import sys

logger = logging.getLogger(__name__)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [MCP] %(levelname)s %(message)s",
        stream=sys.stderr,
    )

    try:
        from mcp.server import Server
        from mcp.server.stdio import stdio_server
        from mcp.types import (
            ListToolsRequest,
            ListToolsResult,
            CallToolRequestParams,
            CallToolResult,
        )
    except ImportError:
        logger.error("缺少 mcp 依赖。请运行: pip install mcp")
        sys.exit(1)

    # ── 确保能 import 上层目录的原有模块 ──
    import os
    parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parent_dir not in sys.path:
        sys.path.insert(0, parent_dir)

    server = Server("salary-insight-mcp")

    # ── 聚合所有模块的工具 ──
    from .tools.search_tools import SEARCH_TOOLS, handle_search_call
    from .tools.analysis_tools import ANALYSIS_TOOLS, handle_analysis_call
    from .tools.report_tools import REPORT_TOOLS, handle_report_call

    ALL_TOOLS = SEARCH_TOOLS + ANALYSIS_TOOLS + REPORT_TOOLS

    HANDLERS = {}
    for name in ["search_jobs"]:
        HANDLERS[name] = handle_search_call
    for name in ["analyze_salary_data", "compare_salaries"]:
        HANDLERS[name] = handle_analysis_call
    for name in ["generate_salary_report"]:
        HANDLERS[name] = handle_report_call

    async def handle_list_tools(ctx, request: ListToolsRequest) -> ListToolsResult:
        return ListToolsResult(tools=ALL_TOOLS)

    async def handle_call_tool(ctx, params: CallToolRequestParams) -> CallToolResult:
        handler = HANDLERS.get(params.name)
        if handler is None:
            raise ValueError(f"Unknown tool: {params.name}")
        result_content = await handler(params.name, params.arguments or {})
        return CallToolResult(content=result_content)

    server.add_request_handler("tools/list", ListToolsRequest, handle_list_tools)
    server.add_request_handler("tools/call", CallToolRequestParams, handle_call_tool)

    logger.info(
        "薪资洞察 MCP Server 初始化完成，%d 个工具: %s",
        len(ALL_TOOLS),
        [t.name for t in ALL_TOOLS],
    )

    import asyncio

    async def run_stdio():
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream,
                write_stream,
                server.create_initialization_options(),
            )

    logger.info("启动 Stdio 传输，等待 Java 端连接...")
    asyncio.run(run_stdio())


if __name__ == "__main__":
    main()
