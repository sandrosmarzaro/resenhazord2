"""OP.GG MCP client for fetching League of Legends builds via JSON-RPC."""

import json

import structlog

from bot.domain.parsers.opgg_text import parse_opgg_text
from bot.ports.outside.http_port import HttpPort

logger = structlog.get_logger()

_ERROR_EMPTY_RESPONSE = 'Empty response from OP.GG'
_ERROR_NO_CONTENT = 'No parseable content in response'


class OpggMcpError(Exception):
    """Error communicating with OP.GG MCP server."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class OpggClient:
    def __init__(self, http: HttpPort, opgg_mcp_url: str) -> None:
        self._session_id: str | None = None
        self._http = http
        self._mcp_url = opgg_mcp_url

    async def get_champion_analysis(self, champion_name: str) -> dict:
        """Fetch champion analysis including builds, runes, and spells."""
        try:
            if not self._session_id:
                await self._initialize()

            champion_upper = champion_name.upper().replace(' ', '_').replace("'", '')

            result = await self._call_tool(
                'lol_get_champion_analysis',
                arguments={
                    'champion': champion_upper,
                    'game_mode': 'ranked',
                    'position': 'mid',
                    'lang': 'pt_BR',
                    'desired_output_fields': [
                        'data.summary.{id,is_rip,is_rotation,roles}',
                        'data.core_items.{ids,ids_names,pick_rate,play,win}',
                        'data.starter_items.{ids,ids_names,pick_rate,play,win}',
                        (
                            'data.runes.{id,pick_rate,play,primary_page_name,primary_rune_names,'
                            'secondary_page_name,secondary_rune_names,stat_mod_ids,stat_mod_names,win}'
                        ),
                        'data.summoner_spells.{ids,ids_names,pick_rate,play,win}',
                        'data.boots.{ids,ids_names,pick_rate,play,win}',
                    ],
                },
            )
            return self._parse_result(result)
        except OpggMcpError:
            raise
        except Exception as exc:
            logger.exception('opgg_fetch_error', champion=champion_name)
            msg = f'Failed to fetch analysis for {champion_name}'
            raise OpggMcpError(msg) from exc

    async def _initialize(self) -> None:
        """Initialize MCP session."""
        init_req = {
            'jsonrpc': '2.0',
            'method': 'initialize',
            'params': {
                'protocolVersion': '2024-11-05',
                'capabilities': {},
                'clientInfo': {'name': 'resenhazord2', 'version': '1.0.0'},
            },
            'id': 1,
        }

        resp = await self._http.post(self._mcp_url, timeout=30, json=init_req)
        resp.raise_for_status()
        data = resp.json()
        if 'error' in data:
            err_msg = str(data['error'])
            msg = f'Initialize failed: {err_msg}'
            raise OpggMcpError(msg)
        result = data.get('result', {})
        self._session_id = result.get('protocolVersion', '1.0.0')

    async def _call_tool(self, tool_name: str, arguments: dict) -> dict:
        """Call a MCP tool."""
        req = {
            'jsonrpc': '2.0',
            'method': 'tools/call',
            'params': {'name': tool_name, 'arguments': arguments},
            'id': 2,
        }

        resp = await self._http.post(self._mcp_url, timeout=30, json=req)
        resp.raise_for_status()
        data = resp.json()
        if 'error' in data:
            msg = f'Tool call failed: {data["error"]}'
            raise OpggMcpError(msg)
        result = data.get('result', {})
        # A tool that fails answers with a result, marked only by this field.
        if result.get('isError'):
            msg = f'Tool call failed: {result}'
            raise OpggMcpError(msg)
        return result

    def _parse_result(self, result: dict) -> dict:
        """Parse the tool call result."""
        if not result:
            msg = _ERROR_EMPTY_RESPONSE
            raise OpggMcpError(msg)

        content = result.get('content', [])
        if not content:
            msg = _ERROR_NO_CONTENT
            raise OpggMcpError(msg)

        for item in content:
            if item.get('type') == 'text':
                try:
                    return json.loads(item['text'])
                except json.JSONDecodeError:
                    pass
                return parse_opgg_text(item['text'])

        msg = _ERROR_NO_CONTENT
        raise OpggMcpError(msg)
